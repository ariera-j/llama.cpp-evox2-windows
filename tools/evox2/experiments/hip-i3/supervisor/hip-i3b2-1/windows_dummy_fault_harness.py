"""Separate, one-run Windows dummy fault harness. Normal supervisor entry is independent."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import time

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from hip_i3_contract import (BASE_RAW, RUN, jsonl, keys, parse, require, sha, validate_approval,
                            verify_raw, windows_path, write_json)
from hip_i3_supervisor import HERE, ROOT, STAGING, TOOLS, check_artifacts, check_unredirected, run_dummy

FAULT_TOOLS = TOOLS + ("Invoke-HipI3DummyFaultHarness.ps1", "windows_dummy_fault_harness.py")
BEHAVIORS = {"eof-cooperative": "cooperative", "lease-cooperative": "cooperative", "lease-hang": "hang",
             "disconnect-cooperative": "cooperative"}


def capsule(data, expected_hash, run_id=None):
    require(hashlib.sha256(data).hexdigest() == expected_hash, "fault capsule SHA-256 mismatch")
    record = parse(data)
    keys(record, {"schema", "scope", "scenario", "approval"}, "dummy fault capsule")
    require(type(record["schema"]) is int and record["schema"] == 1 and record["scope"] == "windows-dummy-fault"
            and type(record["scenario"]) is str and record["scenario"] in BEHAVIORS, "invalid fault capsule scope or case")
    approval = record["approval"]
    validate_approval(approval, "non-model", run_id or approval["run_id"])
    return record


def fault_pins(approval, python_exe):
    pins = {windows_path(path): digest for path, digest in approval["pins"].items()}
    require(len(pins) == len(approval["pins"]), "duplicate fault artifact path")
    require(all(pins.get(windows_path(f"{STAGING}/{name}")) == sha(HERE / name) for name in FAULT_TOOLS),
            "fault staging approval pin mismatch")
    return pins[windows_path(python_exe)]


def worker(args):
    require(os.name == "nt" and HERE == STAGING.resolve() and RUN.fullmatch(args.run_id)
            and re.fullmatch(r"S-1-(?:[0-9]+-)*[0-9]+", args.sid), "invalid Windows fault staging or SID")
    path = STAGING / "fault-approvals" / (args.run_id + ".json")
    check_unredirected(path)
    record = capsule(path.read_bytes(), args.approval_sha, args.run_id)
    approval = record["approval"]
    require(time.time() < approval["expires_utc"], "fault approval expired")
    fault_pins(approval, sys.executable)
    check_artifacts(approval, False)
    check_unredirected(ROOT)
    require(time.time() < approval["expires_utc"], "fault approval expired during checks")
    directory = ROOT / args.run_id
    directory.mkdir(mode=0o700)
    inbound = os.fdopen(os.dup(sys.stdin.fileno()), "rb", buffering=0)
    outbound = os.fdopen(os.dup(sys.stdout.fileno()), "wb", buffering=0)
    return run_dummy(directory, approval, args.approval_sha, "Local\\Evox2I3Load-" + args.run_id,
                     args.sid, BEHAVIORS[record["scenario"]], inbound, outbound, report_child_active=True)


def transport_fault(remote, run_id, timeout, stderr, scenario):
    from run_hip_i3_load import dialogue

    require(scenario in BEHAVIORS, "unknown dummy fault case")
    triggered = False
    running = active = False

    def status(state):
        nonlocal running, active
        if state == "running":
            running = True
        elif state == "child_active":
            require(running and not active, "child activity out of order")
            active = True

    def answer(_):
        nonlocal triggered
        if active and not triggered:
            triggered = True
            if scenario == "eof-cooperative":
                process.stdin.close()
            elif scenario == "disconnect-cooperative":
                # This handle is the controller's own SSH process, never the Windows target.
                process.kill()
                raise ConnectionAbortedError("requested local SSH disconnect; remote exit requires recovered evidence")
        return not triggered

    with stderr.open("xb") as log:
        with subprocess.Popen(remote, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log) as process:
            try:
                code, manifest = dialogue(process, run_id, timeout, True, answer=answer, on_status=status)
            finally:
                try:
                    process.stdin.close()
                except BrokenPipeError:
                    pass
                if process.poll() is None:
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
    return triggered, code, manifest


def controller(args):
    from audit_hip_i3_load import audit_dummy_fault
    from run_hip_i3_load import collect, remote_command

    data = args.capsule.read_bytes()
    record = capsule(data, args.approval_sha)
    approval, scenario = record["approval"], record["scenario"]
    run_id = approval["run_id"]
    require(time.time() < approval["expires_utc"], "fault approval expired")
    python_digest = fault_pins(approval, args.python_exe)
    cmd = remote_command("non-model", run_id, args.approval_sha, args.python_exe, python_digest)
    mode = cmd.index("-Mode")
    del cmd[mode:mode + 2]
    cmd[cmd.index("-File") + 1] = f"{STAGING}/Invoke-HipI3DummyFaultHarness.ps1"
    cmd[cmd.index("-ToolHashes") + 1] = "".join(sha(HERE / name) for name in FAULT_TOOLS)
    folder = args.out_root / run_id
    folder.mkdir(mode=0o700)
    (folder / "fault-capsule.json").write_bytes(data)
    raw = folder / "raw"
    raw.mkdir(mode=0o700)
    try:
        triggered, code, manifest = transport_fault(cmd, run_id, approval["limits"]["wall_ms"] / 1000 + 90,
                                                    folder / "ssh.stderr.log", scenario)
        write_json(folder / "remote-manifest.json", manifest)
        require(set(manifest) <= BASE_RAW, "unexpected fault artifact")
        collect(f"{ROOT}/{run_id}", raw, manifest)
        verify_raw(raw, manifest, set(manifest))
        report = audit_dummy_fault(raw, approval, args.approval_sha, manifest, scenario)
        kinds = {row["kind"] for row in jsonl(raw / "supervisor.jsonl")}
        if "operator_required" in kinds or ("spawn" in kinds and "exit" not in kinds):
            report = {"status": "UNCONFIRMED", "reason": "dummy exit requires operator confirmation", "evidence": report}
        elif not triggered or code != 1:
            report = {"status": "FAIL", "reason": "confirmed start/injection or expected supervisor status missing",
                      "evidence": report}
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as failure:
        report = {"status": "UNCONFIRMED", "reason": str(failure)}
    write_json(folder / "result.json", report)
    print(report["status"], "monitor_source=synthetic", folder)
    return int(report["status"] != "DUMMY_FAULT_PASS")


def replay(args):
    from audit_hip_i3_load import audit_dummy_fault

    record = capsule(args.capsule.read_bytes(), args.approval_sha)
    manifest = parse(args.manifest.read_bytes())
    report = audit_dummy_fault(args.raw, record["approval"], args.approval_sha, manifest, record["scenario"])
    write_json(args.result, report)
    return int(report["status"] != "DUMMY_FAULT_PASS")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    launch = commands.add_parser("controller")
    launch.add_argument("--capsule", type=Path, required=True)
    launch.add_argument("--python-exe", required=True)
    launch.add_argument("--out-root", type=Path, required=True)
    read = commands.add_parser("replay")
    read.add_argument("--capsule", type=Path, required=True)
    for name in ("raw", "manifest", "result"):
        read.add_argument("--" + name, type=Path, required=True)
    on_windows = commands.add_parser("windows-worker")
    on_windows.add_argument("--run-id", required=True)
    on_windows.add_argument("--sid", required=True)
    for command in (launch, read, on_windows):
        command.add_argument("--approval-sha", required=True)
    args = parser.parse_args()
    try:
        return {"controller": controller, "replay": replay, "windows-worker": worker}[args.command](args)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as failure:
        print(str(failure), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
