"""Exercise the GPU host's ready/shutdown audit path with no sample request."""
import json
from pathlib import Path
import sys
import time

stage = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(stage / "live"), str(stage / "r1")]

from run_limits import MemoryLimit, windows_process_metrics
from transport import Child, close_owned, require, tick

log = stage / "host-ready"
log.mkdir()
power = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
args = [power, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
        "-File", str(stage / "live" / "Read-PpGpuHost.ps1"), "-Standard", str(stage / "standard"),
        "-PdhSource", str(stage / "live" / "PpGpuPdh.cs"), "-PModeTaskLimit", "1"]
guard = MemoryLimit(windows_process_metrics(-1), "ready-test supervisor")
child = Child(args, log, "gpu-host", owned=True)
record = None
closed = None
try:
    child.request("ready")
    while True:
        now = tick()
        guard.sample(tick)
        result = child.response(now, 5000)
        if result:
            record, _ = result
            require(record["kind"] == "ready" and (record.get("startup_audit") or {}).get("ok") is True,
                    "wrong initialization response")
            break
        time.sleep(0.01)
    child.request("shutdown")
    while True:
        now = tick()
        guard.sample(tick)
        result = child.response(now, 2000, allow_exit=True)
        if result:
            closed, _ = result
            require(closed["kind"] == "closed" and (closed.get("shutdown_audit") or {}).get("ok") is True,
                    "wrong shutdown audit response")
            break
        time.sleep(0.01)
finally:
    release = close_owned(child, 1)
    release["qpc_diagnostics"] = child.diagnostic_summary()
print(json.dumps({"ready": record, "closed": closed, "end": release}))
require(release["released"] and not release["forced"] and release["exit"] == 0 and
        not release["output_error"], "GPU host shutdown release unconfirmed")
