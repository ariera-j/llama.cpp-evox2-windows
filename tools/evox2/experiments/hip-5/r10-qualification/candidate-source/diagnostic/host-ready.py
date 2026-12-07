"""Exercise the GPU host's ready/EOF path with no sample or Method 2 request."""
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
        "-PdhSource", str(stage / "live" / "PpGpuPdh.cs")]
guard = MemoryLimit(windows_process_metrics(-1), "ready-test supervisor")
child = Child(args, log, "gpu-host", owned=True)
try:
    child.request("ready")
    while True:
        now = tick()
        guard.sample(tick)
        result = child.response(now, 2000)
        if result:
            record, _ = result
            require(record["kind"] == "ready", "wrong initialization response")
            break
        time.sleep(0.01)
finally:
    release = close_owned(child, 1)
print(json.dumps({"ready": record, "end": release}))
require(release["released"] and not release["forced"] and release["exit"] == 0 and
        not release["output_error"], "GPU host EOF release unconfirmed")
