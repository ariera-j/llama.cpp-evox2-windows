"""Approval, provenance and raw-evidence contracts shared by the B2 tools."""

import hashlib
import json
import re
from pathlib import Path, PureWindowsPath

MAIN = "0a5fa586d352a690e45edbc9a5f6f5ce4de298a3"
BASE = "ce6ce3646d7da98b028447b8f42697c78f26f897"
PRODUCT = "a650d641ee99198543697e1e3913c593059721f7"
B1 = {
    "audit.py": "869c6ae04fae51a52a87da2d03d5e1ffc393430716ad4f182599446ef7f04734",
    "reference/fast-reference.json": "a53e8ae607958076058aba882917d0d544f97250577a13678bc37329c2e3ec9b",
    "hip-i3b1.patch": "f497c04b3dd85e853eddf40242296bfeca607c2ad5b50629e12ea68d34c826dd",
    "driver/model-load-diag.cpp": "c80373b6777fa9bcc84b1c4199c6f9042bf772b0c70e19ca6cc0c5b51c6f1814",
}
B1_2 = {
    "audit.py": "453cd1f26fabf7619fa667516125c686fd3a44c2b26030ed9ea08ccd5d1e5130",
    "reference/fast-reference.json": "a53e8ae607958076058aba882917d0d544f97250577a13678bc37329c2e3ec9b",
    "hip-i3b1-2.patch": "884d4ae70a6194be0ef2aa0d8e9abe3c6e774b9f566d54fec0573de053d9ffe0",
    "driver/model-load-diag.cpp": "7ce2e502e6e3c506b758a6413f2faa0c6518f88c2e7a6f6b1153e781f7e3da2f",
}
GPU_BINDING_KEYS = {
    "hip_bdf", "adapter_luid_high", "adapter_luid_low", "node_index",
    "node_mask", "vendor_id", "boot_filetime", "binding_sha256",
}
BDF_RE = re.compile(r"[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]\Z")
GIB = 1 << 30
FULL = (1 << 64) - 1
ARENA = 92_951_820_544
MODULES = {"llama.dll", "ggml.dll", "ggml-base.dll", "ggml-cpu.dll", "ggml-hip.dll",
           "amdhip64_7.dll", "rocblas.dll", "hipblas.dll", "libhipblaslt.dll"}
