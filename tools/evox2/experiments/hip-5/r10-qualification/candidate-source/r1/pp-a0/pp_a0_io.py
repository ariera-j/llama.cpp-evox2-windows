"""Create a CPU plan or audit one PP-A0 worker result. Does not launch a GPU worker."""
import argparse
import csv
import json
import math
from pathlib import Path
import re
from statistics import median
import struct
import subprocess
import sys


FIELDS = ("mode", "distribution", "tokens", "active", "pitch", "offset", "seed",
          "warmup", "samples", "first_step", "device_budget", "host_budget")
OPS_HEADER = ("run_id", "process_index", "op_index", "phase", "step", "wall_ms",
              "start_utc_ms", "end_utc_ms", "valid", "used", "ids_hash", "storage_hash")
TYPES = {"w": 101, "x": 0, "y": 0, "ids_root": 26, "ids": 26}
TIMES = ("backend_setup_ms", "fixture_generation_ms", "fixture_upload_ms", "validation_prep_ms",
         "readback_ms", "cpu_reference_ms", "files_ms", "main_to_summary_ms", "validation_replay_ms")
BOUNDARY = "input_ready_to_backend_stream_sync_return"
SOURCE = "ce6ce3646d7da98b028447b8f42697c78f26f897"
HIP = "0011aa3b85dd62cd117a65789e00a1156b70388c312f88bbf5495caeefbb0d37"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def object_pairs(pairs):
    obj = {}
    for name, value in pairs:
        require(name not in obj, f"duplicate key: {name}")
        obj[name] = value
    return obj


def reject_constant(value):
    raise ValueError(f"invalid JSON number: {value}")


def parse_json(text):
    return json.loads(text, object_pairs_hook=object_pairs, parse_constant=reject_constant)


def read_json(path):
    return parse_json(path.read_text(encoding="utf-8"))


def keys(obj, names):
    require(type(obj) is dict and obj.keys() == set(names), f"expected fields {sorted(names)}")


def integer(value, lower=0, upper=2**64 - 1):
    return type(value) is int and lower <= value <= upper


def number(value):
    return type(value) in (float, int) and 0 <= value and math.isfinite(value)


