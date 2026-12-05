"""Replay driver records and adjudicate model placement without reading a model."""

import argparse
import hashlib
import json
import math
import re
import struct
from collections import Counter, defaultdict
from pathlib import Path, PureWindowsPath


MAX_U64 = (1 << 64) - 1
HOST = "token_embd.weight"
TARGETS = {"q4_0_rocmfp4_fast": 50, "q3_0_rocmfpx": 16}


def unsigned(value):
    return type(value) is int and 0 <= value <= MAX_U64


def remaining(capacity, used, request, floor, *, strict=False):
    if not all(map(unsigned, (capacity, used, request, floor))):
        return False
    if used > capacity or request > capacity - used:
        return False
    headroom = capacity - used - request
    return headroom > floor if strict else headroom >= floor


def budget_checks(row, limits):
    phase = row["phase"]
    label = row["label"]
    size = row["request_bytes"]
    arena = phase == "pre_arena"
    staging = phase == "pre_staging"
    mapping = phase == "pre_mmap"
    transfer = phase == "pre_tensor_io"
    start = phase == "before_load"
    end = phase == "after_backend_free"
    gpu = (arena and label == "ROCm0") or start
    pinned = staging and label == "ROCm_Host"
    experimental = limits.get("memory_contract") == EXPERIMENT
    observe_physical = experimental and gpu
    uma_nonlocal = experimental and (gpu or pinned)
    asks_bytes = arena or staging or mapping or transfer or start
    two_host_spans = transfer and label in {"sync", "host_read"}
    charge_fits = not two_host_spans or unsigned(size) and size <= MAX_U64 // 2
    valid = (
        unsigned(size)
        and (not asks_bytes or size > 0)
        and (not arena or label in {"CPU", "ROCm0"})
        and (not staging or label in {"CPU", "ROCm_Host"})
        and (phase != "pre_mapping_buffer" or label == "CPU")
        and (not transfer or label in {"sync", "async", "host_read", "mapped"})
        and charge_fits
        and (not experimental or (not mapping and phase != "pre_mapping_buffer" and label != "mapped"
             and (not gpu or size == EXPERIMENT_ARENA)
             and (not pinned or size == PINNED_BYTES)))
    )
    if not unsigned(size):
        size = 0
    phys = (
        min(size, limits["gpu_physical_bound_bytes"]) if arena and gpu
        else min(size * 2, MAX_U64) if two_host_spans
        else size if arena or staging or mapping or transfer else 0
    )
    local = size if gpu else 0
    nonlocal_bytes = (
        min(size, limits["gpu_nonlocal_bound_bytes"]) if gpu
        else min(size, limits["pinned_nonlocal_bound_bytes"]) if pinned else 0
    )
    charge_commit = size if arena or staging or transfer or start else 0
    ram_floor = limits["start_ram_bytes" if start else "end_ram_bytes" if end else "ram_floor_bytes"]
    budget_floor = limits["budget_floor_bytes"]
    hip_free, hip_total = row["hip_free"], row["hip_total"]
    checks = {
        "lease": row["checks"]["lease"] is True,
        "timely": unsigned(row["sample_elapsed_ms"]) and row["sample_elapsed_ms"] <= limits["max_sample_ms"],
        "request": valid,
        "physical": row["physical_ok"] is True
        and (remaining(row["physical_free"], 0, 0, limits["start_ram_bytes"]) if observe_physical
             else remaining(row["physical_free"], 0, phys, ram_floor, strict=not (start or end))),
        "commit": row["commit_ok"] is True
        and remaining(row["commit_limit"], row["commit"], charge_commit, limits["commit_floor_bytes"], strict=True),
        "hip": all(integer_zero(row[key]) for key in ("hip_status", "hip_device_status", "hip_device")) and unsigned(hip_total) and hip_total > 0
        and unsigned(hip_free) and hip_free <= hip_total and remaining(hip_free, 0, local, budget_floor),
        "local": hresult_success(row["local_hresult"])
        and remaining(row["local_budget"], row["local_usage"], local, budget_floor),
        "nonlocal": hresult_success(row["nonlocal_hresult"])
        and ((integer_zero(row["nonlocal_budget"]) and integer_zero(row["nonlocal_usage"]))
             if experimental else
             ((integer_zero(row["nonlocal_budget"]) and integer_zero(row["nonlocal_usage"]) and nonlocal_bytes == 0)
              or remaining(row["nonlocal_budget"], row["nonlocal_usage"], nonlocal_bytes, budget_floor))),
    }
    charges = {"charge_phys": phys, "charge_commit": charge_commit, "charge_local": local, "charge_nonlocal": nonlocal_bytes}
    if observe_physical:
        charges["charge_phys"] = None
    if uma_nonlocal:
        charges["charge_nonlocal"] = None
    return checks, charges