LIMITS = {
    "schema": (1, 2), "expected_effective_mode": None,
    "hip_runtime_version": (1, (1 << 31) - 1),
    "start_ram_bytes": (16 * GIB, FULL), "end_ram_bytes": (16 * GIB, FULL),
    "ram_floor_bytes": (4 * GIB, FULL), "commit_floor_bytes": (4 * GIB, FULL),
    "budget_floor_bytes": (4 * GIB, FULL), "gpu_physical_bound_bytes": (0, FULL),
    "gpu_nonlocal_bound_bytes": (0, FULL), "pinned_nonlocal_bound_bytes": (0, FULL),
    "wall_ms": (1, 900000), "heartbeat_ms": (1, 899999), "max_sample_ms": (1, 899998),
}
DEADLINES = {
    "lease_ms": (100, 30000), "renew_ms": (20, 10000), "heartbeat_interval_ms": (10, 5000),
    "ready_ms": (50, 30000), "grace_ms": (50, 30000), "exit_confirm_ms": (50, 30000),
    "ram_gap_ms": (20, 2000), "monitor_gap_ms": (2000, 10000), "adlx_gap_ms": (2000, 10000),
}
FILENAME = re.compile(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,95}\Z")
HEX = re.compile(r"[0-9a-f]{64}\Z")
RUN = re.compile(r"[0-9a-f]{32}\Z")
PRE_RAW = {"pre-audit.json", "pre-audit.stdout.log", "pre-audit.stderr.log"}
BASE_RAW = {"supervisor.jsonl", "child.stdout.log", "child.stderr.log", "driver.jsonl", "driver-config.json"}
MODEL_RAW = BASE_RAW | {"resources.csv", "ram-detail.csv", "ram-monitor.json", "adlx.csv",
                        "event-system.jsonl", "event-application.jsonl", "pre-audit.json",
                        "post-audit.json", "monitor-evidence.jsonl", "provenance.json"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON key {key}")
        result[key] = value
    return result


def bad_constant(value):
    raise ValueError(f"invalid JSON constant {value}")


def parse(data):
    return json.loads(data.decode("utf-8") if isinstance(data, bytes) else data,
                      object_pairs_hook=unique, parse_constant=bad_constant)


def jsonl(path):
    with path.open("rb") as stream:
        rows = []
        for line in stream:
            require(line.endswith(b"\n") and len(line) <= 1_000_000, f"incomplete or oversized {path.name}")
            row = parse(line)
            require(type(row) is dict, f"invalid JSONL object in {path.name}")
            rows.append(row)
        require(rows, f"empty {path.name}")
        return rows


def sha(path):
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def pinned(path, expected):
    require(type(expected) is str and HEX.fullmatch(expected), f"invalid SHA-256 for {path.name}")
    require(sha(path) == expected, f"SHA-256 mismatch for {path.name}")


def keys(value, expected, label):
    require(type(value) is dict and set(value) == set(expected), f"unexpected keys in {label}")


def integer(value, low, high, label):
    require(type(value) is int and low <= value <= high, f"invalid {label}")
    return value


def identity(pid, creation):
    return [integer(pid, 1, (1 << 32) - 1, "PID"), integer(creation, 1, FULL, "creation FILETIME")]


def windows_path(value):
    require(type(value) is str and re.fullmatch(r"[A-Za-z]:[/\\][A-Za-z0-9_ .:/\\-]+", value)
            and ":" not in value[2:], "invalid Windows path")
    path = PureWindowsPath(value)
    require(path.name and all(part not in (".", "..") and part == part.rstrip(" .")
                              for part in path.parts[1:]), "unsafe Windows path")
    return path


def validate_gpu_binding(gb):
    keys(gb, GPU_BINDING_KEYS, "gpu_binding")
    require(type(gb["hip_bdf"]) is str and BDF_RE.fullmatch(gb["hip_bdf"]), "invalid gpu_binding.hip_bdf")
    high = integer(gb["adapter_luid_high"], -(1 << 31), (1 << 31) - 1, "gpu_binding.adapter_luid_high")
    low = integer(gb["adapter_luid_low"], 0, 0xffffffff, "gpu_binding.adapter_luid_low")
    require(high or low, "gpu_binding LUID must be non-zero")
    node = integer(gb["node_index"], 0, 31, "gpu_binding.node_index")
    mask = integer(gb["node_mask"], 1, (1 << 32) - 1, "gpu_binding.node_mask")
    require(mask == (1 << node), "gpu_binding node_mask mismatch")
    integer(gb["vendor_id"], 0x1002, 0x1002, "gpu_binding.vendor_id")
    integer(gb["boot_filetime"], 1, FULL, "gpu_binding.boot_filetime")
    require(type(gb["binding_sha256"]) is str and HEX.fullmatch(gb["binding_sha256"]),
            "invalid gpu_binding.binding_sha256")
    return gb


LIVE_ADAPTER_LUID_RE = re.compile(r"luid_0x([0-9a-f]{8})_0x([0-9a-f]{8})\Z")
PCI_VEN_RE = re.compile(r"PCI\\VEN_([0-9A-Fa-f]{4})&DEV_([0-9A-Fa-f]{4})&")
LIVE_BINDING_REQUIRED_KEYS = {
    "adapter_luid", "gpu_index", "gpu_name", "method", "boot_filetime",
    "pci_instance", "adlx_sha256", "hip_bdf", "setupapi_bdf", "wddm_bdf",
}


def parse_live_adapter_binding(binding_bytes):
    """Parse raw bytes of real EVO-X2 adapter-binding.json and compute mandatory raw SHA-256."""
    require(isinstance(binding_bytes, (bytes, bytearray)) and len(binding_bytes) > 0,
            "raw adapter-binding.json bytes required")
    raw = bytes(binding_bytes)
    raw_sha = hashlib.sha256(raw).hexdigest()
    obj = parse(raw)
    require(type(obj) is dict and LIVE_BINDING_REQUIRED_KEYS.issubset(obj.keys()),
            "missing required keys in live adapter-binding.json")
    require(type(obj["adapter_luid"]) is str, "invalid adapter_luid type")
    m = LIVE_ADAPTER_LUID_RE.fullmatch(obj["adapter_luid"])
    require(m is not None, "invalid adapter_luid format")
    high_u = int(m.group(1), 16)
    high = high_u - (1 << 32) if high_u >= (1 << 31) else high_u
    low = int(m.group(2), 16)
    require(high or low, "live adapter_luid must be non-zero")
    require(type(obj["pci_instance"]) is str, "invalid pci_instance")
    vm = PCI_VEN_RE.search(obj["pci_instance"])
    require(vm is not None, "cannot extract PCI vendor/device from pci_instance")
    vendor_id = int(vm.group(1), 16)
    device_id = int(vm.group(2), 16)
    for bdf_key in ("hip_bdf", "setupapi_bdf", "wddm_bdf"):
        require(type(obj[bdf_key]) is str and BDF_RE.fullmatch(obj[bdf_key]), f"invalid {bdf_key}")
    require(obj["hip_bdf"] == obj["setupapi_bdf"] == obj["wddm_bdf"],
            "live adapter-binding BDF mismatch across hip/setupapi/wddm")
    boot_ft = integer(obj["boot_filetime"], 1, FULL, "live binding boot_filetime")
    integer(obj["gpu_index"], 0, 31, "live binding gpu_index")
    require(type(obj["adlx_sha256"]) is str and HEX.fullmatch(obj["adlx_sha256"]),
            "invalid adlx_sha256 in live binding")
    return {
        "hip_bdf": obj["hip_bdf"],
        "adapter_luid_high": high,
        "adapter_luid_low": low,
        "vendor_id": vendor_id,
        "device_id": device_id,
        "boot_filetime": boot_ft,
        "binding_sha256": raw_sha,
        "pci_instance": obj["pci_instance"],
        "gpu_index": obj["gpu_index"],
    }


def validate_observed_gpu_binding(approved_gb, binding_bytes, *, observed_boot_start_filetime,
                                  observed_node_count):
    """Independently cross-check approved gpu_binding against raw live adapter-binding.json, boot StartTime, and D3D12 node count."""
    validate_gpu_binding(approved_gb)
    parsed = parse_live_adapter_binding(binding_bytes)
    integer(observed_boot_start_filetime, 1, FULL, "observed Kernel-General/12 StartTime")
    require(approved_gb["boot_filetime"] == observed_boot_start_filetime,
            "approved gpu_binding boot_filetime does not match Kernel-General/12 StartTime")
    require(parsed["boot_filetime"] == observed_boot_start_filetime,
            "live adapter-binding boot_filetime does not match Kernel-General/12 StartTime")
    # Mandatory raw-bytes SHA-256 verification (cannot be bypassed by omission)
    require(parsed["binding_sha256"] == approved_gb["binding_sha256"],
            "raw adapter-binding.json SHA-256 differs from approved gpu_binding.binding_sha256")
    require(parsed["hip_bdf"] == approved_gb["hip_bdf"]
            and parsed["adapter_luid_high"] == approved_gb["adapter_luid_high"]
            and parsed["adapter_luid_low"] == approved_gb["adapter_luid_low"]
            and parsed["vendor_id"] == approved_gb["vendor_id"],
            "observed GPU binding differs from approved gpu_binding")
    require(type(observed_node_count) is int and observed_node_count >= 1
            and approved_gb["node_index"] < observed_node_count,
            "missing or inconsistent independent GPU node count evidence")
    return parsed


def validate_limits(limits):
    require(type(limits) is dict and "schema" in limits, "invalid limits")
    schema = integer(limits["schema"], 1, 2, "limits.schema")
    expected_keys = set(LIMITS) | ({"gpu_binding"} if schema == 2 else set())
    keys(limits, expected_keys, "limits")
    for key, bounds in LIMITS.items():
        if bounds:
            integer(limits[key], *bounds, key)
    if schema == 2:
        validate_gpu_binding(limits["gpu_binding"])
    require(limits["expected_effective_mode"] in ("none", "mmap"), "invalid effective mode")
    require(limits["max_sample_ms"] < limits["heartbeat_ms"] < limits["wall_ms"], "invalid B1 deadline order")
    require(min(limits["start_ram_bytes"], limits["end_ram_bytes"]) >= limits["ram_floor_bytes"],
            "RAM floors inconsistent")


def validate_approval(record, scope, run_id):
    common = {"schema", "scope", "run_id", "runs", "expires_utc", "pins"}
    extra = {"deadlines", "limits"} if scope in ("non-model", "model", "offline-mock") else set()
    if scope == "model":
        extra |= {"model", "load_mode", "source", "bound_evidence", "expected_pmode"}
    require(scope in ("pre-audit", "non-model", "model", "offline-mock"), "invalid scope")
    keys(record, common | extra, "approval")
    integer(record["schema"], 1, 1, "approval schema")
    integer(record["runs"], 1, 1, "run count")
    integer(record["expires_utc"], 1, FULL, "approval expiry")
    require(record["scope"] == scope and type(run_id) is str and RUN.fullmatch(run_id)
            and record["run_id"] == run_id, "scope or run ID mismatch")
    require(type(record["pins"]) is dict, "invalid artifact inventory")
    for path, digest in record["pins"].items():
        require(type(digest) is str and HEX.fullmatch(digest), "invalid artifact digest")
        if scope != "offline-mock":
            windows_path(path)
    if extra:
        limits, d = record["limits"], record["deadlines"]
        validate_limits(limits)
        keys(d, DEADLINES, "supervisor deadlines")
        for key, bounds in DEADLINES.items():
            integer(d[key], *bounds, key)
        require(d["renew_ms"] * 2 < d["lease_ms"] and d["ready_ms"] < limits["heartbeat_ms"]
                and d["heartbeat_interval_ms"] * 2 < limits["heartbeat_ms"]
                and max(d["ram_gap_ms"], d["monitor_gap_ms"], d["adlx_gap_ms"]) < limits["wall_ms"],
                "invalid supervisor deadline order")
    if scope == "model":
        model = record["model"]
        keys(model, {"path", "size", "mtime_filetime_100ns", "change_control"}, "model identity")
        windows_path(model["path"])
        integer(model["size"], 93_484_237_760, 93_484_237_760, "FAST model size")
        integer(model["mtime_filetime_100ns"], 1, FULL, "model last-write FILETIME")
        require(type(model["change_control"]) is str and model["change_control"].strip(), "missing model change control")
        require(record["load_mode"] == limits["expected_effective_mode"] == "none", "initial mode must be none")
        require(record["expected_pmode"] == "Performance", "unexpected P-MODE")
        source = record["source"]
        keys(source, {"main", "base", "product", "build", "sdk", "arch", "device", "patch", "driver",
                      "reference", "audit"}, "source")
        if limits["schema"] == 2:
            expected = {"main": MAIN, "base": BASE, "product": PRODUCT, "sdk": "10.0.0",
                        "arch": "gfx1151", "device": "ROCm0", "patch": B1_2["hip-i3b1-2.patch"],
                        "driver": B1_2["driver/model-load-diag.cpp"], "reference": B1_2["reference/fast-reference.json"],
                        "audit": B1_2["audit.py"]}
        else:
            expected = {"main": MAIN, "base": BASE, "product": PRODUCT, "sdk": "10.0.0",
                        "arch": "gfx1151", "device": "ROCm0", "patch": B1["hip-i3b1.patch"],
                        "driver": B1["driver/model-load-diag.cpp"], "reference": B1["reference/fast-reference.json"],
                        "audit": B1["audit.py"]}
        require(all(source[k] == v for k, v in expected.items()) and type(source["build"]) is str
                and re.fullmatch(r"[a-f0-9]{40}", source["build"]), "source or SDK identity mismatch")
        evidence = record["bound_evidence"]
        bounds = {"gpu_physical_bound_bytes", "gpu_nonlocal_bound_bytes", "pinned_nonlocal_bound_bytes",
                  "stop_latency"}
        keys(evidence, bounds, "bound evidence")
        for key, digest in evidence.items():
            require((key == "gpu_physical_bound_bytes" and digest is None and limits[key] == FULL)
                    or (type(digest) is str and HEX.fullmatch(digest)), f"unsubstantiated {key}")
        paths = [windows_path(p) for p in record["pins"]]
        require(len(set(paths)) == len(paths) and
                all(sum(p.name.lower() == name for p in paths) == 1 for name in
                    MODULES | {"evox2-model-load-diag.exe", "evox2-build.json", "fast-reference.json",
                               "monitor-llamaprocess.ps1", "monitor-evox2ramdetail.ps1",
                               "evox2-adlx-gpu-monitor.exe", "evox2.memory.psm1"}),
                "missing or ambiguous model runtime/monitor artifact")
        reference = next(p for p in record["pins"] if windows_path(p).name.lower() == "fast-reference.json")
        require(record["pins"][reference] == B1["reference/fast-reference.json"], "reference artifact pin mismatch")
    return record


def capacity(limits, available, commit_slack):
    """Conservative physical pre-gate only. B1 checks the child-local HIP/DXGI budgets."""
    charge = min(ARENA, limits["gpu_physical_bound_bytes"])
    return (available >= max(limits["start_ram_bytes"], charge + limits["ram_floor_bytes"])
            and commit_slack >= limits["commit_floor_bytes"])


def raw_manifest(directory, required):
    result = {}
    for name in sorted(required):
        path = directory / name
        require(path.is_file() and not path.is_symlink(), f"missing raw artifact {name}")
        result[name] = {"bytes": path.stat().st_size, "sha256": sha(path)}
    return result


def verify_raw(directory, received, required):
    require(type(received) is dict and required <= set(received) and len(received) <= 80,
            "incomplete remote manifest")
    for name, entry in received.items():
        require(FILENAME.fullmatch(name) and name in PRE_RAW | MODEL_RAW, "invalid raw artifact name")
        keys(entry, {"bytes", "sha256"}, name)
        integer(entry["bytes"], 0, FULL, "raw byte count")
        require(type(entry["sha256"]) is str and HEX.fullmatch(entry["sha256"]), "invalid raw hash")
    if directory is not None:
        require({file.name for file in directory.iterdir()} <= set(received), "unexpected recovered raw artifact")
        require(raw_manifest(directory, set(received)) == received, "raw-byte count or SHA-256 mismatch")


def write_json(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        stream.write("\n")
