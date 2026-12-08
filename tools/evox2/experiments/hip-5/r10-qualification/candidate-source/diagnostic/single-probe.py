"""One pinned read-only B3 probe with R1 observation and owned-handle cleanup."""
from dataclasses import asdict
import json
from pathlib import Path
import queue
import sys
import threading
import time

stage = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(stage / "live"), str(stage / "r1")]

import adapters
from run_limits import MemoryLimit, windows_process_metrics
from run_pp import ram_monitor, pin_check
from supervisor import GAPS, GIB, fresh
from transport import Child, close_owned, require, tick

luid = "luid_0x00000000_0x0000d836"
boot = "134411983495000000"
bdf = "0000:c5:00.0"
binding = {"adapter": luid, "boot": boot, "pmode": "Performance", "segment": "local"}
source = json.loads(Path(__file__).with_name("b3-pins.json").read_text(encoding="utf-8"))
probe_pins = [r["stage"] for r in source["phase1"]]
for pin in probe_pins + source["wddm"]:
    pin_check(Path(pin["path"]), pin["size"], pin["sha256"])
exe, hip = [r["path"] for r in probe_pins[:2]]
hardware = {"luid": [0, 0xd836], "bdf": bdf, "probe_hip_path": hip}
mode = sys.argv[1:]
require(mode in (["--binding-only"], ["--launch"], ["--repeat"]), "unsupported diagnostic mode")
repeat = mode == ["--repeat"]
count = 3 if repeat else 1
log = stage / {"--launch": "single-probe", "--repeat": "repeat-probe", "--binding-only": "binding-read"}[mode[0]]
log.mkdir()
state = {"gpu_launches": 0, "recovery": []}
power = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
args = [power, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
        "-File", str(stage / "live" / "Read-PpGpuHost.ps1"), "-Standard", str(stage / "standard"),
        "-PdhSource", str(stage / "live" / "PpGpuPdh.cs"), "-PModeTaskLimit", str(count + 4)]
guard = MemoryLimit(windows_process_metrics(-1), "single-probe supervisor")
ram_frames = queue.Queue(maxsize=16)
ram_end = threading.Event()
ram_thread = threading.Thread(target=ram_monitor, args=(ram_frames, ram_end), daemon=True)
ram_thread.start()
ram = None
presence = None
presence_started = False
presence_last = None
presence_due = 0
presence_points = []

def check(floor):
    global ram, presence_last, presence_due
    guard.sample(tick)
    while not ram_frames.empty():
        _, ram = ram_frames.get_nowait()
        require(ram["kind"] == "ram", "RAM monitor reported failure")
    require(ram and fresh(tick(), ram["capture"], GAPS["ram"]) and
            min(ram["available"], ram["limit"] - ram["commit"]) >= floor,
            "fresh RAM/commit safety floor failed")
    if presence_started:
        now = tick()
        frame = presence.response(now, 900)
        if frame:
            packet, received = frame
            record = adapters.presence(packet, received)
            require(not record["competitors"] and not record["named_events"], "unexpected competing process or event")
            require(presence_last is None or record["capture"] > presence_last, "presence time regressed")
            presence_last = record["capture"]
            presence_points.append({"capture": presence_last, "received": received})
        if presence_last is not None:
            require(fresh(tick(), presence_last, GAPS["ram"]), "presence stale")
        if presence.pending is None and now >= presence_due:
            presence.request("sample")
            presence_due = now + 250

def wait_for(child, deadline, *, other=None, floor=4 * GIB, allow_exit=False):
    while True:
        now = tick()
        check(floor)
        if other:
            other.healthy()
        response = child.response(now, deadline, allow_exit=allow_exit)
        if response:
            return response
        time.sleep(0.01)

def owned_read(argv, role):
    child = Child(argv, log, role, oneshot=True, owned=True)
    try:
        result, _ = wait_for(child, 3000, floor=16 * GIB)
    finally:
        released = close_owned(child, 0)
        state[role + "_release"] = released
    require(released["released"] and not released["forced"] and released["exit"] == 0,
            f"{role} did not release cleanly")
    return result