def integer_zero(value):
    return type(value) is int and value == 0


def hresult_success(status):
    return type(status) is int and status == 0


def index_rows(rows, label, errors):
    result = {}
    for row in rows:
        name = row.get("name")
        if not isinstance(name, str) or not name:
            errors.append(f"{label}: bad name")
        elif name in result:
            errors.append(f"{label}: duplicate {name}")
        else:
            result[name] = row
    return result


def within(container, offset, length):
    return all(map(unsigned, (container, offset, length))) and offset <= container and length <= container - offset


def check_tensor(row, entry, mode):
    errors = []
    size_fields = (
        "span", "root_span", "root_offset", "view_offset", "allocation", "alignment", "buffer_id", "buffer_size",
    )
    if not all(unsigned(row.get(field)) for field in size_fields):
        return ["missing or invalid unsigned value"]
    if not all(
        isinstance(row.get(vec), list) and len(row[vec]) == 4
        and all(unsigned(x) and x > 0 for x in row[vec]) for vec in ("ne", "nb")
    ):
        return ["invalid shape or stride"]
    if (any(row.get(key) is not True for key in ("range_ok", "data_present", "root_data_present", "base_present"))
            or not row["buffer_id"] or not row["alignment"] or not row["span"]):
        errors.append("null data or invalid range")
    if (not within(row["root_span"], row["view_offset"], row["span"])
            or not within(row["buffer_size"], row["root_offset"], row["root_span"])
            or not within(row["buffer_size"], row["root_offset"], row["allocation"])
            or row["allocation"] < row["root_span"]):
        errors.append("root/view outside backing buffer")
    if row.get("is_view") is not False or row.get("root") != row["name"] or row["view_offset"]:
        errors.append("unexplained alias")
    if row["root_span"] != row["span"]:
        errors.append("root payload differs")
    if (row.get("usage_weights") is not True or not positive(row.get("usage_id")) or row["usage_id"] != 1
            or not row.get("buffer_name") or row["buffer_name"] != row.get("buft")):
        errors.append("buffer usage or actual buffer type")
    if (
        not unsigned(row.get("type_id")) or row["type_id"] != entry["type_id"] or str(row.get("type", "")).lower() != entry["type"]
        or row["ne"] != entry["ne"] or row["span"] != entry["bytes"]
    ):
        errors.append("type/shape/payload mismatch")
    if "nb" in entry and (
        row["nb"] != entry["nb"] or row["allocation"] != entry["allocation"] or row["alignment"] != 128
        or row["root_offset"] % 128
    ):
        errors.append("target stride/aligned allocation mismatch")

    if row["name"] == HOST:
        if not (
            row.get("host") is True and row.get("device") == row.get("registry") == "CPU"
            and row.get("roc_default") is False and row.get("hip") is None
            and (
                mode == "none" and row.get("cpu_default") is True and row.get("buft") == "CPU"
                or mode == "mmap" and row.get("cpu_mapped") is True and row.get("buft") == "CPU_Mapped"
            )
        ):
            errors.append("unexpected host embedding placement")
    else:
        hip = row.get("hip")
        if not (
            row.get("host") is False and row.get("roc_default") is True and row.get("device") == row.get("buft") == "ROCm0"
            and row.get("registry") == "ROCm" and isinstance(hip, dict) and integer_zero(hip.get("status"))
            and hip.get("device_memory") is True and hip.get("managed") is False
            and integer_zero(hip.get("physical_device"))
        ):
            errors.append("root is not ordinary unmanaged physical ROCm0 memory")
    return errors


