"""Plan B GPU-less diagnostic: independent native PDH gpu-host (<=1000 ms) and P-MODE task observer (<=2500 ms)."""
import json
from pathlib import Path
import sys
import time

stage = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(stage / "live"), str(stage / "r1")]

from adapters import PMODE_SPAN, bracket, pmode as validate_pmode
from supervisor import GAPS, fresh
from run_limits import MemoryLimit, windows_process_metrics
from transport import Child, close_owned, require, tick

require(len(sys.argv) >= 4, "usage: host-task.py <luid> <boot_filetime> <boot_record>")
luid = sys.argv[1].casefold()
boot_filetime = sys.argv[2]
boot_record = int(sys.argv[3])
binding = {"adapter": luid, "boot": boot_filetime, "pmode": "Performance", "segment": "local"}

log = stage / "host-task"
log.mkdir()
power = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
host_args = [power, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
             "-File", str(stage / "live" / "Read-PpGpuHost.ps1"),
             "-PdhSource", str(stage / "live" / "PpGpuPdh.cs")]
pmode_args = [power, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
              "-File", str(stage / "live" / "Read-PpPModeObserver.ps1"),
              "-Standard", str(stage / "standard"), "-PModeTaskLimit", "3",
              "-TaskTimeoutMs", str(PMODE_SPAN)]
guard = MemoryLimit(windows_process_metrics(-1), "Plan B host-task diagnostic supervisor")
memory = []
host = Child(host_args, log, "gpu-host", owned=True)
pmode_child = Child(pmode_args, log, "pmode", owned=True)


def checkpoint(*, allow_exit=False):
    guard.sample(tick, emit=lambda *row: memory.append(row))
    if not allow_exit:
        host.healthy()
        pmode_child.healthy()


def wait_both(ops, deadlines, *, allow_exit=False):
    issued = {}
    results = {}
    for name, (child, op) in ops.items():
        checkpoint(allow_exit=allow_exit)
        issued[name] = tick()
        child.request(op)
    while len(results) < len(ops):
        now = tick()
        checkpoint(allow_exit=allow_exit)
        for name, (child, _) in ops.items():
            if name in results:
                continue
            res = child.response(now, deadlines[name], allow_exit=allow_exit)
            if res:
                record, received = res
                results[name] = (record, issued[name], received)
        if len(results) < len(ops):
            time.sleep(0.01)
    return results


host_records = []
pmode_records = []
error = None
ready = {}
shutdown_audit = {}
shutdown_audit_ok = {"gpu-host": False, "pmode": False}
prev_pmode_capture = None
prev_pmode_write = None
prev_pmode_captured_at = None

