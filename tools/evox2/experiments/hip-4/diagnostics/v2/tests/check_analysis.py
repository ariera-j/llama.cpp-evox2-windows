"""Replay checked archive logs and test v2 and per-cell continuation with the HIP mock."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

REVIEW = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REVIEW))
import hip4b4c_stage_and_run6 as runner


def analyzer(script, mode, profile, stdout, stderr, expected, *flags):
    run = subprocess.run([sys.executable, "-B", str(script), mode, profile, str(stdout), str(stderr), *flags],
                         check=False, capture_output=True, text=True)
    assert run.returncode == expected, (mode, profile, stderr, expected, run)
    print(f"{script.parent.name}/{script.name} {mode} {profile} {stderr.name}: rc={run.returncode} "
          f"{run.stderr.strip()}")
    return json.loads(run.stdout) if expected != 1 else None


def replay(inputs, work):
    seed = inputs / "4B"
    previous = seed / "launchers" / "analyze_tg4a.py"
    new = REVIEW / "analyze_tg4a.py"
    for idx, prof, expected in [(1, "off", 0), (2, "on", 1)]:
        raw, = (seed / "runs").glob(f"0{idx}-*/*/stdout.log")
        for script in (previous, new):
            analyzer(script, "verify", prof, raw, raw.with_name("stderr.log"), expected)
    for mode, median in (("fixed", 0.913650), ("rotate", 0.955650)):
        raw, = (inputs / "3" / mode).glob("*/stdout.log")
        result = analyzer(new, mode, "off", raw, raw.with_name("stderr.log"), 0)
        assert result["outer_warm"]["median_ms"] == median
        (work / f"{mode}-baseline.json").write_text(json.dumps(result, indent=2))
    return next((inputs / "3" / "rotate").glob("*/stdout.log"))


def mock_analysis(mock, work, stdout):
    new = REVIEW / "analyze_tg4a.py"

    def emit(scenario):
        path = work / f"{scenario}.stderr"
        with path.open("wb") as stderr:
            subprocess.run([str(mock), scenario], check=True, stderr=stderr)
        return path

    healthy = emit("emit")
    result = analyzer(new, "rotate", "on", stdout, healthy, 0, "--require-v2")
    assert result["profile"]["phases"]["warm"]["complete_gpu_ops"] == 32
    assert result["gpu_complete_for_analysis"] is True
    for scenario, phase, step, kind in (("cold-negative", "cold", 0, "negative"),
                                       ("warm-negative", "warm", 5, "negative"),
                                       ("nan", "cold", 0, "nan"),
                                       ("inf", "cold", 0, "infinity"),
                                       ("negative-inf", "cold", 0, "infinity")):
        path = emit(scenario)
        result = analyzer(new, "rotate", "on", stdout, path, 2, "--require-v2")
        assert result["status"] == "PARTIAL" and result["gpu_complete_for_analysis"] is False
        profile = result["profile"]
        ops = profile["operations"]
        assert len(ops) == 37 and all(len(op["experts"]) == 10 for op in ops)
        assert sum(op["gpu_timing_valid"] for op in ops) == 36
        assert all(op["structural_valid"] and op["cpu_timing_valid"] and op["cpu_ns"]["cpu_wall_ns"] > 0 for op in ops)
        assert all(len(op["cpu_ns"]) == 15 and all(e["cpu_sgemm_ns"] == 10 for e in op["experts"]) for op in ops)
        bad = ops[step]
        assert bad["gpu_ms"]["gpu_classified_total_ms"] is None and bad["gpu_ms"]["gpu_unclassified_ms"] is None
        assert bad["gpu_ms"]["gpu_dequant_total_ms"] > 0
        group = profile["phases"][phase]
        assert group["gpu_coverage"]["invalid"] == 1 and group["complete_gpu_ops"] == group["ops"] - 1
        assert group["gpu_totals_ms"]["gpu_classified_total_ms"]["n"] == group["ops"] - 1
        assert group["gpu_coverage"]["invalid_fraction"] == 1/(25*group["ops"])
        key = "gpu_sgemm_ms" if kind == "negative" else "gpu_inverse_ms"
        detail = (bad["experts"][7] if kind == "negative" else bad)["gpu_intervals"][key]
        assert not detail["gpu_interval_valid"] and detail["state"] == kind and detail["hip_status"] == 0
        assert detail["raw_ms"] < 0 if kind == "negative" else detail["raw_ms"] in ("nan", "+inf", "-inf")
        assert group["gpu_by_interval"][key]["ms"]["n"] == (10 if kind == "negative" else 1)*group["ops"] - 1
        if phase == "cold":
            assert profile["phases"]["warm"]["gpu_coverage"]["valid"] == 800
        (work / f"{scenario}.summary.json").write_text(json.dumps({
            "status": result["status"], "detail": detail, "phases": profile["phases"],
        }, indent=2))

    for scenario, evidence in (("api-error", "_state=api_error"),
                               ("destroy-error", "destroy_errors=1"),
                               ("bad-cpu", "cpu_timing_valid=0"),
                               ("unrecorded", "_state=unrecorded")):
        path = emit(scenario)
        assert evidence in path.read_text() and "end,status=invalid" in path.read_text()
        analyzer(new, "rotate", "on", stdout, path, 1, "--require-v2")

    source = (work / "warm-negative.stderr").read_text()
    cases = {
        "lifetime": source.replace("events_destroyed=48", "events_destroyed=47"),
        "fake-footer": source.replace("end,status=partial", "end,status=ok"),
        "fake-state": source.replace("_state=negative", "_state=ok"),
        "failed-elapsed": source.replace("_status=0,", "_status=3,", 1),
        "wrong-bits": source.replace("_bits=", "_bits=0", 1),
        "cpu-overlap": re.sub(r"cpu_id_wait_ns=\d+", "cpu_id_wait_ns=18446744073709551615", source, count=1),
        "expert-damage": source.replace(",ordinal=7,", ",ordinal=0,", 1),
        "truncated": source.split("\n", 1)[0],
    }
    for label, log in cases.items():
        path = work / f"{label}.stderr"
        path.write_text(log)
        analyzer(new, "rotate", "on", stdout, path, 1, "--require-v2")
    analyzer(new, "rotate", "off", stdout, healthy, 1)


def launcher_mock(work):
    assert len(runner.load_pins(REVIEW / "4b-BUILD-AND-RUNTIME-PINS.tsv")) == 262
    path = work / "mock-manifest.json"
    digest = "f"*64
    prefix = "hip4b4c-"
    partial = json.dumps({"status": "PARTIAL", "profile": {"schema": "v2"}, "gpu_complete_for_analysis": False})

    def invoke(command, **options):
        if command[0] != "powershell.exe":
            return subprocess.CompletedProcess(command, 2, partial, "")
        mode, prof = command[command.index("-Mode") + 1], command[command.index("-Profile") + 1]
        run_id = f"{prefix}{prof}-{mode}-" + "1"*32
        (work / run_id).mkdir(exist_ok=True)
        return subprocess.CompletedProcess(command, 1 if mode == "fixed" else 0, f"run_id={run_id} exit_code=0\n", "")

    with patch.multiple(runner, MANIFEST=path, LOGS_ROOT=work), patch.object(runner.subprocess, "run", side_effect=invoke) as invoke_mock:
        def blocked(index):
            try:
                runner.next_run(index, digest)
            except ValueError as error:
                assert "run order" in str(error)
            else:
                raise AssertionError("invalid successor accepted")

        blocked(2)
        # First cell is OFF and must be PASS before the ON verify cell.
        path.write_text(json.dumps({"diagnostic_dll_sha256": digest, "runs": [{"status": "PASS"}]}))
        assert runner.next_run(2, digest) == 0 and invoke_mock.call_count == 2
        assert json.loads(path.read_text())["runs"][-1]["status"] == "PARTIAL"
        assert runner.next_run(3, digest) == 1 and invoke_mock.call_count == 3
        assert json.loads(path.read_text())["runs"][-1]["status"] == "HOLD"
        blocked(4)
        blocked(3)
        assert invoke_mock.call_count == 3
    print("PASS six-column pin parser and one-cell launcher: ordered PARTIAL continuation, failed safety launcher stops")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, help="directory with verified 3 and 4B extracts")
    parser.add_argument("mock", type=Path, help="compiled profile_mock executable")
    parser.add_argument("evidence", type=Path, help="directory for replay output and mock summaries")
    args = parser.parse_args()
    args.evidence.mkdir(parents=True, exist_ok=True)
    stdout = replay(args.inputs, args.evidence)
    with TemporaryDirectory() as scratch:
        work = Path(scratch)
        mock_analysis(args.mock.resolve(), work, stdout)
        launcher_mock(work)
        for summary in work.glob("*.summary.json"):
            (args.evidence / summary.name).write_bytes(summary.read_bytes())


if __name__ == "__main__":
    main()