def placement(rows, expected, mode):
    errors = []
    inventory = index_rows(rows, "model map", errors)
    for name in sorted(inventory.keys() - expected.keys()):
        errors.append(f"{name}: unregistered model tensor")
    for name in sorted(expected.keys() - inventory.keys()):
        errors.append(f"{name}: registered GGUF tensor missing from model")
    by_buft = defaultdict(lambda: {"tensor_count": 0, "payload_bytes": 0, "unique_buffer_bytes": 0})
    buffers = {}
    accepted_targets = dict.fromkeys(TARGETS, 0)
    correspondence = []
    for name, entry in sorted(expected.items()):
        if name not in inventory:
            correspondence.append({"name": name, "result": "missing", "reason": "no runtime counterpart"})
            continue
        row = inventory[name]
        failures = check_tensor(row, entry, mode)
        errors.extend(f"{name}: {reason}" for reason in failures)
        correspondence.append({
            "name": name, "result": "reject" if failures else "match",
            "reason": failures or [entry["correspondence"]],
            "device": row.get("device"), "buft": row.get("buft"), "payload_bytes": row.get("span"),
        })
        if failures:
            continue
        if "nb" in entry:
            accepted_targets[entry["type"]] += 1
        buft = row["buft"]
        group = by_buft[buft]
        group["tensor_count"] += 1
        group["payload_bytes"] += row["span"]
        description = (buft, row["buffer_size"], row["device"], row["registry"], row["alignment"], row["hip"])
        buffer = buffers.get(row["buffer_id"])
        if buffer is None:
            buffer = description, []
            buffers[row["buffer_id"]] = buffer
            group["unique_buffer_bytes"] += row["buffer_size"]
        if buffer[0] != description:
            errors.append(f"{name}: inconsistent metadata for shared buffer {row['buffer_id']}")
        buffer[1].append((row["root_offset"], row["root_offset"] + row["allocation"], name))
    for buffer_id, (_, spans) in buffers.items():
        end = 0
        for start, next_end, name in sorted(spans):
            if start < end:
                errors.append(f"{name}: overlaps another root in buffer {buffer_id}")
            end = max(end, next_end)
    if any(not unsigned(group["unique_buffer_bytes"]) or not unsigned(group["payload_bytes"]) for group in by_buft.values()):
        errors.append("totals overflow uint64")
    return {
        "errors": errors, "target_matches": accepted_targets, "by_buft": dict(by_buft),
        "model_tensor_count": len(rows), "unique_buffers": len(buffers), "correspondence": correspondence,
    }


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError(f"invalid JSON constant: {value}")


def load_json(line):
    return json.loads(line, object_pairs_hook=unique_object, parse_constant=reject_constant)


