"""One-run controller. Future Windows launch is limited to pre-audit or dummy."""
import argparse
import hashlib
from pathlib import Path
import queue
import subprocess
import sys
import time
import uuid

from hip_i3_contract import BASE_RAW, HEX, PRE_RAW, RUN, jsonl, parse, require, sha, validate_approval, verify_raw, windows_path, write_json
from hip_i3_supervisor import HERE, ROOT, STAGING, TOOLS, frames, send, worker

SSH_OPTIONS = ("-F", "/dev/null", "-o", "BatchMode=yes", "-o", "ControlMaster=no",
               "-o", "ControlPath=none", "-o", "StrictHostKeyChecking=yes")
HOST = "evox2-runner@192.168.240.38"


def remote_command(mode, run_id, digest, python, python_digest):
    # The only shell arguments are enumerated values, lowercase hex and restricted paths.
    require(mode in ("pre-audit", "non-model") and RUN.fullmatch(run_id) and HEX.fullmatch(digest) and HEX.fullmatch(python_digest),
            "unapproved remote command")
    import re
    expected = windows_path(python)
    require(re.fullmatch(r"[A-Za-z]:\\[A-Za-z0-9_.\\-]+\.exe", str(expected)), "unsupported Python path")
    return ["ssh", *SSH_OPTIONS, HOST, "powershell.exe", "-NoProfile", "-NonInteractive",
            "-ExecutionPolicy", "RemoteSigned", "-File", f"{STAGING}/Invoke-HipI3LoadSupervisor.ps1",
            "-Mode", mode, "-RunId", run_id, "-ApprovalSha", digest, "-ToolHashes",
            "".join(sha(HERE / name) for name in TOOLS), "-PythonSha", python_digest, "-PythonExe", str(expected)]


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


def collect(source, destination, manifest):
    verify_raw(None, manifest, {"supervisor.jsonl"} if "supervisor.jsonl" in manifest else {"pre-audit.json"})
    # Use SFTP-backed SCP (OpenSSH default); each name is an exact source, with no wildcard.
    require(manifest, "remote manifest is empty")
    sources = [f"{HOST}:{source}/{name}" for name in sorted(manifest)]
    with (destination.parent / "scp.stderr.log").open("xb") as log:
        subprocess.run(["scp", "-B", *SSH_OPTIONS, *sources, str(destination)], check=True, timeout=180,
                       stdin=subprocess.DEVNULL, stdout=log, stderr=log)


def conduct(command, run_id, timeout, stderr, live, answer=lambda _frame: True, *, on_status=lambda _state: None):
    with stderr.open("xb") as errors:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors)
        try:
            return dialogue(process, run_id, timeout, live, answer=answer, on_status=on_status)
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("new-id", "pre-audit", "non-model", "model"))
    parser.add_argument("--approval", type=Path)
    parser.add_argument("--approval-sha")
    parser.add_argument("--out-root", type=Path)
    parser.add_argument("--python-exe")
    args = parser.parse_args(argv)
    if args.mode == "new-id":
        print(uuid.uuid4().hex)
        return 0
    if args.mode == "model":
        print("HOLD: executable model mode is disabled in B2 review", file=sys.stderr)
        return 3
    require(args.approval and args.out_root and args.python_exe, "approval, output root and staged Python path required")
    data = args.approval.read_bytes()
    require(hashlib.sha256(data).hexdigest() == args.approval_sha, "approval SHA-256 mismatch")
    approval = parse(data)
    run_id = approval["run_id"]
    validate_approval(approval, args.mode, run_id)
    require(time.time() < approval["expires_utc"], "approval expired")
    pins = {windows_path(name): digest for name, digest in approval["pins"].items()}
    needed = {windows_path(f"{STAGING}/{name}"): sha(HERE / name)
              for name in TOOLS}
    require(all(pins.get(name) == digest for name, digest in needed.items()), "staging approval pin mismatch")
    python_digest = pins[windows_path(args.python_exe)]
    command = remote_command(args.mode, run_id, args.approval_sha, args.python_exe, python_digest)
    folder = args.out_root / run_id
    folder.mkdir(mode=0o700)
    (folder / "approval.json").write_bytes(data)
    raw = folder / "raw"
    raw.mkdir(mode=0o700)
    live = args.mode == "non-model"
    limit = approval["limits"]["wall_ms"] / 1000 + 90 if live else 90
    try:
        code, manifest = conduct(command, run_id, limit, folder / "ssh.stderr.log", live)
        write_json(folder / "remote-manifest.json", manifest)
        required = BASE_RAW if live else PRE_RAW
        # Retrieve closed partial evidence after an explicitly reported failed run.
        minimum = required if code == 0 else ({"supervisor.jsonl"} if live else required)
        verify_raw(None, manifest, minimum)
        require(set(manifest) <= required, "unexpected raw artifact for execution mode")
        collect(f"{ROOT}/{run_id}", raw, manifest)
        verify_raw(raw, manifest, minimum)
        if live:
            from audit_hip_i3_load import audit_dummy
            report = audit_dummy(raw, approval, args.approval_sha, manifest)
        else:
            pre = parse((raw / "pre-audit.json").read_bytes())
            require(pre["run_id"] == run_id and pre["approval_sha256"] == args.approval_sha
                    and pre["pins"] == approval["pins"] and pre["status"] == "HOLD", "pre-audit report mismatch")
            report = {"status": "HOLD", "reason": "read-only pre-audit", "verified_scope": "read_only_pre_audit",
                      "host": pre["host"]}
        if code:
            unconfirmed = live and any(row["kind"] == "operator_required"
                                       for row in jsonl(raw / "supervisor.jsonl"))
            report = {"status": "UNCONFIRMED" if unconfirmed else "FAIL",
                      "reason": "supervisor reported failure", "evidence": report}
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        report = {"status": "UNCONFIRMED", "reason": str(exc)}
    write_json(folder / "result.json", report)
    label = {"NON_MODEL_PASS": "NON_MODEL_PASS monitor_source=synthetic verified_scope=dummy_supervision",
             "HOLD": "HOLD verified_scope=read_only_pre_audit"}.get(report["status"], report["status"])
    print(label, folder)
    return 0 if report["status"] == "NON_MODEL_PASS" or (not live and report["status"] == "HOLD") else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError) as failure:
        print(str(failure), file=sys.stderr)
        raise SystemExit(1)
