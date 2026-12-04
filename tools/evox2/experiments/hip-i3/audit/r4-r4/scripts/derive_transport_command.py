"""Render the R4 command and candidate cmd digest for the reviewed non-PTY OpenSSH route."""

import argparse
from hashlib import sha256
import json
import re


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id")
    parser.add_argument("approval_sha")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{32}", args.run_id):
        parser.error("run_id must contain 32 lowercase hex digits")
    if not re.fullmatch(r"[0-9a-f]{64}", args.approval_sha):
        parser.error("approval_sha must contain 64 lowercase hex digits")

    remote_command = (
        r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
        r" -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned"
        r" -File C:\llama-build\automation\evox2-r4-audit\Invoke-HipI3C3C0A2.ps1"
        f" -RunId {args.run_id} -ApprovalSha {args.approval_sha}"
    )
    cmd_command_line = f'"c:\\windows\\system32\\cmd.exe" /c "{remote_command}"'
    raw = cmd_command_line.encode("utf-16-le")
    print(json.dumps({
        "ssh_remote_command": remote_command,
        "candidate_cmd_command_line": cmd_command_line,
        "utf16le_bytes": len(raw),
        "candidate_transport_command_sha256": sha256(raw).hexdigest(),
    }, indent=2))


if __name__ == "__main__":
    main()
