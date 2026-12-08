"""At most three read-only Task Scheduler + boot + PDH observations."""
import json
from pathlib import Path
import sys
import time

stage = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(stage / "live"), str(stage / "r1")]

from adapters import bracket
from supervisor import GAPS, fresh
from run_limits import MemoryLimit, windows_process_metrics
from transport import Child, close_owned, require, tick

log = stage / "host-task"
log.mkdir()
power = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
args = [power, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
        "-File", str(stage / "live" / "Read-PpGpuHost.ps1"), "-Standard", str(stage / "standard"),
        "-PdhSource", str(stage / "live" / "PpGpuPdh.cs"), "-PModeTaskLimit", "3"]
guard = MemoryLimit(windows_process_metrics(-1), "GPU host diagnostic supervisor")
memory = []
child = Child(args, log, "gpu-host", owned=True)

def checkpoint():
    guard.sample(tick, emit=lambda *row: memory.append(row))
    child.healthy()

def request(op, deadline, *, allow_exit=False):
    if not allow_exit:
        checkpoint()
    else:
        guard.sample(tick, emit=lambda *row: memory.append(row))
    issued = tick()
    child.request(op)
    while True:
        now = tick()
        if not allow_exit:
            checkpoint()
        else:
            guard.sample(tick, emit=lambda *row: memory.append(row))
        result = child.response(now, deadline, allow_exit=allow_exit)
        if result:
            record, received = result
            return record, issued, received
        time.sleep(0.01)

records = []
error = None
shutdown_audit = None
shutdown_audit_ok = False
try:
    ready, _, _ = request("ready", 5000)
    require(ready["kind"] == "ready", "wrong GPU host initialization response")
    startup_audit = ready.get("startup_audit")
    require(type(startup_audit) is dict and startup_audit.get("ok") is True and
            (startup_audit.get("direct_probe_check") or {}).get("checked") is True and
            (startup_audit.get("direct_probe_check") or {}).get("probe_succeeded") is False and
            (startup_audit.get("direct_probe_check") or {}).get("open_result") == 5,
            "GPU host startup audit failed")
    for index in range(3):
        if index:
            until = issued + 1400
            while tick() < until:
                checkpoint()
                time.sleep(0.01)
        # Let the read-only caller return its complete measurements even if the 1 s gate fails.
        row, issued, received = request("sample", 7500)
        begin, end = bracket(row, received, 7500)
        record = {"issued": issued, "received": received, "host_ms": end - begin,
                  "total_age_ms": received - min(issued, begin), "frame": row}
        records.append(record)
        require(row["kind"] == "gpu_host" and row["boot"] == row["boot_end"] == "134411983495000000" and
                row["boot_record"] == row["boot_end_record"] == 72414 and
                row["pmode"] == "Performance" and fresh(received, begin, GAPS["gpu"]),
                "inconsistent or stale GPU host frame")
        luid = sys.argv[1]
        matches = [c for c in row["counters"] if "(" + luid + "_" in c["path"].casefold()]
        expected = {f"\\gpu adapter memory({luid}_phys_0)\\{field} usage"
                    for field in ("dedicated", "shared")}
        require(len(matches) == 2 and {c["path"].casefold() for c in matches} == expected and
                all(c["status"] == 0 and type(c["value"]) is int and c["value"] >= 0 for c in matches),
                "missing or ambiguous bound PDH usage")
        require(record["total_age_ms"] <= 1000, "host-only bracket already exceeds 1000 ms")
    closed, _, _ = request("shutdown", 2000, allow_exit=True)
    shutdown_audit = closed.get("shutdown_audit")
    require(closed.get("kind") == "closed" and type(shutdown_audit) is dict and
            shutdown_audit.get("ok") is True and shutdown_audit.get("matched_startup") is True,
            "GPU host shutdown audit failed")
    shutdown_audit_ok = True
except (OSError, ValueError) as exc:
    error = str(exc)
finally:
    release = close_owned(child, 0 if error and "timeout" in error else 1)
    release["qpc_diagnostics"] = child.diagnostic_summary()
print(json.dumps({"ready": locals().get("ready"), "records": records,
                  "shutdown_audit": shutdown_audit, "shutdown_audit_ok": shutdown_audit_ok,
                  "error": error, "release": release, "supervisor_memory": memory}))
raise SystemExit(0 if not error and len(records) == 3 and shutdown_audit_ok and release["released"] and
                 not release["forced"] and release["exit"] == 0 else 23)
