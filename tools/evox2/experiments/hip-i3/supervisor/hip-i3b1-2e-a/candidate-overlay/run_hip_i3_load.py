"""One-run C3 controller. Extracted B2 dialogue and bounded transport lifecycle."""
import argparse
from pathlib import Path
import queue
import subprocess
import sys
import time

if __name__ == "__main__" and sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from hip_i3_c3_contract import (HERE, PROFILES, PYTHON, PYTHON_DLL, ROOT, STAGING, MODEL, capsule, tools_for, verify_c3_raw, verify_local_source_pins)
from hip_i3_contract import HEX, RUN, parse, pinned, require, windows_path, write_json
from hip_i3_supervisor import frames, send, worker

SSH_OPTIONS = ("-F", "/dev/null", "-o", "BatchMode=yes", "-o", "ControlMaster=no",
               "-o", "ControlPath=none", "-o", "StrictHostKeyChecking=yes")
HOST = "<EVOX2_RUNNER_HOST>"
TRANSPORT_LIMIT = 150


def remote_command(approved, digest):
    pins = {windows_path(name): value for name, value in approved["pins"].items()}
    verify_local_source_pins(approved)
    tool_hashes = "".join(pins[STAGING / name] for name in tools_for(approved["profile"]))
    return ["ssh", *SSH_OPTIONS, HOST, "powershell.exe", "-NoProfile", "-NonInteractive",
            "-ExecutionPolicy", "RemoteSigned", "-File", (STAGING / "Invoke-HipI3C3.ps1").as_posix(),
            "-Mode", approved["profile"], "-RunId", approved["run_id"], "-ApprovalSha", digest,
            "-ToolHashes", tool_hashes, "-PythonSha", pins[PYTHON], "-PythonDllSha", pins[PYTHON_DLL]]


def dialogue(process, run_id, timeout, live, *, answer=lambda _frame: True, on_status=lambda _state: None):
    deadline = time.monotonic() + timeout
    incoming = queue.Queue(maxsize=32)
    worker(frames, process.stdout, incoming)
    final = None
    observed = set()
    while True:
        try:
            frame = incoming.get(timeout=max(0, deadline - time.monotonic()))
        except queue.Empty as exc:
            raise TimeoutError("controller deadline expired; remote exit unconfirmed") from exc
        if frame is None:
            break
        require(final is None, "unexpected frame after final")
        if frame.get("kind") == "challenge":
            nonce = frame.get("nonce")
            require(live and set(frame) == {"kind", "nonce"} and type(nonce) is str
                    and RUN.fullmatch(nonce) and nonce not in observed, "invalid supervisor challenge")
            observed.add(nonce)
            if answer(frame):
                send(process.stdin, {"kind": "renew", "nonce": nonce})
        elif frame.get("kind") == "status":
            require(live and set(frame) == {"kind", "state", "run_id"} and frame["run_id"] == run_id
                    and frame["state"] in ("waiting", "ready", "running", "child_active"), "invalid supervisor state")
            on_status(frame["state"])
        else:
            require(set(frame) == {"kind", "run_id", "manifest"} and frame["kind"] == "final"
                    and frame["run_id"] == run_id, "invalid supervisor status")
            final = frame["manifest"]
    require(final is not None, "supervisor terminal record missing; child exit unconfirmed")
    code = process.wait(timeout=max(0, deadline - time.monotonic()))
    require(code in (0, 1), "supervisor/SSH transport exit unconfirmed")
    return code, final


def conduct(command, run_id, timeout, stderr, live, answer=lambda _frame: True, *, on_status=lambda _state: None):
    with stderr.open("xb") as errors:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors)
        try:
            return dialogue(process, run_id, timeout, live, answer=answer, on_status=on_status)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            # An exit observed before local cleanup is transport evidence, even without a final frame.
            exc.ssh_code = process.poll()
            raise
        finally:
            try:
                process.stdin.close()
            except BrokenPipeError:
                pass
            # Close only the local transport on failure. Remote exit needs independent evidence.
            if process.poll() is None:
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            process.stdout.close()



def collect(run_id, manifest, destination):
    require(RUN.fullmatch(run_id), "invalid recovery run")
    verify_c3_raw(None, manifest, {"supervisor.jsonl", "lifecycle.json", "provenance.json"})
    sources = [f"{HOST}:{ROOT.as_posix()}/{run_id}/{name}" for name in sorted(manifest)]
    with (destination.parent / "scp.log").open("xb") as log:
        return subprocess.run(["scp", "-B", *SSH_OPTIONS, *sources, str(destination)], check=False, timeout=180,
                              stdin=subprocess.DEVNULL, stdout=log, stderr=log).returncode


def replay_local(folder, approved_file, digest):
    manifest = folder / "remote-manifest.json"
    result = folder / "independent-result.json"
    process = subprocess.run([sys.executable, "-I", "-B", str(HERE / "audit_hip_i3_c3.py"),
                              str(folder / "raw"), str(approved_file), str(manifest), str(result),
                              "--approval-sha", digest], check=False)
    return process.returncode


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=(*PROFILES, "recover", "model"))
    parser.add_argument("--approval", type=Path)
    parser.add_argument("--approval-sha")
    parser.add_argument("--out-root", type=Path)
    args = parser.parse_args(argv)
    if args.mode == "model":
        print("HOLD: model execution is disabled", file=sys.stderr)
        return 3
    require(args.approval and args.approval_sha and HEX.fullmatch(args.approval_sha) and args.out_root,
            "approval and output root are required")
    pinned(args.approval, args.approval_sha)
    data = parse(args.approval.read_bytes())
    profile = data["profile"] if args.mode == "recover" else args.mode
    approved = capsule(data, profile, data["run_id"])
    folder = args.out_root / approved["run_id"]
    if args.mode == "recover":
        pinned(folder / "approval.json", args.approval_sha)
        manifest = parse((folder / "remote-manifest.json").read_bytes())
        run = parse((folder / "transport-result.json").read_bytes())
        raw = folder / "raw"
        raw.mkdir(mode=0o700)
        code = collect(approved["run_id"], manifest, raw)
        write_json(folder / "recovery-result.json", {"scp_code": code})
        if code:
            return 1
        verify_c3_raw(raw, manifest, {"supervisor.jsonl", "lifecycle.json", "provenance.json"})
        replay_code = replay_local(folder, folder / "approval.json", args.approval_sha)
        return int(replay_code != 0 or run["ssh_code"] != 0)
    require(time.time() < approved["expires_utc"], "approval expired")
    command = remote_command(approved, args.approval_sha)
    folder.mkdir(mode=0o700)
    (folder / "approval.json").write_bytes(args.approval.read_bytes())
    try:
        code, manifest = conduct(command, approved["run_id"], 900 if profile == MODEL else TRANSPORT_LIMIT, folder / "ssh.stderr.log", True,
                                 answer=lambda _: time.time() < approved["expires_utc"])
        verify_c3_raw(None, manifest, {"supervisor.jsonl", "lifecycle.json", "provenance.json"})
        write_json(folder / "remote-manifest.json", manifest)
        write_json(folder / "transport-result.json", {"ssh_code": code, "status": "AWAITING_RECOVERY"})
        return code
    except (OSError, ValueError, TimeoutError, subprocess.SubprocessError) as exc:
        write_json(folder / "transport-result.json",
                   {"ssh_code": getattr(exc, "ssh_code", None), "status": "UNCONFIRMED", "reason": str(exc)})
        return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
