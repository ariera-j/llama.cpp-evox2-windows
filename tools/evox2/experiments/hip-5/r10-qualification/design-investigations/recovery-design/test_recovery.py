"""Exercise pinned R4 recovery gates and filesystem outcomes without child processes."""

import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
REVIEW = HERE.parent / "hip-5b-3b-r10b-r4-20261208" / "verified-review"
sys.path.insert(0, str(REVIEW / "candidate-source/live"))

import connect
import run_pp as r1
from supervisor import Gate, GIB, Identity, PHASES


FIXTURE = json.loads((HERE / "fixtures.json").read_text(encoding="utf-8"))
CURSORS = FIXTURE["cursors"]
BINDING = FIXTURE["binding"]
IDENTITY = Identity(**FIXTURE["identity"])
MEMORY = {"device_required": 2, "host_required": 1, "arena": 1,
          "device_runtime_reserve": 1, "pool_reserve": 1, "blas_reserve": 1}


def observations(gate, context, now, *, omit_gpu=False, low_ram=False):
    channels = {name: {"before": cursor, "after": cursor, "oldest": 1, "status": "ok",
                       "count": 0, "records": []} for name, cursor in CURSORS.items()}
    frames = [
        {"kind": "ram", "available": (8 if low_ram else 32) * GIB, "limit": 64 * GIB, "commit": 16 * GIB},
        {"kind": "events", "channels": channels},
    ]
    if not omit_gpu:
        frames.append({"kind": "gpu", **BINDING, "budget": GIB, "usage": 0,
                       "hip_free": GIB, "dedicated": 0, "shared": 0})
    for frame in frames:
        r1.apply_frame(gate, dict(frame, capture=now), now, context)


def presence(gate, context, now):
    r1.apply_frame(gate, {"kind": "presence", "capture": now, "competitors": [], "named_events": []},
                   now, context)


def rejection(action):
    try:
        action()
    except ValueError as error:
        return str(error)
    return None


def connector_stop(journal):
    sent = []
    closed = []
    process_states = iter((None, None))
    owner = SimpleNamespace(process=SimpleNamespace(poll=lambda: next(process_states, 0)), healthy=lambda: None,
                            send=sent.append, close_input=lambda: closed.append(True))
    cut = FIXTURE["cut"]
    with patch.object(r1, "tick", return_value=cut):
        _, reason = connect.drive_loop(
            owner, SimpleNamespace(), HERE, connect.Connection(CURSORS), SimpleNamespace(read=lambda: journal),
            None, cut + 1, False, None, None, None,
        )
    assert closed == [True] and len(sent) == 1 and sent[0]["kind"] == "monitor_stop"
    return {"reason": reason, "frames_sent": sent, "closed_input": True}


def exercise_gate(case):
    journal = []
    gate = Gate(MEMORY, BINDING, CURSORS, IDENTITY.ppid, 60000,
                lambda event, **fields: journal.append(dict(event=event, **fields)))
    context = {}
    observations(gate, context, 1000)
    presence(gate, context, 1000)
    r1.apply_frame(gate, {"kind": "lease", "capture": 1000}, 1000, context)
    cut, exit_tick = FIXTURE["cut"], FIXTURE["exit"]
    checks = {}
    if case.get("precut"):
        gate.tick(cut, connected=False)
        checks["start_rejection"] = rejection(lambda: r1.apply_frame(gate, {"kind": "start"}, cut, context))
        assert checks["start_rejection"] == "duplicate worker launch" and not context.get("start")
    else:
        r1.apply_frame(gate, {"kind": "start"}, 1000, context)
        gate.bind(IDENTITY, 1000)
        gate.start_marker(IDENTITY.pid, IDENTITY.filetime, 1000)
        for phase in (*PHASES, "complete"):
            gate.worker_phase(phase, 1000, 1000)
        if case.get("cut") or case.get("observer_lost"):
            gate.tick(cut, connected=not case.get("cut"), monitor_alive=not case.get("observer_lost"))
            expected = "control disconnected" if case.get("cut") else "required monitor stopped"
            assert gate.stop_tick == cut and gate.stop_reason == expected
            if case["name"] == "cut_running":
                checks["connector"] = connector_stop(journal)
                assert checks["connector"]["reason"] == "R1 stop latch: control disconnected"
        if not case.get("running_only"):
            gate.released(exit_tick, 0 if not case.get("cut") or case.get("pipe_survives") else 1)
            assert gate.release_tick == exit_tick
        if "until_ms" in case:
            connected = not case.get("cut") or case.get("pipe_survives", False)
            for offset in range(250, case["until_ms"] + 1, 250):
                now = exit_tick + offset
                gate.tick(now, connected=connected)
                if gate.state == "hold":
                    break
                observations(gate, context, now, omit_gpu=case.get("omit_gpu"), low_ram=case.get("low_ram"))
                presence(gate, context, now)
            gate.finalize(now, True)
    if case["name"] == "deadline":
        assert gate.stop_reason == "recovery deadline" and gate.stop_tick - exit_tick == 30000
    if case["name"] == "missing_gpu":
        assert gate.stop_reason == "missing or stale gpu"
    if case["name"] == "no_pass_after_cut":
        assert gate.post_clean and gate.stop_reason == "control disconnected"
    return {
        "actual": [gate.state, gate.recovered], "stop_reason": gate.stop_reason,
        "release_tick": gate.release_tick, "post_clean": gate.post_clean, "checks": checks,
        "journal": [row for row in journal if row["event"] != "event_classification"],
    }


