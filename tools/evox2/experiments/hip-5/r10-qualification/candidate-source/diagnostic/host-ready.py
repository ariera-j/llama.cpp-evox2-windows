"""Exercise the Plan B GPU host and P-MODE observer ready/shutdown audit paths with no sample request."""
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
host_args = [power, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
             "-File", str(stage / "live" / "Read-PpGpuHost.ps1"),
             "-PdhSource", str(stage / "live" / "PpGpuPdh.cs")]
pmode_args = [power, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
              "-File", str(stage / "live" / "Read-PpPModeObserver.ps1"),
              "-Standard", str(stage / "standard"), "-PModeTaskLimit", "1"]
guard = MemoryLimit(windows_process_metrics(-1), "ready-test supervisor")
host = Child(host_args, log, "gpu-host", owned=True)
pmode = Child(pmode_args, log, "pmode", owned=True)
records = {}
closed = {}
try:
    host.request("ready")
    pmode.request("ready")
    waiting = {"gpu-host": host, "pmode": pmode}
    while waiting:
        now = tick()
        guard.sample(tick)
        for name in list(waiting):
            result = waiting[name].response(now, 5000)
            if result:
                rec, _ = result
                require(rec["kind"] == "ready" and (rec.get("startup_audit") or {}).get("ok") is True,
                        f"{name}: wrong initialization response")
                records[name] = rec
                del waiting[name]
        if waiting:
            time.sleep(0.01)
    host.request("shutdown")
    pmode.request("shutdown")
    closing = {"gpu-host": host, "pmode": pmode}
    while closing:
        now = tick()
        guard.sample(tick)
        for name in list(closing):
            result = closing[name].response(now, 2000, allow_exit=True)
            if result:
                rec, _ = result
                require(rec["kind"] == "closed" and (rec.get("shutdown_audit") or {}).get("ok") is True,
                        f"{name}: wrong shutdown audit response")
                closed[name] = rec
                del closing[name]
        if closing:
            time.sleep(0.01)
finally:
    ends = {}
    for name, child in (("gpu-host", host), ("pmode", pmode)):
        release = close_owned(child, 1)
        release["qpc_diagnostics"] = child.diagnostic_summary()
        ends[name] = release
print(json.dumps({"ready": records, "closed": closed, "end": ends}))
for name, release in ends.items():
    require(release["released"] and not release["forced"] and release["exit"] == 0 and
            not release["output_error"], f"{name} shutdown release unconfirmed")
