"""Bounded, single-process read-only qualification on Windows."""
import json
from pathlib import Path
import sys
import time

stage = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(stage / "live"))
sys.path.insert(0, str(stage / "r1"))

from run_limits import MemoryLimit, windows_process_metrics
from transport import Child, close_owned, require, tick


def main():
    phase = sys.argv[1]
    script, limit = {
        "pmode": ("Read-PModeOnce.ps1", 3000),
        "pdh": ("Measure-Pdh.ps1", 6000),
        "dxgi": ("Read-DxgiOnce.ps1", 3000),
        "deadline": ("Wait-PastDeadline.ps1", 1000),
    }[phase]
    output = stage / f"read-{phase}"
    output.mkdir()
    self_memory = MemoryLimit(windows_process_metrics(-1), "diagnostic supervisor")
    power = Path(r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe")
    argv = [str(power), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
            "-File", str(stage / "diagnostic" / script), *sys.argv[2:]]
    child = Child(argv, output, phase, oneshot=True, owned=True)
    error = None
    payload = None
    try:
        while True:
            now = tick()
            self_memory.sample(tick)
            sample = child.response(now, limit)
            if sample is not None:
                payload, received = sample
                break
            time.sleep(0.01)
    except (ValueError, OSError) as exc:
        error = str(exc)
    post = close_owned(child, 0 if error and "timeout" in error else 0.05)
    require(post["released"], "original child remains live")
    print(json.dumps({"payload": payload, "reason": error, "release": post["identity_release"],
                      "forced": post["forced"], "wall_ms": tick() - child.started}))
    if phase == "deadline":
        return 0 if post["forced"] and error and "timeout" in error else 1
    if error or post["forced"] or post["output_error"]:
        return 1
    if phase == "pmode":
        mode = payload["pmode"]
        if not (mode["ProbeSucceeded"] is True and mode["Mode"] == "Performance" and
                mode["Transport"] == "Direct" and mode["MethodId"] == 2 and
                mode["CloseResult"] == 0):
            return 23
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
