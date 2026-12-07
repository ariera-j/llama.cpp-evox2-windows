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

def request(op, deadline):
    checkpoint()
    issued = tick()
    child.request(op)
    while True:
        now = tick()
        checkpoint()
        result = child.response(now, deadline)
        if result:
            record, received = result
            return record, issued, received
        time.sleep(0.01)

records = []
error = None
try:
    ready, _, _ = request("ready", 2000)
    require(ready["kind"] == "ready", "wrong GPU host initialization response")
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
        require(row["kind"] == "gpu_host" and row["boot"] == row["boot_end"] and
                row["boot_record"] == row["boot_end_record"] == 72183 and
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
except (OSError, ValueError) as exc:
    error = str(exc)
finally:
    release = close_owned(child, 0 if error and "timeout" in error else 0.1)
print(json.dumps({"ready": locals().get("ready"), "records": records,
                  "error": error, "release": release, "supervisor_memory": memory}))
raise SystemExit(0 if not error and len(records) == 3 and release["released"] and
                 not release["forced"] and release["exit"] == 0 else 23)
