#!/usr/bin/env python3
"""HIP-4B-3 orchestrator: precheck -> fixed (1 run) -> gate check -> rotate (1 run)."""
import json
import subprocess
import sys
from pathlib import Path

STAGE = Path(r"C:\llama-build\_logs\codex\hip4b3-stage")


def run_step(cmd: list[str], name: str) -> int:
    print(f"=== STEP: {name} ===", flush=True)
    p = subprocess.run(cmd, text=True)
    print(f"=== STEP {name} EXIT={p.returncode} ===", flush=True)
    return p.returncode


def main() -> int:
    if run_step([sys.executable, str(STAGE / "hip4b3_precheck.py")], "precheck") != 0:
        print("HOLD: precheck failed", file=sys.stderr)
        return 1

    for mode in ("fixed", "rotate"):
        rc = run_step(
            [
                "powershell.exe", "-NoProfile", "-NonInteractive",
                "-ExecutionPolicy", "RemoteSigned",
                "-File", str(STAGE / "hip4b3_run_mode.ps1"),
                "-Mode", mode,
            ],
            f"run_{mode}",
        )
        if rc != 0:
            print(f"HOLD: {mode} failed or recovery/event gate failed (rc={rc})", file=sys.stderr)
            return rc

    print("ALL_HIP4B3_GATES_PASS", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
