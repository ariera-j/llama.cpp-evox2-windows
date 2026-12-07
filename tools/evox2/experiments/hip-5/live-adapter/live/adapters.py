"""Convert approved native observations into PP-A0 R1 frames."""
import csv
from pathlib import Path, PureWindowsPath
import re

from supervisor import GAPS, GIB, fresh, require, uint

# Conservative PP-A0 pairing limit. Windows qualification must demonstrate it.
GPU_SPAN = 1000
MAX_BYTES = 256 * GIB
CORE = {"ggml.dll", "ggml-base.dll", "ggml-hip.dll", "amdhip64_7.dll", "hipblas.dll", "rocblas.dll"}
MODULE_FAMILY = re.compile(r"^(?:ggml(?:[-_].*)?|amdhip.*|amd_comgr.*|(?:lib)?hipblas.*|"
                           r"rocblas.*|rocsolver.*|rocm_kpack.*|origami)\.dll$", re.I)


def bracket(record, now, gap):
    start, end = record["capture"], record["end"]
    require(fresh(now, start, gap) and uint(end) and start <= end <= now, "invalid source bracket")
    return start, end


def presence(record, now):
    bracket(record, now, GAPS["ram"])
    require(record["kind"] == "presence" and type(record["competitors"]) is list and
            type(record["named_events"]) is list and len(record["competitors"]) <= 64 and
            len(record["named_events"]) <= 32 and
            all(type(n) is str and n for n in record["named_events"]), "invalid presence frame")
    for row in record["competitors"]:
        require(uint(row["pid"]) and row["pid"] > 0 and
                filetime(row["creation_filetime"]) > 0 and type(row["name"]) is str and row["name"],
                "invalid presence identity")
    return {k: record[k] for k in ("kind", "capture", "competitors", "named_events")}


def filetime(value):
    require(type(value) is str and re.fullmatch(r"[1-9][0-9]{0,19}", value) and uint(int(value)),
            "invalid Creation FILETIME")
    return int(value)


def validate_binding(binding, hardware):
    high, low = hardware["luid"]
    require(type(high) is int and -(2**31) <= high < 2**31 and uint(low) and low < 2**32 and
            binding["adapter"] == f"luid_0x{high & 0xffffffff:08x}_0x{low:08x}" and
            re.fullmatch(r"[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]", hardware["bdf"]) and
            binding["segment"] == "local" and binding["pmode"] == "Performance" and
            filetime(binding["boot"]) > 0, "unqualified boot/adapter binding")


def gpu(probe, host, binding, hardware, now, *, previous=None):
    validate_binding(binding, hardware)
    first, last = bracket(probe, now, GAPS["gpu"])
    host_first, host_last = bracket(host, now, GAPS["gpu"])
    require(host["kind"] == "gpu_host" and
            (previous is None or first > previous[0] and host_first > previous[1]), "GPU source timestamp regression")
    require(max(last, host_last) - min(first, host_first) <= GPU_SPAN, "GPU source skew")
    require(host["boot"] == host["boot_end"] == binding["boot"] and
            host["pmode"] == binding["pmode"], "GPU boot or P-MODE mismatch")
    raw = probe["raw"]
    dxgi, hip = raw["dxgi"], raw["hip"]
    local = dxgi["local_after"]
    require(raw["qualification_ok"] is True and [dxgi["adapter_luid_high"], dxgi["adapter_luid_low"]] ==
            hardware["luid"] and local["hr"] == "0x00000000" and host["segment"] == "local" and
            raw["d3d12"]["node_count"] == 1, "DXGI local adapter mismatch")
    require(hip["rc_mem_info"] == hip["rc_pci_bus_id"] == hip["rc_get_device"] == 0 and
            hip["active_device"] == 0 and hip["device_count"] == 1 and
            hip["gcn_arch_name"].split(":")[0] == "gfx1151" and hip["pci_bus_id_norm"] == hardware["bdf"] and
            PureWindowsPath(hip["dll_path"]) == PureWindowsPath(hardware["probe_hip_path"]),
            "HIP device or module mismatch")
    counters = {}
    for row in host["counters"]:
        path = row["path"].casefold()
        if path.startswith("\\\\"):
            path = path[path.index("\\", 2):]
        for metric in ("dedicated", "shared"):
            if path == f"\\gpu adapter memory({binding['adapter']}_phys_0)\\{metric} usage":
                require(row["status"] == 0 and metric not in counters, "invalid or duplicate WDDM counter")
                value = row["value"]
                require(type(value) in (float, int) and 0 <= value <= MAX_BYTES and int(value) == value,
                        "invalid WDDM value")
                counters[metric] = int(value)
            elif path.startswith(f"\\gpu adapter memory({binding['adapter']}_") and path.endswith(f"\\{metric} usage"):
                raise ValueError("ambiguous WDDM physical instance")
    require(set(counters) == {"dedicated", "shared"}, "missing WDDM counters")
    budget, usage, free, total = local["budget"], local["current_usage"], hip["mem_free"], hip["mem_total"]
    require(all(uint(v) and v <= MAX_BYTES for v in (budget, usage, free, total)) and
            0 <= usage < budget and 0 < free <= total, "invalid or exhausted GPU budget")
    return {"kind": "gpu", "capture": min(first, host_first), **binding,
            "budget": budget, "usage": usage, "hip_free": free, **counters}


def dll_inventory(runtime, inventory):
    with inventory.open(newline="", encoding="ascii") as file:
        names = [row["relative_path"] for row in csv.DictReader(file, delimiter="\t") if row["category"] == "dll"]
    return {name.casefold(): PureWindowsPath(runtime) / name for name in names}


def module_evidence(record, identity, inventory, required, now):
    start, _ = bracket(record, now, GAPS["ram"])
    require(type(required) is set and CORE <= required <= inventory.keys(), "invalid required module closure")
    require(record["kind"] == "modules" and record["pid"] == identity["pid"] and
            filetime(record["filetime"]) == identity["filetime"] and start >= identity["tick"],
            "module PID / Creation FILETIME mismatch")
    paths = record["paths"]
    require(type(paths) is list and 0 < len(paths) <= 512, "invalid module inventory")
    selected = {}
    for value in paths:
        require(type(value) is str and len(value) <= 32768, "invalid module path")
        path = PureWindowsPath(value)
        name = path.name.casefold()
        if name in inventory or MODULE_FAMILY.fullmatch(name):
            require(path.is_absolute() and ".." not in path.parts and name not in selected and
                    name in inventory and path == inventory[name], "effective module path mismatch")
            selected[name] = value
    if not required <= selected.keys():
        return None
    return {"kind": "image_evidence", "pid": identity["pid"], "filetime": str(identity["filetime"]),
            "runtime_modules": sorted(selected.values())}