def recover(root, run_id):
    stdout = io.StringIO()
    with patch.object(sys, "argv", ["run_pp.py", "recover", str(root), run_id]), redirect_stdout(stdout):
        code = r1.main()
    return {"code": code, "reported": json.loads(stdout.getvalue())}


def exercise_connection(case):
    with TemporaryDirectory(dir=HERE, prefix="fixture-") as folder:
        root = Path(folder)
        run_id = case["name"].replace("_", "-")
        admission = root / "pp-a0-admission.lock"
        connection_lock = root / r1.CONNECTION_LOCK
        audit = {"name": "gpu-host", "released": True, "exit": 0,
                 "shutdown_audit_ok": case["shutdown_audit_ok"]}
        if not case["shutdown_audit_ok"]:
            observer = connect.WindowsSources.__new__(connect.WindowsSources)
            child = SimpleNamespace(process=SimpleNamespace(poll=lambda: 1))
            observer.shutdown_gpu_host(child)
            audit["shutdown_audit_ok"] = observer.shutdown_audit_ok
            audit["shutdown_audit_error"] = observer.shutdown_audit_error
        sources = SimpleNamespace(start=lambda: None, close=lambda: [audit])

        def start_supervisor(log, token):
            # Stand in for the supervisor process. Use the real run reservation.
            with patch.object(r1.os, "getppid", return_value=r1.os.getpid()):
                directory = r1.reserve(root, run_id, token)
            if state := case.get("r1_outcome"):
                r1.exclusive_json(directory / "outcome.json", {"state": state, "process_released": True})
                if state == "pass":
                    admission.unlink()
            return SimpleNamespace(close_input=lambda: None, join=lambda timeout: 0,
                                   stdout_error=None, stderr=SimpleNamespace(error=None))

        capsule = {"run_id": run_id, "event_cursors": CURSORS, "wall_ms": 60000}
        with patch.object(connect, "drive", return_value=(SimpleNamespace(done=True, stop_handle=None), None)):
            result = connect.run_connection(root, capsule, lambda log: sources, start_supervisor)
        outcome = root / f"{run_id}.connection" / "outcome.json"
        assert json.loads(outcome.read_text(encoding="utf-8")) == result
        checks = {}
        if case["name"] == "missing_outcome":
            checks["recover"] = recover(root, run_id)
            assert checks["recover"] == {"code": 0, "reported": {"state": "in_progress_or_unconfirmed"}}
        if case.get("manual"):
            original = [root / run_id / "outcome.json", outcome, admission, connection_lock]
            before = [path.read_bytes() for path in original]
            r1.exclusive_json(root / "manual-observation.json", {"residue": [], "ram_gib": 32})
            checks["recover"] = recover(root, run_id)
            checks["original_files_preserved"] = before == [path.read_bytes() for path in original]
            assert checks["original_files_preserved"] and checks["recover"]["reported"]["state"] == "hold"
            checks["relaunch_rejection"] = rejection(
                lambda: connect.run_connection(root, capsule, lambda log: sources, start_supervisor)
            )
            assert checks["relaunch_rejection"] == "prior run or admission lock"
        return {"actual": [result["state"], connection_lock.exists(), admission.exists()],
                "reason": result["reason"], "producers": result["producers"], "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-design", action="store_true", help="Fail on current vs design gaps.")
    args = parser.parse_args()
    rows = []
    for cases, exercise in ((FIXTURE["gate_cases"], exercise_gate),
                            (FIXTURE["connection_cases"], exercise_connection)):
        for case in cases:
            row = {"name": case["name"], "current": case["current"], "design": case["design"], **exercise(case)}
            rows.append(row)
            print(json.dumps(row, sort_keys=True))
    baseline_errors = [row["name"] for row in rows if row["actual"] != row["current"]]
    design_gaps = [row["name"] for row in rows if row["actual"] != row["design"]]
    status = int(bool(baseline_errors or (args.check_design and design_gaps)))
    print(json.dumps({"cases": len(rows), "baseline_errors": baseline_errors, "design_gaps": design_gaps,
                      "check_design": args.check_design, "exit_code": status}))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
