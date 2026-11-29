"""Staged Windows supervisor. This review package exposes pre-audit and dummy only."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import secrets
import subprocess
import sys
import threading
import time

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from hip_i3_contract import (BASE_RAW, GIB, RUN, parse, pinned, raw_manifest, require, sha,
                            validate_approval, windows_path, write_json)
from hip_i3_events import NamedEvents, now_ms, process_identity, terminate
from hip_i3_state import Watch

HERE = Path(__file__).resolve().parent
ROOT = Path("C:/llama-build/_logs/codex/hip-i3b2")
STAGING = Path("C:/llama-build/automation/hip-i3b2")
TOOLS = ("Invoke-HipI3LoadSupervisor.ps1", "hip_i3_supervisor.py", "hip_i3_contract.py", "hip_i3_events.py",
         "hip_i3_state.py", "dummy_child.py", "Get-HipI3PreAudit.ps1")


def frames(stream, output):
    try:
        while True:
            data = stream.readline(65537)
            if not data:
                return
            require(data.endswith(b"\n") and len(data) <= 65536, "partial or oversized frame")
            frame = parse(data)
            require(type(frame) is dict, "non-object frame")
            output.put(frame)
    except (OSError, ValueError) as failure:
        output.put({"kind": "transport_error", "message": str(failure)})
    finally:
        output.put(None)


def send(stream, obj):
    data = memoryview(json.dumps(obj, separators=(",", ":"), ensure_ascii=True).encode("ascii") + b"\n")
    while data:
        written = stream.write(data)
        if not written:
            raise OSError("transport write made no progress")
        data = data[written:]
    stream.flush()


def worker(fn, *args):
    thread = threading.Thread(target=fn, args=args, daemon=True)
    thread.start()
    return thread


def dummy_sampler(output, intervals):
    values = {
        "ram": {"available": 32 * GIB, "commit": 10 * GIB, "limit": 128 * GIB},
        "monitor": dict.fromkeys(("dedicated", "shared", "pid_dedicated", "pid_shared", "page_reads",
                                  "disk_read", "disk_write", "pages_input", "page_faults"), 0),
        "adlx": {"vram": 0, "utilization": 0, "temperature": 40, "power": 10, "clock_mhz": 300},
    }
    next_at = dict.fromkeys(values, 0)
    while True:
        now = now_ms()
        for name, sample in values.items():
            if now >= next_at[name]:
                output.put((name, now, sample))
                next_at[name] = now + intervals[name]
        time.sleep(0.005)


def check_unredirected(candidate):
    for part in [candidate, *candidate.parents]:
        require(not (part.lstat().st_file_attributes & 0x400), f"reparse point in {candidate}")


def check_artifacts(approved, mock):
    if mock:
        require(not approved["pins"], "offline fixture cannot name staged artifacts")
        return {}
    approved_paths = {windows_path(name): digest for name, digest in approved["pins"].items()}
    require(len(approved_paths) == len(approved["pins"]), "duplicate Windows paths")
    needed = {windows_path(str(HERE / name)) for name in TOOLS} | {windows_path(sys.executable)}
    require(needed <= set(approved_paths), "missing staged tool or interpreter pin")
    for name, digest in approved_paths.items():
        candidate = Path(name)
        require(candidate.suffix.lower() != ".gguf" and candidate.is_file(), "artifact must be a non-model file")
        check_unredirected(candidate)
        pinned(candidate, digest)
    return approved["pins"]


def readiness(path):
    """Read the first complete record from dummy. Future B1 adapter expects limits then ready."""
    try:
        with path.open("rb") as stream:
            line = stream.readline(8193)
    except FileNotFoundError:
        return None
    require(len(line) <= 8192, "oversized dummy handshake")
    if not line.endswith(b"\n"):
        return None
    row = parse(line)
    require(row["kind"] == "driver_ready", "invalid dummy handshake")
    return [row["pid"], row["process_start_100ns"]]


def run_dummy(directory, approval, approval_hash, prefix, sid, behavior, input_stream, output_stream, *,
              report_child_active=False):
    timeline = []
    child = None
    own = process_identity()

    def emit(tick, kind, **fields):
        timeline.append({"seq": len(timeline) + 1, "ticks_ms": tick, "kind": kind, **fields})

    watch = Watch(approval, emit)
    d = watch.deadlines
    inbox, outbox, samples = (queue.Queue(maxsize=32) for _ in range(3))
    terminal = threading.Event()
    disconnected = threading.Event()

    def read():
        try:
            frames(input_stream, inbox)
        except (OSError, ValueError):
            pass
        finally:
            disconnected.set()

    def write():
        try:
            while True:
                frame = outbox.get()
                send(output_stream, frame)
                if frame["kind"] == "final":
                    terminal.set()
                    return
        except OSError:
            disconnected.set()

    opened = now_ms()
    watch.boot_deadline = opened + d["lease_ms"]
    emit(opened, "supervisor", run_id=approval["run_id"], scope=approval["scope"], supervisor=own,
         approval_sha256=approval_hash, first_lease_deadline_ms=watch.boot_deadline, prefix=prefix,
         monitor_source="synthetic")
    events = None
    try:
        events = NamedEvents(prefix, directory, create=True, sid=sid)

        def stop_now(tick, reason):
            try:
                watch.stop(tick, reason, events.signal)
            except OSError as failure:
                emit(now_ms(), "supervisor_error", reason=f"stop event: {failure}")

        def guarded_signal(name):
            require(watch.violation(now_ms(), disconnected.is_set(), monitor.is_alive()) is None
                    and time.time() < approval["expires_utc"], "signal deadline or authority expired")
            events.signal(name)

        require(now_ms() < watch.boot_deadline, "startup lease expired")
        config = approval["limits"] | dict(zip(("supervisor_pid", "supervisor_start_100ns"), own))
        config_path = directory / "driver-config.json"
        write_json(config_path, config)
        config_hash = sha(config_path)
        emit(now_ms(), "config", sha256=config_hash)
        worker(read)
        worker(write)
        writing = True
        # Windows dummy also uses explicitly labelled synthetic samples. No GPU APIs run.
        monitor = worker(dummy_sampler, samples, {"ram": min(250, d["ram_gap_ms"] // 3),
                                                   "monitor": 2000, "adlx": 2000})
        outstanding, next_challenge, reported = None, 0, None

        while True:
            now = now_ms()
            error = watch.violation(now, disconnected.is_set(), monitor.is_alive())
            if watch.phase in ("waiting", "ready", "running") and time.time() >= approval["expires_utc"]:
                error = "approval expired"
            if error:
                stop_now(now, error)

            if watch.phase in ("waiting", "ready", "running"):
                try:
                    if reported != watch.phase:
                        outbox.put_nowait({"kind": "status", "state": watch.phase, "run_id": approval["run_id"]})
                        reported = watch.phase
                    if report_child_active and watch.phase == "running":
                        with (directory / "child.stdout.log").open("rb") as child_output:
                            if child_output.readline(128).rstrip(b"\r\n") == b"dummy start":
                                outbox.put_nowait({"kind": "status", "state": "child_active", "run_id": approval["run_id"]})
                                report_child_active = False
                    if outstanding is None and now >= next_challenge:
                        outstanding = (secrets.token_hex(16), now + d["lease_ms"])
                        outbox.put_nowait({"kind": "challenge", "nonce": outstanding[0]})
                        emit(now, "challenge", nonce=outstanding[0], deadline_ms=outstanding[1])
                    if not inbox.empty():
                        frame = inbox.get_nowait()
                        now = now_ms()
                        require(not disconnected.is_set() and watch.violation(now) is None
                                and outstanding is not None
                                and frame == {"kind": "renew", "nonce": outstanding[0]},
                                "unexpected or revoked lease response")
                        watch.renew(now, outstanding[1])
                        outstanding, next_challenge = None, now + d["renew_ms"]
                    for _ in range(12):
                        if samples.empty():
                            break
                        name, captured, values = samples.get_nowait()
                        watch.sample(now_ms(), name, captured, values)
                    now = now_ms()
                    error = watch.violation(now, disconnected.is_set(), monitor.is_alive())
                    require(error is None, error)
                    if watch.phase == "waiting" and watch.lease is not None and watch.fresh(now):
                        # This timestamp precedes CreateProcess so the full lifetime is charged.
                        pinned(config_path, config_hash)
                        now = now_ms()
                        require(watch.violation(now, disconnected.is_set(), monitor.is_alive()) is None,
                                "launch conditions changed during config check")
                        with (directory / "child.stdout.log").open("xb") as out, (directory / "child.stderr.log").open("xb") as err:
                            child = subprocess.Popen([sys.executable, "-I", "-B", str(HERE / "hip_i3_supervisor.py"),
                                                      "--dummy-child", str(directory), prefix, behavior],
                                                     cwd=HERE, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
                        watch.launch(now, process_identity(child))
                    elif watch.phase == "ready":
                        claimed = readiness(directory / "driver.jsonl")
                        if claimed is not None and child.poll() is None:
                            now = now_ms()
                            require(watch.violation(now, disconnected.is_set(), monitor.is_alive()) is None,
                                    "start conditions changed")
                            watch.ready(now, claimed, process_identity(child), guarded_signal)
                    elif watch.phase == "running" and now - watch.beat >= d["heartbeat_interval_ms"]:
                        watch.heartbeat(now, guarded_signal)
                except (OSError, ValueError, TypeError, KeyError, queue.Full) as failure:
                    stop_now(now_ms(), str(failure))

            if child is not None:
                code = child.poll()
                now = now_ms()
                if code is not None:
                    actual = watch.child if os.name != "nt" else process_identity(child)
                    watch.exit(now, code, actual)
                    break
                if watch.phase in ("stopping", "confirming") and now >= watch.confirm:
                    emit(now, "operator_required", reason="exit confirmation deadline")
                    break
                if watch.phase == "stopping" and now >= watch.grace:
                    try:
                        watch.escalate(now, process_identity(child), lambda: terminate(child))
                    except (OSError, ValueError) as failure:
                        emit(now, "operator_required", reason=str(failure))
                        break
            elif watch.phase == "stopping":
                break
            time.sleep(0.005)
    except (OSError, ValueError, TypeError, KeyError) as failure:
        emit(now_ms(), "supervisor_error", reason=str(failure))
        if child is not None and child.poll() is None:
            try:
                events.signal("stop")
            except OSError as error:
                emit(now_ms(), "supervisor_error", reason=str(error))
            # A previously unrecorded identity cannot authorize forced termination.
            delay = (d["grace_ms"] + d["exit_confirm_ms"]) / 1000
            try:
                child.wait(timeout=delay)
            except subprocess.TimeoutExpired:
                emit(now_ms(), "operator_required", reason="child exit unconfirmed after supervisor error")
    finally:
        if events is not None:
            events.close()
        log = directory / "supervisor.jsonl"
        with log.open("x", encoding="utf-8", newline="\n") as stream:
            for row in timeline:
                stream.write(json.dumps(row, ensure_ascii=True) + "\n")
        closed = BASE_RAW if child is None or child.poll() is not None else {"supervisor.jsonl", "driver-config.json"}
        existing = {name for name in closed if (directory / name).is_file()}
        result = {"kind": "final", "run_id": approval["run_id"], "manifest": raw_manifest(directory, existing)}
        write_json(directory.with_name(directory.name + ".raw-manifest.json"), result["manifest"])
        if "writing" in locals():
            outbox.put(result, timeout=1)
            terminal.wait(2)
        else:
            send(output_stream, result)
    return 0 if (watch.ended == "running" and child.returncode == 0) else 1


def main():
    # -I removes the script directory. Only the known staged location is added below.
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("pre-audit", "non-model", "model", "offline-mock"))
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--approval", type=Path, required=True)
    parser.add_argument("--approval-sha", required=True)
    parser.add_argument("--sid")
    parser.add_argument("--out-root", type=Path)
    parser.add_argument("--behavior", choices=("normal", "hang", "cooperative"), default="normal")
    args = parser.parse_args()
    if args.mode == "model":
        print("HOLD: executable model mode is disabled in B2 review", file=sys.stderr)
        return 3
    mock = args.mode == "offline-mock"
    if mock:
        require(sys.platform == "linux" and args.out_root is not None, "offline mock is local Linux only")
    else:
        require(os.name == "nt" and args.out_root is None and args.behavior == "normal" and HERE == STAGING.resolve()
                and re.fullmatch(r"S-1-(?:[0-9]+-)*[0-9]+", args.sid or ""), "invalid Windows staging or SID")
        require(args.approval.resolve() == STAGING / "approvals" / f"{args.run_id}.json", "approval path mismatch")
    require(RUN.fullmatch(args.run_id), "invalid run ID")
    if not mock:
        check_unredirected(args.approval)
    raw = args.approval.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == args.approval_sha, "approval SHA-256 mismatch")
    approved = validate_approval(parse(raw), args.mode, args.run_id)
    require(time.time() < approved["expires_utc"], "approval expired")
    actual_pins = check_artifacts(approved, mock)
    require(time.time() < approved["expires_utc"], "approval expired during provenance validation")
    root = args.out_root if mock else ROOT
    if not mock:
        check_unredirected(root)
    directory = root / args.run_id
    directory.mkdir(mode=0o700)
    if args.mode == "pre-audit":
        path = directory / "pre-audit.json"
        modules = {}
        for name in ("Evox2.Memory.psm1", "Evox2.OsStartup.psm1", "Evox2.Common.psm1"):
            matches = [file for file in actual_pins if windows_path(file).name.lower() == name.lower()]
            require(len(matches) == 1, f"missing or ambiguous standard module: {name}")
            modules[name] = str(windows_path(matches[0]))
        executable = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        with (directory / "pre-audit.stdout.log").open("xb") as out, (directory / "pre-audit.stderr.log").open("xb") as err:
            status = subprocess.run([str(executable), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File",
                                     str(HERE / "Get-HipI3PreAudit.ps1"), "-MemoryModule", modules["Evox2.Memory.psm1"],
                                     "-StartupModule", modules["Evox2.OsStartup.psm1"], "-CommonModule",
                                     modules["Evox2.Common.psm1"]], stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                    cwd=HERE, timeout=45, check=False)
        names = {path.name, "pre-audit.stdout.log", "pre-audit.stderr.log"}
        try:
            require(status.returncode == 0, "read-only host probe failed")
            snapshot = parse((directory / "pre-audit.stdout.log").read_bytes())
        except (ValueError, OSError) as failure:
            snapshot = {"error": str(failure)}
        write_json(path, {"run_id": args.run_id, "status": "HOLD", "kind": "read-only-pre-audit",
                          "approval_sha256": args.approval_sha, "pins": actual_pins, "host": snapshot})
        send(sys.stdout.buffer, {"kind": "final", "run_id": args.run_id, "manifest": raw_manifest(directory, names)})
        return int("error" in snapshot)
    # A blocking daemon reader must not hold a buffered stdin lock at interpreter shutdown.
    # The descriptor remains open until process exit, which also interrupts the read.
    input_stream = os.fdopen(os.dup(sys.stdin.fileno()), "rb", buffering=0)
    output_stream = os.fdopen(os.dup(sys.stdout.fileno()), "wb", buffering=0)
    return run_dummy(directory, approved, args.approval_sha, "Local\\Evox2I3Load-" + args.run_id,
                     args.sid, args.behavior, input_stream, output_stream, report_child_active=mock)


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1 and sys.argv[1] == "--dummy-child":
            require(len(sys.argv) == 5, "invalid internal dummy arguments")
            from dummy_child import main as dummy
            raise SystemExit(dummy(Path(sys.argv[2]), sys.argv[3], sys.argv[4]))
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as failure:
        print(str(failure), file=sys.stderr)
        raise SystemExit(1)