def validate_host(frame, received):
    a, b = adapters.bracket(frame, received, 1000)
    require(frame["kind"] == "gpu_host" and frame["boot"] == frame["boot_end"] == boot and
            frame["boot_record"] == frame["boot_end_record"] == 72414 and
            frame["pmode"] == "Performance", "fresh host boot or P-MODE mismatch")
    counters = {}
    for row in frame["counters"]:
        path = row["path"].casefold()
        if "(" + luid + "_" not in path:
            continue
        for field in ("dedicated", "shared"):
            if path == f"\\gpu adapter memory({luid}_phys_0)\\{field} usage":
                require(row["status"] == 0 and adapters.uint(row["value"]) and
                        row["value"] <= adapters.MAX_BYTES and field not in counters, "invalid WDDM counter")
                counters[field] = row["value"]
                break
        else:
            raise ValueError("ambiguous WDDM phys index")
    require(set(counters) == {"dedicated", "shared"} and b - a <= 1000, "incomplete host counters")
    return counters

host = probe = None
try:
    startup_deadline = tick() + 500
    while ram_frames.empty() and tick() < startup_deadline:
        time.sleep(0.01)
    check(16 * GIB)
    for name, p in zip(("wddm_address", "wddm_physical"), source["wddm"], strict=True):
        state[name] = owned_read([p["path"], luid], name)
    address, physical = state["wddm_address"], state["wddm_physical"]
    require(address["luid"].casefold() == physical["luid"].casefold() == luid and
            (address["bus"], address["device"], address["function"]) == (197, 0, 0) and
            physical["physical_adapter_count"] == 1 and
            physical["open_status"] == physical["query_status"] == physical["close_status"] == 0,
            "WDDM adapter binding differs from SetupAPI")
    if repeat:
        presence_args = [power, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
                         "-File", str(stage / "live" / "Observe-PpPresence.ps1")]
        presence = Child(presence_args, log, "presence", owned=True)
        presence.request("configure", events=["Local\\PP52B6-qualification", "Local\\PP53BR1-qualification",
                                               "Local\\PP53BR2-qualification", "Local\\PP53BR5-qualification"])
        ready, _ = wait_for(presence, 2000, floor=16 * GIB)
        require(ready["kind"] == "ready", "presence configuration rejected")
        presence_started = True
    if mode != ["--binding-only"]:
        host = Child(args, log, "gpu-host", owned=True)
        host.request("ready")
        ready, _ = wait_for(host, 5000, floor=16 * GIB)
        require(ready["kind"] == "ready", "wrong GPU host response")
        startup_audit = ready.get("startup_audit")
        require(type(startup_audit) is dict and startup_audit.get("ok") is True and
                (startup_audit.get("boot") or {}).get("filetime") == boot and
                (startup_audit.get("direct_probe_check") or {}).get("checked") is True and
                (startup_audit.get("direct_probe_check") or {}).get("probe_succeeded") is False and
                (startup_audit.get("direct_probe_check") or {}).get("open_result") == 5,
                "GPU host startup audit failed or mismatched")
        state["host_startup_audit"] = startup_audit
        host.request("sample")
        baseline, received = wait_for(host, 1000, floor=16 * GIB)
        base = validate_host(baseline, received)
        state["host_baseline"] = baseline
        deadline = received + 1100
        while tick() < deadline:
            check(16 * GIB)
            host.healthy()
            time.sleep(0.02)
        require(fresh(tick(), baseline["capture"], GAPS["gpu"]), "host baseline stale before GPU")
        check(16 * GIB)
        state["iterations"] = []
        first_start = tick()
        for index in range(count):
            due = first_start + index * 1400
            require(tick() <= due + 20, "prior probe did not close before the next slot")
            while tick() < due:
                check(16 * GIB)
                host.healthy()
                time.sleep(0.005)
            require(tick() - first_start < 10000 and (not repeat or presence_last is not None),
                    "repetition deadline or presence not ready")
            start = tick()
            probe = Child([exe, "0", str(0xd836), bdf], log, f"probe-{index+1}", oneshot=True, owned=True)
            state["gpu_launches"] += 1
            host.request("sample")
            raw, probe_receive = wait_for(probe, 3000, other=host)
            identity = probe.owner.identity
            require(raw["pid"] == identity.pid and type(raw["creation_filetime"]) in (int, str) and
                    int(raw["creation_filetime"]) == identity.filetime, "probe self identity mismatch")
            state["probe_identity"] = asdict(identity)
            state["probe_release"] = close_owned(probe, 0)
            probe = None
            require(state["probe_release"]["released"] and not state["probe_release"]["forced"] and
                    state["probe_release"]["exit"] == 0 and not state["probe_release"]["output_error"],
                    "probe exit confirmation failed")
            released_at = tick()
            state["raw"] = raw
            frame, host_receive = wait_for(host, 1000)
            now = tick()
            state["probe_host"] = frame
            state["span_ms"] = max(probe_receive, frame["end"]) - min(start, frame["capture"])
            state["age_ms"] = now - min(start, frame["capture"])
            validate_host(frame, host_receive)
            state["gpu"] = adapters.gpu({"capture": start, "end": probe_receive, "raw": raw},
                                        frame, binding, hardware, now)
            gpu = state["gpu"]
            require(raw["set_default_dll_dirs_ok"] and raw["dxgi"]["vendor_id"] == 4098 and
                    raw["dxgi"]["device_id"] == 5510 and raw["dxgi"]["flags"] == 0 and
                    raw["hip"]["runtime_version"] == 71526333 and raw["hip"]["integrated"] == 1 and
                    gpu["budget"] - gpu["usage"] >= 504684960 and gpu["hip_free"] >= 504684960,
                    "GPU probe identity or available plan budget failed")
            for key in ("host_memory_before", "host_memory_after_d3d12", "host_memory_after"):
                row = raw[key]
                require(row["ok"] is True and min(row["avail_phys"], row["avail_commit"]) >= 4 * GIB,
                        "internal probe RAM/commit floor failed")
            modules = {Path(row) for row in raw["loaded_modules"]}
            expected = {Path(pin["path"]) for pin in probe_pins} | {
                Path(r"C:\Windows\System32") / name for name in ("dxgi.dll", "d3d12.dll", "D3D12Core.dll")}
            require(modules == expected and len(raw["loaded_modules"]) == len(expected), "probe DLL closure mismatch")
            state["iterations"].append({"start": start, "probe_received": probe_receive, "span": state["span_ms"],
                                        "age": state["age_ms"], "gpu": gpu, "host": frame, "raw": raw,
                                        "release": state["probe_release"], "ram": dict(ram)})
        due = released_at + 2500
        for _ in range(3):
            while tick() < due:
                check(16 * GIB)
                host.healthy()
                time.sleep(0.02)
            host.request("sample")
            recovered, received = wait_for(host, 1000, floor=16 * GIB)
            used = validate_host(recovered, received)
            check(16 * GIB)
            require(received - released_at < 30000 and
                    all(used[key] <= base[key] + 128 * 1024**2 for key in base), "GPU recovery outside bounds")
            state["recovery"].append({"ms_from_release": received - released_at, "gpu_usage": used,
                                      "ram": dict(ram), "host": recovered})
            due = received + 2500
        if repeat:
            tail_after = max(recovered["end"], ram["capture"])
            until = tick() + 1000
            while (presence_last is None or presence_last <= tail_after) and tick() < until:
                check(16 * GIB)
                host.healthy()
                time.sleep(0.01)
            require(presence_last is not None and presence_last > tail_after, "final presence sample missing")
    state["state"] = "pass"
