"""Replay driver records and adjudicate model placement without reading a model."""

import argparse
import json
from collections import defaultdict
from pathlib import Path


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
        and remaining(row["physical_free"], 0, phys, ram_floor, strict=not (start or end)),
        "commit": row["commit_ok"] is True
        and remaining(row["commit_limit"], row["commit"], charge_commit, limits["commit_floor_bytes"], strict=True),
        "hip": row["hip_status"] == 0 and unsigned(hip_total) and hip_total > 0
        and unsigned(hip_free) and hip_free <= hip_total and remaining(hip_free, 0, local, budget_floor),
        "local": hresult_success(row["local_hresult"])
        and remaining(row["local_budget"], row["local_usage"], local, budget_floor),
        "nonlocal": hresult_success(row["nonlocal_hresult"])
        and ((row["nonlocal_budget"] == row["nonlocal_usage"] == nonlocal_bytes == 0)
             or remaining(row["nonlocal_budget"], row["nonlocal_usage"], nonlocal_bytes, budget_floor)),
    }
    charges = {"charge_phys": phys, "charge_commit": charge_commit, "charge_local": local, "charge_nonlocal": nonlocal_bytes}
    return checks, charges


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
    if row.get("usage_weights") is not True or not row.get("buffer_name") or row["buffer_name"] != row.get("buft"):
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
            and row.get("registry") == "ROCm" and isinstance(hip, dict) and hip.get("status") == 0
            and hip.get("device_memory") is True and hip.get("managed") is False
            and hip.get("physical_device") == 0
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


def load_json(line):
    return json.loads(line, object_pairs_hook=unique_object)


def audit(events, reference):
    expected = reference["tensors"]
    modes = [row.get("detail") for row in events if row.get("phase") == "before_mappings"]
    mode = modes[0] if len(modes) == 1 and modes[0] in {"none", "mmap"} else None
    result = placement([row for row in events if row.get("kind") == "tensor"], expected, mode)
    errors = result["errors"]
    if mode is None:
        errors.append("effective mode record missing or invalid")
    if not events or events[-1].get("kind") != "driver_end" or events[-1].get("exit_code") != 0:
        errors.append("driver success record missing")
    last_ticks = 0
    for seq, event in enumerate(events, 1):
        if (event.get("schema") != 1 or event.get("seq") != seq or not unsigned(event.get("ticks_ms"))
                or event["ticks_ms"] < last_ticks or not unsigned(event.get("utc_filetime_100ns"))):
            errors.append(f"invalid event sequence/timestamp at {seq}")
            break
        last_ticks = event["ticks_ms"]
    if any(event.get("kind") in {"error", "stopped"} for event in events):
        errors.append("driver recorded failure or stop")
    counts = [row.get("count") for row in events if row.get("kind") == "gguf_count"]
    if counts != [len(expected)]:
        errors.append("GGUF registration count")
    for kind in ("gguf_tensor", "planned_tensor"):
        rows = index_rows([row for row in events if row.get("kind") == kind], kind, errors)
        for name in sorted(rows.keys() ^ expected.keys()):
            errors.append(f"{kind}: unmatched {name}")
        for name in sorted(rows.keys() & expected.keys()):
            expected_label = expected[name]["type"] if kind == "gguf_tensor" else "CPU" if name == HOST else "ROCm0"
            label = rows[name].get("type" if kind == "gguf_tensor" else "buft")
            if kind == "gguf_tensor" and isinstance(label, str):
                label = label.lower()
            if (rows[name].get("match") is not True or label != expected_label
                    or rows[name].get("bytes") != expected[name]["bytes"]):
                errors.append(f"{kind}: wrong metadata for {name}")
        result[f"{kind}_count"] = len(rows)

    configs = [row["config"] for row in events if row.get("kind") == "limits"]
    samples = [row for row in events if row.get("kind") == "sample"]
    sequence = [row["phase"] for row in samples]
    mandatory = [
        "before_load", "before_mappings", "planned_complete", "pre_arena", "post_arena",
        "before_upload", "progress", "pre_tensor_io", "after_load_before_visit", "after_backend_free",
    ]
    if mode == "mmap":
        mandatory[3:3] = ["pre_mmap", "post_mmap"]
    elif "pre_mmap" in sequence:
        errors.append("unexpected mapping in non-mmap mode")
    remaining_phases = iter(sequence)
    if not all(phase in remaining_phases for phase in mandatory):
        errors.append("required sampling boundaries missing or misordered")
    arenas = []
    for phase in samples:
        if phase["phase"] == "pre_arena":
            arenas.append((phase["label"], phase["request_bytes"]))
        if phase["phase"] == "post_arena" and (
            not arenas or arenas.pop() != (phase["label"], phase["request_bytes"])
        ):
            errors.append("post-arena sample does not match the preceding request")
    if arenas:
        errors.append("arena request missing completion sample")
    transfers = index_rows(
        [row | {"name": row.get("detail")} for row in samples if row.get("phase") == "pre_tensor_io"],
        "tensor I/O", errors,
    )
    for name in sorted(transfers.keys() ^ expected.keys()):
        errors.append(f"tensor I/O: unmatched {name}")
    for name in sorted(transfers.keys() & expected.keys()):
        paths = {"mapped"} if mode == "mmap" else {"host_read"} if name == HOST else {"async", "sync"}
        if transfers[name].get("request_bytes") != expected[name]["bytes"] or transfers[name].get("label") not in paths:
            errors.append(f"tensor I/O: invalid route or volume for {name}")
    markers = [event.get("kind") for event in events if event.get("kind") in {"model_freed", "backend_free", "driver_end"}]
    if markers != ["model_freed", "backend_free", "driver_end"]:
        errors.append("cleanup markers missing or misordered")
    if not any(row["phase"] == "progress" and row.get("detail") == "1" for row in samples):
        errors.append("completed loader progress callback missing")
    if result["by_buft"].get("ROCm0", {}).get("unique_buffer_bytes") != reference["device_static_bytes"]:
        errors.append("observed ROCm0 capacity differs from the pinned arena estimate")
    if result["target_matches"] != TARGETS:
        errors.append("target counts differ")
    if len(configs) != 1:
        errors.append("limits record missing or repeated")
    else:
        if configs[0].get("expected_effective_mode") != mode:
            errors.append("effective mode differs from the approved plan")
        for row in samples:
            checks, charges = budget_checks(row, configs[0])
            if checks != row.get("checks") or not all(checks.values()) or row.get("allow") is not True:
                errors.append(f"gate rejected or replay disagreed at sequence {row['seq']}")
            if any(row.get(key) != value for key, value in charges.items()):
                errors.append(f"request charges disagreed at sequence {row['seq']}")
    result["status"] = "PLACEMENT_PASS" if not errors else "REJECT"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("driver_jsonl", type=Path)
    parser.add_argument("reference_json", type=Path)
    parser.add_argument("new_audit_json", type=Path)
    args = parser.parse_args()
    try:
        reference = load_json(args.reference_json.read_text(encoding="utf-8"))
        with args.driver_jsonl.open(encoding="utf-8") as source:
            result = audit([load_json(line) for line in source], reference)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        result = {"status": "REJECT", "errors": [str(error)]}
    with args.new_audit_json.open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2, ensure_ascii=False)
        output.write("\n")
    return 0 if result["status"] == "PLACEMENT_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