try:
    res = wait_both({"gpu-host": (host, "ready"), "pmode": (pmode_child, "ready")},
                    {"gpu-host": 5000, "pmode": 5000})
    host_ready, _, _ = res["gpu-host"]
    pmode_ready, _, _ = res["pmode"]
    ready = {"gpu-host": host_ready, "pmode": pmode_ready}
    require(host_ready["kind"] == "ready" and (host_ready.get("startup_audit") or {}).get("ok") is True and
            (host_ready["startup_audit"].get("boot") or {}).get("filetime") == boot_filetime and
            (host_ready["startup_audit"].get("boot") or {}).get("record") == boot_record,
            "GPU host startup audit failed or boot mismatch")
    pm_audit = pmode_ready.get("startup_audit")
    require(pmode_ready["kind"] == "ready" and type(pm_audit) is dict and pm_audit.get("ok") is True and
            (pm_audit.get("boot") or {}).get("filetime") == boot_filetime and
            (pm_audit.get("boot") or {}).get("record") == boot_record and
            (pm_audit.get("direct_probe_check") or {}).get("checked") is True and
            (pm_audit.get("direct_probe_check") or {}).get("probe_succeeded") is False and
            (pm_audit.get("direct_probe_check") or {}).get("open_result") == 5,
            "P-MODE observer startup audit failed or boot mismatch")

    slot_start = None
    for index in range(3):
        if index:
            until = slot_start + 1400
            while tick() < until:
                checkpoint()
                time.sleep(0.01)
        slot_start = tick()
        # Issue gpu-host and pmode concurrently; gpu-host must stay <= 1000 ms while pmode runs up to 2500 ms.
        both = wait_both({"gpu-host": (host, "sample"), "pmode": (pmode_child, "sample")},
                         {"gpu-host": 1000, "pmode": PMODE_SPAN})
        h_row, h_issued, h_recv = both["gpu-host"]
        h_begin, h_end = bracket(h_row, h_recv, 1000)
        h_rec = {"issued": h_issued, "received": h_recv, "host_ms": h_end - h_begin,
                 "total_age_ms": h_recv - min(h_issued, h_begin), "frame": h_row}
        host_records.append(h_rec)
        require(h_row["kind"] == "gpu_host" and h_row["boot"] == h_row["boot_end"] == boot_filetime and
                h_row["boot_record"] == h_row["boot_end_record"] == boot_record and
                fresh(h_recv, h_begin, GAPS["gpu"]), "inconsistent or stale GPU host frame")
        matches = [c for c in h_row["counters"] if "(" + luid + "_" in c["path"].casefold()]
        expected = {f"\\gpu adapter memory({luid}_phys_0)\\{field} usage" for field in ("dedicated", "shared")}
        require(len(matches) == 2 and {c["path"].casefold() for c in matches} == expected and
                all(c["status"] == 0 and type(c["value"]) is int and c["value"] >= 0 for c in matches),
                "missing or ambiguous bound PDH usage")
        require(h_rec["total_age_ms"] <= 1000 and h_rec["host_ms"] <= 1000,
                "GPU host bracket exceeds 1000 ms")

        p_row, p_issued, p_recv = both["pmode"]
        p_norm = validate_pmode(p_row, binding, p_recv, previous=prev_pmode_capture,
                                previous_state_write=prev_pmode_write,
                                previous_captured_at=prev_pmode_captured_at)
        prev_pmode_capture = p_norm["capture"]
        prev_pmode_write = p_norm["state_write_utc"]
        prev_pmode_captured_at = p_norm["captured_at"]
        p_rec = {"issued": p_issued, "received": p_recv, "span_ms": p_norm["end"] - p_norm["capture"],
                 "total_age_ms": p_recv - min(p_issued, p_norm["capture"]), "normalized": p_norm, "frame": p_row}
        pmode_records.append(p_rec)
        require(p_rec["total_age_ms"] <= PMODE_SPAN, "P-MODE total response exceeds 2500 ms")

    closed = wait_both({"gpu-host": (host, "shutdown"), "pmode": (pmode_child, "shutdown")},
                       {"gpu-host": 2000, "pmode": 2000}, allow_exit=True)
    for name in ("gpu-host", "pmode"):
        c_row, _, _ = closed[name]
        audit = c_row.get("shutdown_audit")
        require(c_row.get("kind") == "closed" and type(audit) is dict and
                audit.get("ok") is True and audit.get("matched_startup") is True and
                (audit.get("boot") or {}).get("filetime") == boot_filetime,
                f"{name} shutdown audit failed")
        shutdown_audit[name] = audit
        shutdown_audit_ok[name] = True
except (OSError, ValueError, KeyError, TypeError) as exc:
    error = str(exc)
finally:
    releases = {}
    for name, child in (("gpu-host", host), ("pmode", pmode_child)):
        rel = close_owned(child, 0 if error and "timeout" in error else 1)
        rel["qpc_diagnostics"] = child.diagnostic_summary()
        releases[name] = rel

passed = (not error and len(host_records) == 3 and len(pmode_records) == 3 and
          all(shutdown_audit_ok.values()) and
          all(r["released"] and not r["forced"] and r["exit"] == 0 for r in releases.values()))
print(json.dumps({"pass": passed, "ready": ready, "host_records": host_records, "pmode_records": pmode_records,
                  "shutdown_audit": shutdown_audit, "shutdown_audit_ok": shutdown_audit_ok,
                  "error": error, "release": releases, "supervisor_memory": memory}))
raise SystemExit(0 if passed else 23)