except (OSError, KeyError, ValueError, RuntimeError) as exc:
    state.update(state="hold", error=str(exc))
finally:
    state["presence"] = presence_points
    for name, child in (("probe", probe), ("host", host), ("presence", presence)):
        if child:
            try:
                if name == "host":
                    shutdown_ok = False
                    if (child.process.poll() is None and not child.failed.is_set() and
                            child.pending is None and child.received.empty()):
                        try:
                            child.request("shutdown")
                            closed, _ = wait_for(child, 2000, floor=4 * GIB, allow_exit=True)
                            audit = closed.get("shutdown_audit")
                            require(closed.get("kind") == "closed" and type(audit) is dict and
                                    audit.get("ok") is True and audit.get("matched_startup") is True and
                                    (audit.get("boot") or {}).get("filetime") == boot,
                                    "GPU host shutdown audit failed or mismatched")
                            state["host_shutdown_audit"] = audit
                            shutdown_ok = True
                        except (OSError, KeyError, ValueError, RuntimeError) as exc:
                            state["host_shutdown_audit_error"] = str(exc)
                    else:
                        state["host_shutdown_audit_error"] = "gpu-host unavailable for shutdown audit"
                    state["host_shutdown_audit_ok"] = shutdown_ok
                    if not shutdown_ok:
                        state.update(state="hold")
                release = close_owned(child, 0 if name == "probe" else 1)
                release["qpc_diagnostics"] = child.diagnostic_summary()
                state[name + "_cleanup"] = release
                if (not release["released"] or release["forced"] or release["exit"] != 0 or
                        release["output_error"]):
                    state.update(state="hold")
            except (OSError, ValueError, RuntimeError) as exc:
                state.update(state="hold")
                state[name + "_cleanup_error"] = str(exc)
    ram_end.set()
    ram_thread.join(1)
    if ram_thread.is_alive():
        state.update(state="hold", ram_cleanup="unconfirmed")
print(json.dumps(state))
raise SystemExit(0 if state["state"] == "pass" else 23)