def hex16(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{16}", value) is not None


def config_args(config):
    keys(config, (*FIELDS, "schema"))
    require(config["schema"] == "pp-a0-config-v1", "config schema mismatch")
    require(config["mode"] in ("timing", "verify"), "invalid mode")
    require(type(config["distribution"]) is str and
            re.fullmatch(r"[a-z0-9-]{1,32}", config["distribution"]), "invalid distribution")
    for field in FIELDS[2:]:
        require(integer(config[field]), f"invalid integer: {field}")
    return [str(config[field]) for field in FIELDS]


def fixture_hash(values):
    result = 14695981039346656037
    for value in values:
        for byte in struct.pack("<i", value):
            result = ((result ^ byte) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return f"{result:016x}"


def expected_tensors(config):
    tokens, pitch, offset = (config[key] for key in ("tokens", "pitch", "offset"))
    experts = 32 if config["distribution"].startswith("small-") else 512
    root_t = tokens + (offset == pitch)
    return {
        "w": ([640, 2560, experts, 1], [17, 340, 870400, 870400 * experts], 870400 * experts, 0),
        "x": ([640, 10, tokens, 1], [4, 2560, 25600, 25600 * tokens], 25600 * tokens, 0),
        "y": ([2560, 10, tokens, 1], [4, 10240, 102400, 102400 * tokens], 102400 * tokens, 0),
        "ids_root": ([pitch // 4, root_t, 1, 1], [4, pitch, pitch * root_t, pitch * root_t], pitch * root_t, 0),
        "ids": ([10, tokens, 1, 1], [4, pitch, pitch * root_t, pitch * root_t], (tokens - 1) * pitch + 40, offset),
    }


def validate_plan(doc):
    keys(doc, ("plan", "schedules"))
    plan = doc["plan"]
    keys(plan, ("schema", "source_sha", "backend_sha256", "boundary", "fixture_hash", "config",
                "tensors", "op_count", "memory"))
    require((plan["schema"], plan["source_sha"], plan["backend_sha256"], plan["boundary"], plan["fixture_hash"]) ==
            ("pp-a0-plan-v1", SOURCE, HIP, BOUNDARY, "fnv1a64-le"), "plan identity mismatch")
    config = plan["config"]
    config_args(config)
    tokens, pitch, offset = (config[key] for key in ("tokens", "pitch", "offset"))
    name, active = config["distribution"], config["active"]
    small = name.startswith("small-")
    require(pitch in (40, 2048) and (offset == 0 or small and offset == (40 if pitch == 40 else 4)),
            "unsupported layout config")
    if small:
        require(name in ("small-valid", "small-edges", "small-sentinel") and tokens in (2, 16) and active == 32
                and config["mode"] == "verify", "unsupported small fixture")
    elif name in ("subset-fixed", "subset-rotate"):
        require(tokens == 1024 and (active == 128 or name == "subset-fixed" and active == 10),
                "unsupported subset config")
    else:
        require(active == 512 and (name in ("balanced-fixed", "balanced-rotate") and
                tokens in (349, 512, 885, 1024, 2048) or name == "hot8" and tokens == 1024),
                "unsupported performance config")
    warmup, samples = config["warmup"], config["samples"]
    require(warmup <= 100 and samples <= 100 and (warmup == samples == 0 if config["mode"] == "verify"
                                                  else samples > 0), "invalid repetition counts")
    expected_count = 1 + warmup + samples
    require(integer(plan["op_count"], expected_count, expected_count) and
            config["first_step"] + expected_count <= 256, "invalid op count")
    tensors = plan["tensors"]
    keys(tensors, TYPES)
    for name, (shape, stride, span, off) in expected_tensors(config).items():
        tensor = tensors[name]
        keys(tensor, ("type", "shape", "stride", "span", "offset", "allocation_bytes", "root"))
        allocation = 0 if name == "ids" else span + (204 if name == "w" else 0)
        require(tensor == dict(type=TYPES[name], shape=shape, stride=stride, span=span, offset=off,
                               allocation_bytes=allocation, root="ids_root" if name == "ids" else None),
                f"invalid tensor contract: {name}")
        require(all(integer(item) for item in (*tensor["shape"], *tensor["stride"], tensor["type"],
                                               tensor["span"], tensor["offset"], tensor["allocation_bytes"])),
                f"noninteger tensor contract: {name}")
    require(tensors["ids"]["span"] + offset <= tensors["ids_root"]["span"], "ID view exceeds root")
    memory = plan["memory"]
    mib = 2**20
    rows = tokens * 10
    expert_count = tensors["w"]["shape"][2]
    root_names = ("w", "x", "y", "ids_root")
    expected_memory = dict(
        payload=sum(tensors[name]["span"] for name in root_names),
        arena=sum((tensors[name]["allocation_bytes"] + 127) // 128 * 128 for name in root_names),
        scratch_maps=rows * 8,
        scratch_gather=tensors["x"]["span"],
        scratch_scatter=tensors["y"]["span"],
        scratch_expand=640 * 2560 * 4,
        pool_reserve=64 * mib,
        blas_reserve=256 * mib,
        device_runtime_reserve=128 * mib,
        host_schedules=expected_count * (tensors["ids_root"]["span"] + rows * 4 + expert_count * 4 + 1024),
        host_activation=tensors["x"]["span"],
        host_weight_chunk=870400,
        host_readback=tensors["y"]["span"],
        host_reference_work=64 * mib + rows * 16,
        host_grouping=tensors["ids"]["span"] + rows * 12 + expert_count * 4,
        host_runtime_reserve=128 * mib,
    )
    expected_memory["device_required"] = sum(v for k, v in expected_memory.items()
                                             if k not in ("payload",) and not k.startswith("host_"))
    expected_memory["host_required"] = sum(v for k, v in expected_memory.items() if k.startswith("host_"))
    require(memory == expected_memory and all(integer(v) for v in memory.values()) and
            memory["device_required"] <= config["device_budget"] <= 2**31 and
            memory["host_required"] <= config["host_budget"] <= 2**31, "invalid memory budget")
    items = doc["schedules"]
    require(type(items) is list and len(items) == expected_count, "schedule count mismatch")
    fingerprints = {}
    for i, schedule in enumerate(items):
        keys(schedule, ("step", "valid", "used", "ids_hash", "storage_hash", "counts", "ordered"))
        require(all(integer(schedule[k]) for k in ("step", "valid", "used")) and
                schedule["step"] == config["first_step"] + i, "invalid schedule identity")
        require(type(schedule["ordered"]) is list and len(schedule["ordered"]) == rows, "invalid ID count")
        ordered = tuple(schedule["ordered"])
        require(all(integer(expert, -1, expert_count - 1) for expert in ordered), "ID out of range")
        if ordered not in fingerprints:
            counts = [0] * expert_count
            storage = [-99] * (tensors["ids_root"]["span"] // 4)
            for n, expert in enumerate(ordered):
                if expert >= 0:
                    counts[expert] += 1
                storage[(offset + (n // 10) * pitch) // 4 + n % 10] = expert
            fingerprints[ordered] = counts, fixture_hash(ordered), fixture_hash(storage)
        counts, ids_hash, storage_hash = fingerprints[ordered]
        require(schedule["counts"] == counts and all(integer(v) for v in schedule["counts"]) and
                schedule["used"] == sum(v > 0 for v in counts) and schedule["valid"] == sum(counts) and
                schedule["ids_hash"] == ids_hash and schedule["storage_hash"] == storage_hash, "schedule distribution or bytes mismatch")
    return plan


def make_plan(worker, config):
    args = config_args(config)
    result = subprocess.run([str(worker.resolve()), "plan", *args], capture_output=True, check=True, encoding="utf-8")
    doc = parse_json(result.stdout)
    validate_plan(doc)
    require(doc["plan"]["config"] == config, "worker did not reproduce requested config")
    return doc


def audit(plan_doc, output):
    plan = validate_plan(plan_doc)
    schedules = plan_doc["schedules"]
    result = read_json(output / "result.json")
    keys(result, ("schema", "status", "run_id", "process_index", "pid", "creation_filetime", "plan",
                  "placement", "weights_hash", "activation_hash", "timing", "steady", "numeric"))
    run_id = result["run_id"]
    require(result["schema"] == "pp-a0-result-v1" and result["status"] in ("PASS", "FAIL") and
            type(run_id) is str and re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", run_id) and output.name == run_id and
            integer(result["process_index"], 1, 2**32 - 1) and integer(result["pid"], 1, 2**32 - 1) and
            type(result["creation_filetime"]) is str and re.fullmatch(r"[1-9][0-9]{0,19}", result["creation_filetime"])
            and int(result["creation_filetime"]) < 2**64 and result["plan"] == plan
            and hex16(result["weights_hash"]) and hex16(result["activation_hash"]), "invalid result identity")
    placement = result["placement"]
    keys(placement, ("device", "buffer", "alignment", "arena", "offsets"))
    arena = plan["memory"]["arena"]
    require(placement["device"] == placement["buffer"] == "ROCm0" and
            integer(placement["alignment"], 128, 128) and integer(placement["arena"], arena, arena) and
            type(placement["offsets"]) is list and len(placement["offsets"]) == 4, "invalid placement")
    ranges = []
    for name, base in zip(("w", "x", "y", "ids_root"), placement["offsets"]):
        size = plan["tensors"][name]["allocation_bytes"]
        require(integer(base, 0, arena - size) and base % 128 == 0, "invalid placement offset")
        ranges.append((base, base + size))
    ranges.sort()
    require(all(left[1] <= right[0] for left, right in zip(ranges, ranges[1:])), "overlapping placement")
    require(read_json(output / "schedules.json") ==
            dict(schema="pp-a0-schedules-v1", run_id=run_id, schedules=schedules), "schedules do not match plan")
    config = plan["config"]
    verify = config["mode"] == "verify"
    keys(result["timing"], TIMES)
    for name in TIMES:
        value = result["timing"][name]
        require(value is None if verify and name == "validation_replay_ms" else number(value),
                f"timing field mismatch: {name}")
    steady = []
    with (output / "ops.csv").open(encoding="ascii", newline="") as file:
        reader = csv.reader(file, strict=True)
        require(tuple(next(reader, ())) == OPS_HEADER, "invalid ops CSV header")
        for index, schedule in enumerate(schedules):
            row = next(reader, ())
            phase = "cold" if index == 0 else "warmup" if index <= config["warmup"] else "steady"
            require(len(row) == len(OPS_HEADER) and row[:5] ==
                    [run_id, str(result["process_index"]), str(index), phase, str(schedule["step"])] and
                    row[8:] == [str(schedule["valid"]), str(schedule["used"]), schedule["ids_hash"],
                                schedule["storage_hash"]], "op CSV identity or phase mismatch")
            wall = float(row[5])
            start, end = map(int, row[6:8])
            require(number(wall) and 0 < start <= end, "invalid op interval")
            if phase == "steady":
                steady.append(wall)
        require(next(reader, None) is None, "extra op CSV record")
    expected = dict(n=len(steady), median_ms=median(steady), min_ms=min(steady), max_ms=max(steady)) if steady else None
    require(result["steady"] == expected, "steady statistics mismatch")
    numeric = result["numeric"]
    keys(numeric, ("step", "finite_checked", "nonfinite", "sentinel_checked", "sentinel_mismatch", "compared",
                   "mismatch", "max_abs", "max_rel_nonzero_ref", "rms", "max_bound_fraction", "output_hash",
                   "worst_abs_position", "first_mismatch"))
    last = schedules[-1]
    total = config["tokens"] * 10 * 2560
    if config["distribution"].startswith("small-"):
        expected_points = total
    else:
        # Per expert: first row, last row, interior row. Add both boundary rows of the last token.
        expected_points = 3 * last["used"] + 20
        for index in range(len(last["ordered"]) - 10, len(last["ordered"])):
            expert = last["ordered"][index]
            prefix, suffix = last["ordered"][:index], last["ordered"][index + 1:]
            if expert >= 0:
                expected_points -= int(expert not in prefix) + int(expert not in suffix)
    require(integer(numeric["step"], last["step"], last["step"]) and
            integer(numeric["finite_checked"], total, total) and
            integer(numeric["sentinel_checked"], total - last["valid"] * 2560, total - last["valid"] * 2560)
            and integer(numeric["compared"], expected_points, expected_points) and
            integer(numeric["nonfinite"], 0, total) and
            integer(numeric["sentinel_mismatch"], 0, numeric["sentinel_checked"]) and
            integer(numeric["mismatch"], 0, expected_points) and
            all(number(numeric[k]) for k in ("max_abs", "max_rel_nonzero_ref", "rms", "max_bound_fraction")) and
            hex16(numeric["output_hash"]), "invalid numeric coverage or statistics")
    require(numeric["max_bound_fraction"] <= 1 or numeric["mismatch"] > 0,
            "bound fraction exceeds one without numeric mismatch")
    failed = any(numeric[k] for k in ("nonfinite", "sentinel_mismatch", "mismatch"))
    require((result["status"] == "FAIL") == failed and (numeric["first_mismatch"] is not None) == failed,
            "numeric status mismatch")
    for name in ("worst_abs_position", "first_mismatch"):
        pos = numeric[name]
        if name == "first_mismatch" and pos is None:
            continue
        keys(pos, ("token", "slot", "row", "expert"))
        require(integer(pos["token"], 0, config["tokens"] - 1) and integer(pos["slot"], 0, 9) and
                integer(pos["row"], 0, 2559) and integer(pos["expert"], -1, 511) and
                pos["expert"] == last["ordered"][pos["token"] * 10 + pos["slot"]], "invalid numeric position")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan")
    plan.add_argument("worker", type=Path)
    plan.add_argument("catalog", type=Path)
    plan.add_argument("case")
    check = sub.add_parser("audit")
    check.add_argument("approved_plan", type=Path)
    check.add_argument("worker_output", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "plan":
            catalog = read_json(args.catalog)
            keys(catalog, ("schema", "cases"))
            require(catalog["schema"] == "pp-a0-catalog-v1", "catalog schema mismatch")
            print(json.dumps(make_plan(args.worker, catalog["cases"][args.case]), separators=(",", ":")))
        else:
            result = audit(read_json(args.approved_plan), args.worker_output)
            print(json.dumps({"schema": "pp-a0-audit-v1", "worker_status": result["status"],
                              "run_id": result["run_id"], "process_index": result["process_index"]}))
            return 0 if result["status"] == "PASS" else 1
    except subprocess.CalledProcessError as error:
        print(error.stderr.strip(), file=sys.stderr)
        return 1
    except (ArithmeticError, csv.Error, KeyError, OSError, TypeError, ValueError) as error:
        print(f"PP-A0 schema/plan failure: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