MODULES = (
    "llama.dll", "ggml.dll", "ggml-base.dll", "ggml-cpu.dll", "ggml-hip.dll",
    "amdhip64_7.dll", "rocblas.dll", "hipblas.dll",
)
REFERENCE_SHA256 = "a53e8ae607958076058aba882917d0d544f97250577a13678bc37329c2e3ec9b"
FILE_BYTES = 93484237760
PINNED_BYTES = 1048576
EXPERIMENT = "evox2-uma96-load-only-v1"
EXPERIMENT_ARENA = 92951820544
MODEL_PARAMS = {
    "devices": ["ROCm0"], "n_gpu_layers": 999, "main_gpu": 0, "split_mode": "none",
    "tensor_split": None, "tensor_buft_overrides": None, "kv_overrides": None,
    "fit": False, "lazy_mode": "off", "load_mtp": False, "vocab_only": False,
    "check_tensors": False, "use_extra_bufts": True, "no_host": True, "no_alloc": False,
    "progress_callback": True,
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def equal_json(left, right):
    # JSON equality distinguishes bool and integer values.
    return json.dumps(left, sort_keys=True, allow_nan=False) == json.dumps(right, sort_keys=True, allow_nan=False)


def positive(value, limit=MAX_U64):
    return unsigned(value) and 0 < value <= limit


class DriverLog:
    def __init__(self, events, config):
        self.events = iter(events)
        self.current = next(self.events, None)
        self.config = config

    def take(self, kind):
        row = self.current
        require(row is not None and row["kind"] == kind, f"expected {kind}, received {row and row['kind']}")
        self.current = next(self.events, None)
        return row

    def at(self, phase):
        return self.current is not None and self.current["kind"] == "sample" and self.current["phase"] == phase

    def sample(self, phase, size=0, label="", detail=None):
        row = self.take("sample")
        if (row["phase"], row["request_bytes"], row["label"], row["detail"]) != (phase, size, label, detail):
            raise ValueError(f"expected {phase} request {label} {size}, received {row['phase']} at sequence {row['seq']}")
        require(unsigned(row["request_bytes"]) and row["scope"] == "driver_process", f"invalid sample at {row['seq']}")
        checks, charges = budget_checks(row, self.config)
        require(all(checks.values()) and equal_json(checks, row["checks"]) and row["allow"] is True,
                f"gate rejected or replay disagreed at sequence {row['seq']}")
        require(all(type(row[key]) is type(value) and row[key] == value for key, value in charges.items()),
                f"invalid request charges at {row['seq']}")
        return row

    def pair(self, phase, size, label="", pre_detail=None):
        pre = self.sample("pre_" + phase, size, label, pre_detail)
        post = self.sample("post_" + phase, size, label)
        return {"bytes": size, "pre_seq": pre["seq"], "post_seq": post["seq"]}


def validate_clock(events, max_sample_ms):
    last_tick = last_utc = 0
    for seq, row in enumerate(events, 1):
        tick, utc = row["ticks_ms"], row["utc_filetime_100ns"]
        require(positive(row["schema"]) and row["schema"] == 1 and positive(row["seq"]) and row["seq"] == seq
                and unsigned(tick) and tick >= last_tick and positive(utc) and utc >= last_utc,
                f"invalid sequence or timestamp at {seq}")
        if row["kind"] == "sample":
            start_tick, start_utc, elapsed = (row[k] for k in
                ("sample_start_ticks_ms", "sample_start_utc_100ns", "sample_elapsed_ms"))
            require(unsigned(start_tick) and last_tick <= start_tick <= tick
                    and positive(start_utc) and last_utc <= start_utc <= utc
                    and unsigned(elapsed) and elapsed <= tick - start_tick <= max_sample_ms,
                    f"inconsistent sample timestamps at {seq}")
        last_tick, last_utc = tick, utc


GPU_BINDING_KEYS = {
    "hip_bdf", "adapter_luid_high", "adapter_luid_low", "node_index",
    "node_mask", "vendor_id", "boot_filetime", "binding_sha256",
}


def is_bdf(value):
    if not isinstance(value, str) or len(value) != 12:
        return False
    hex_chars = "0123456789abcdef"
    return (all(value[i] in hex_chars for i in (0, 1, 2, 3, 5, 6, 8, 9))
            and value[4] == ":" and value[7] == ":" and value[10] == "." and value[11] in "01234567")


def is_sha256(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def validate_config(config):
    require(positive(config["schema"]) and config["schema"] in (1, 2)
            and config["expected_effective_mode"] in ("none", "mmap"), "invalid approved config")
    for key in ("start_ram_bytes", "end_ram_bytes", "ram_floor_bytes", "commit_floor_bytes",
                "budget_floor_bytes", "wall_ms", "heartbeat_ms", "max_sample_ms", "supervisor_start_100ns"):
        require(positive(config[key]), f"invalid approved config: {key}")
    for key in ("gpu_physical_bound_bytes", "gpu_nonlocal_bound_bytes", "pinned_nonlocal_bound_bytes"):
        require(unsigned(config[key]), f"invalid approved config: {key}")
    require(positive(config["supervisor_pid"], 0xffffffff) and positive(config["hip_runtime_version"], 0x7fffffff)
            and config["max_sample_ms"] < config["heartbeat_ms"] < config["wall_ms"]
            and min(config["start_ram_bytes"], config["end_ram_bytes"]) >= config["ram_floor_bytes"],
            "inconsistent approved limits")
    if "memory_contract" in config:
        gib = 1 << 30
        require(config["memory_contract"] == EXPERIMENT and config["schema"] == 2
                and config["expected_effective_mode"] == "none"
                and all(config[k] == MAX_U64 for k in ("gpu_physical_bound_bytes", "gpu_nonlocal_bound_bytes",
                                                       "pinned_nonlocal_bound_bytes"))
                and config["start_ram_bytes"] == config["end_ram_bytes"] == 16 * gib
                and config["ram_floor_bytes"] == config["commit_floor_bytes"] == config["budget_floor_bytes"] == 4 * gib
                and config["wall_ms"] == 180000 and config["heartbeat_ms"] == 7500
                and config["max_sample_ms"] == 1000 and config["hip_runtime_version"] == 71526333,
                "invalid experimental memory contract")
    if config["schema"] == 1:
        require("gpu_binding" not in config, "legacy schema 1 config must not contain gpu_binding")
    else:
        gb = config.get("gpu_binding")
        require(isinstance(gb, dict) and set(gb.keys()) == GPU_BINDING_KEYS, "invalid gpu_binding keys")
        high, low = gb["adapter_luid_high"], gb["adapter_luid_low"]
        node, mask = gb["node_index"], gb["node_mask"]
        require(is_bdf(gb["hip_bdf"])
                and type(high) is int and -(1 << 31) <= high < (1 << 31)
                and unsigned(low) and low <= 0xffffffff and (high or low)
                and unsigned(node) and node < 32 and positive(mask) and mask == 1 << node
                and type(gb["vendor_id"]) is int and gb["vendor_id"] == 0x1002
                and positive(gb["boot_filetime"]) and is_sha256(gb["binding_sha256"]),
                "invalid gpu_binding values")


def validate_startup(log, config, model, requested_mode):
    limits = log.take("limits")
    require(equal_json(limits["config"], config), "logged limits differ from approved config")
    ready = log.take("driver_ready")
    pid, created = ready["pid"], ready["process_start_100ns"]
    require(positive(pid, 0xffffffff) and positive(limits["process"], 0xffffffff) and pid == limits["process"]
            and pid != config["supervisor_pid"] and positive(created)
            and config["supervisor_start_100ns"] <= created <= limits["utc_filetime_100ns"],
            "invalid driver_ready identity")
    runtime = log.take("runtime")
    high, low = runtime["adapter_luid_high"], runtime["adapter_luid_low"]
    node, mask = runtime["node_index"], runtime["node_mask"]
    require(integer_zero(runtime["hip_ordinal"]) and runtime["device"] == "ROCm0"
            and positive(runtime["runtime_version"]) and runtime["runtime_version"] == config["hip_runtime_version"]
            and isinstance(runtime["arch"], str) and runtime["arch"].split(":")[0] == "gfx1151"
            and type(runtime["hip_integrated"]) is int and runtime["hip_integrated"] in (0, 1)
            and runtime["mmap_capability"] is (runtime["hip_integrated"] == 0)
            and type(high) is int and -(1 << 31) <= high < (1 << 31)
            and unsigned(low) and low <= 0xffffffff and (high or low)
            and unsigned(node) and node < 32 and positive(mask) and mask == 1 << node,
            "invalid runtime identity, LUID, or node")
    if config.get("memory_contract") == EXPERIMENT:
        require(runtime["hip_integrated"] == 1 and node == 0 and mask == 1
                and runtime.get("dedicated_video_memory") == 102895403008, "experimental UMA runtime identity")
    if config["schema"] == 2:
        gb = config["gpu_binding"]
        require(runtime.get("identity_source") == "hip_pci_bus_id+approved_binding"
                and runtime.get("hip_pci_bus_id") == gb["hip_bdf"]
                and high == gb["adapter_luid_high"] and low == gb["adapter_luid_low"]
                and node == gb["node_index"] and mask == gb["node_mask"]
                and runtime.get("vendor_id") == gb["vendor_id"]
                and runtime.get("boot_filetime") == gb["boot_filetime"]
                and runtime.get("binding_sha256") == gb["binding_sha256"],
                "runtime GPU identity differs from approved gpu_binding")
    loaded = {}
    for name in MODULES:
        path = PureWindowsPath(log.take("module")["path"])
        require(path.is_absolute() and path.name.lower() == name
                and (not loaded or path.parent == loaded[MODULES[0]].parent), f"invalid module: {name}")
        loaded[name] = path
    require(PureWindowsPath(runtime["backend_path"]) == loaded["ggml-hip.dll"]
            and PureWindowsPath(runtime["hip_path"]) == loaded["amdhip64_7.dll"], "runtime module path mismatch")
    params = log.take("model_params")
    mode = config["expected_effective_mode"]
    require(requested_mode in ("none", "mmap", "auto") and params["load_mode"] == requested_mode
            and params["expected_effective_mode"] == mode
            and (mode == ("mmap" if runtime["mmap_capability"] else "none") if requested_mode == "auto" else mode == requested_mode)
            and PureWindowsPath(model).is_absolute() and PureWindowsPath(params["model"]) == PureWindowsPath(model),
            "unapproved model path or load mode")
    require(all(equal_json(params[key], value) for key, value in MODEL_PARAMS.items()), "unexpected model parameters")


def inventory(log, expected, kind):
    seen = set()
    for _ in expected:
        row = log.take(kind)
        name = row["name"]
        require(isinstance(name, str) and name in expected and name not in seen, f"{kind}: unexpected or duplicate {name}")
        entry = expected[name]
        correct = (row["type"].lower() == entry["type"] if kind == "gguf_tensor"
                   else row["buft"] == ("CPU" if name == HOST else "ROCm0"))
        require(correct and positive(row["bytes"]) and row["bytes"] == entry["bytes"] and row["match"] is True,
                f"{kind}: wrong metadata for {name}")
        seen.add(name)
    return len(seen)


def allocations(log, mode, host_bytes):
    parts = {"CPU": [], "ROCm0": [], "CPU_Mapped": []}
    if mode == "mmap":
        log.pair("mmap", FILE_BYTES, pre_detail="prefetch_requested")
        parts["CPU_Mapped"].append(log.pair("mapping_buffer", host_bytes, "CPU"))
    else:
        parts["CPU"].append(log.pair("arena", host_bytes, "CPU"))
    while log.at("pre_arena"):
        size = log.current["request_bytes"]
        require(positive(size) and size >= 128 and size % 128 == 0, "invalid ROCm0 arena request size")
        parts["ROCm0"].append(log.pair("arena", size, "ROCm0"))
    require(parts["ROCm0"], "ROCm0 arena missing")
    return parts


def f32(value):
    return struct.unpack("f", struct.pack("f", value))[0]


def progress(log, done, total, final=False):
    require(log.at("progress"), "expected progress callback")
    detail = log.current["detail"]
    require(isinstance(detail, str) and re.fullmatch(r"0(?:\.[0-9]+)?|1|[1-9](?:\.[0-9]+)?e-[0-9]+", detail),
            "invalid progress value encoding")
    fraction = float(detail)
    expected = 1.0 if final else f32(f32(done) / f32(total))
    require(math.isfinite(fraction) and 0 <= fraction <= 1 and f32(fraction) == expected, "unexpected loader progress value")
    log.sample("progress", detail=detail)


def uploads(log, mode, expected):
    total = sum(entry["bytes"] for entry in expected.values())
    done = previous_bytes = staging = 0
    seen = set()
    async_upload = mode == "none" and log.at("pre_staging")
    if async_upload:
        for _ in range(4):
            log.pair("staging", PINNED_BYTES, "ROCm_Host")
    for index in range(len(expected)):
        progress(log, done, total)
        require(log.at("pre_tensor_io"), "expected tensor upload")
        name = log.current["detail"]
        require(isinstance(name, str) and name in expected and name not in seen, f"unexpected or duplicate upload {name}")
        host = name == HOST
        size = expected[name]["bytes"]
        if mode == "mmap":
            require(host == (index == 0), "mmap CPU upload must precede GPU uploads")
            route = "mapped"
        elif host:
            require(index == len(expected) - 1, "non-mmap CPU upload must follow GPU uploads")
            route = "host_read"
        else:
            require(not previous_bytes or size <= previous_bytes, "GPU uploads must be largest-first")
            previous_bytes = size
            route = "async" if async_upload else "sync"
        log.sample("pre_tensor_io", size, route, name)
        if route == "sync" and (not staging or staging < size or staging > 2 * size):
            log.pair("staging", size, "CPU")
            staging = size
        seen.add(name)
        done += size
    progress(log, done, total, final=True)


def observed_parts(rows):
    buffers = {}
    for row in rows:
        require(row["native_ok"] is True, f"native placement rejected: {row['name']}")
        ident, buft, size = row["buffer_id"], row["buft"], row["buffer_size"]
        if ident not in buffers:
            require(ident == len(buffers) + 1, "unexpected buffer ID sequence")
            buffers[ident] = (buft, size, [])
        align = row["alignment"]
        require(align > 0 and align & (align - 1) == 0 and (buft != "ROCm0" or align == 128),
                "invalid buffer alignment")
        allocation = row["allocation"]
        padded = allocation if buft == "CPU_Mapped" else (allocation + align - 1) & ~(align - 1)
        buffers[ident][2].append((row["root_offset"], padded))
    result = defaultdict(list)
    for ident, (buft, size, spans) in buffers.items():
        offset = 0
        for start, extent in sorted(spans):
            require(start == offset and within(size, start, extent), f"noncontiguous {buft} arena coverage")
            offset += extent
        require(offset == size, f"incomplete {buft} arena coverage")
        result[buft].append({"buffer_id": ident, "bytes": size})
    return result


def audit(events, reference, approved_config, approved_model, approved_mode):
    result = {"errors": []}
    try:
        validate_config(approved_config)
        validate_clock(events, approved_config["max_sample_ms"])
        expected, mode = reference["tensors"], approved_config["expected_effective_mode"]
        log = DriverLog(events, approved_config)
        validate_startup(log, approved_config, approved_model, approved_mode)
        log.sample("before_load", reference["device_static_bytes"])
        count = log.take("gguf_count")["count"]
        require(positive(count) and count == len(expected), "GGUF registration count")
        gguf_count = inventory(log, expected, "gguf_tensor")
        log.sample("before_mappings", detail=mode)
        planned_count = inventory(log, expected, "planned_tensor")
        log.sample("planned_complete")
        requests = allocations(log, mode, expected[HOST]["bytes"])
        if approved_config.get("memory_contract") == EXPERIMENT:
            require(len(requests["ROCm0"]) == 1, "experiment requires a single fixed ROCm0 arena")
        log.sample("before_upload")
        uploads(log, mode, expected)
        log.sample("after_load_before_visit")
        rows = [log.take("tensor") for _ in expected]
        log.take("model_freed")
        log.take("backend_free")
        log.sample("after_backend_free")
        require(integer_zero(log.take("driver_end")["exit_code"]) and log.current is None, "driver success record missing or trailing events")
        result = placement(rows, expected, mode)
        result.update(gguf_tensor_count=gguf_count, planned_tensor_count=planned_count)
        if not result["errors"]:
            actual = observed_parts(rows)
            sizes_by_buft = {buft: sorted(part["bytes"] for part in parts) for buft, parts in requests.items()}
            for buft, sizes in sizes_by_buft.items():
                require(Counter(sizes) == Counter(part["bytes"] for part in actual[buft]),
                        f"{buft} arena request/unique buffer size mismatch")
            require(sum(sizes_by_buft["ROCm0"]) == reference["device_static_bytes"], "ROCm0 arena differs from pinned estimate")
            require(result["target_matches"] == TARGETS, "target counts differ")
            result.update(allocation_parts=sizes_by_buft, allocation_requests=requests, observed_buffers=dict(actual))
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as error:
        result["errors"].append(str(error))
    result["status"] = "PLACEMENT_PASS" if not result["errors"] else "REJECT"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("driver_jsonl", type=Path)
    parser.add_argument("reference_json", type=Path)
    parser.add_argument("new_audit_json", type=Path)
    parser.add_argument("--config-json", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--load-mode", choices=("none", "mmap", "auto"), required=True)
    args = parser.parse_args()
    try:
        reference_bytes = args.reference_json.read_bytes()
        require(hashlib.sha256(reference_bytes).hexdigest() == REFERENCE_SHA256, "fixed reference SHA-256 mismatch")
        reference = load_json(reference_bytes)
        config = load_json(args.config_json.read_text(encoding="utf-8"))
        with args.driver_jsonl.open(encoding="utf-8") as source:
            result = audit([load_json(line) for line in source], reference, config, args.model, args.load_mode)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        result = {"status": "REJECT", "errors": [str(error)]}
    with args.new_audit_json.open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2, ensure_ascii=False)
        output.write("\n")
    return 0 if result["status"] == "PLACEMENT_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
