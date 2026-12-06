"""Validate TG-A0 stdout and optional v1/v2 profile stderr. CPU and GPU metrics stay separate."""
import argparse
import json
import math
from pathlib import Path
import re
import statistics
import struct


def expect(condition, reason):
    if not condition:
        raise ValueError(reason)


def fields(items):
    result = {}
    for item in items:
        key, value = item.split("=", 1)
        expect(key and key not in result, f"invalid or duplicate key: {key}")
        result[key] = value
    return result


def number(text):
    value = float(text)
    expect(math.isfinite(value) and value >= 0, f"invalid timing or error metric: {text}")
    return value


def integer(text):
    value = int(text)
    expect(value >= 0, f"invalid nonnegative integer: {text}")
    return value


def expected_ids(mode, step):
    start = 10*step if mode == "rotate" else 0
    return [(511 + 73*i) % 512 for i in range(start, start + 10)]


def read_bench(path, mode):
    lines = path.read_text(encoding="utf-8-sig").splitlines()

    def unique(prefix):
        match, = (line for line in lines if line.startswith(prefix + ","))
        return fields(match.split(",")[1:])

    expect(lines.count(f"PASS {mode}") == 1, f"{mode}: missing unique bench PASS")
    placement = unique("placement")
    expect(placement["name"] == placement["buffer"] == "ROCm0", "placement mismatch")
    expect(integer(placement["buffer_bytes"]) == 445775104, "arena mismatch")
    ready = unique("ready")
    expect(ready["mode"] == mode and ready["id_pitch"] == "2048" and ready["id_span"] == "40",
           "TG-A0 ID layout mismatch")
    numeric = unique("numeric")
    expect(integer(numeric["n"]) == 25600 and integer(numeric["step"]) == (36 if mode == "rotate" else 0),
           "numerical contract mismatch")
    expect(number(numeric["max_bound_fraction"]) <= 1, "numerical bound")
    for key in ("max_abs", "max_rel_gt_1e-6", "nmse"):
        number(numeric[key])
    ops = [line.split(",") for line in lines if line.startswith("op,")]
    expect(len(ops) == (0 if mode == "verify" else 37), "bench op count")
    times = []
    for step, row in enumerate(ops):
        phase = "first" if step == 0 else "warmup" if step < 5 else "warm"
        expect(len(row) == 14 and row[1] == phase and integer(row[2]) == step and
               [integer(item) for item in row[4:]] == expected_ids(mode, step), f"bench schedule step {step}")
        times.append(number(row[3]))
    if mode != "verify":
        summary = unique("summary")
        expect(summary["n"] == "32" and summary["warmup"] == "5", "bench summary count")
        for key, reducer in (("median_ms", statistics.median), ("min_ms", min), ("max_ms", max)):
            expect(abs(number(summary[key]) - reducer(times[5:])) <= 2e-9, f"bench summary {key}")
    return times


CPU_PARTS = ("cpu_id_submit_ns", "cpu_id_wait_ns", "cpu_group_ns", "cpu_map_submit_ns", "cpu_map_wait_ns",
             "cpu_pool_alloc_ns", "cpu_pool_release_ns", "cpu_blas_handle_ns", "cpu_end_wait_ns", "cpu_record_ns")
GPU_PARTS = ("gpu_id_ms", "gpu_map_ms", "gpu_gather_ms", "gpu_inverse_ms")
POOL_KEYS = ("allocs", "reuses", "misses", "oom_retries", "releases", "evictions", "request_bytes",
             "new_bytes", "reuse_bytes", "pool_peak_bytes")


def read_interval(row, key):
    status = integer(row[key + "_status"])
    expect(status == 0, f"{key}: HIP elapsed API failure")
    bits_text = row[key + "_bits"]
    expect(re.fullmatch(r"[0-9a-f]{8}", bits_text), f"{key}: invalid float32 bits")
    bits = bytes.fromhex(bits_text)
    value, = struct.unpack(">f", bits)
    raw = row[key + "_raw"]
    if math.isnan(value):
        state = "nan"
        expect(raw == "nan", f"{key}: inconsistent NaN")
    elif math.isinf(value):
        state = "infinity"
        expect(raw == ("+inf" if value > 0 else "-inf"), f"{key}: inconsistent infinity")
    else:
        decimal = float(raw)
        expect(math.isfinite(decimal) and struct.pack(">f", decimal) == bits, f"{key}: raw/bits mismatch")
        state = "negative" if value < 0 else "ok"
    expect(row[key + "_state"] == state, f"{key}: inconsistent interval state")
    return {"gpu_interval_valid": state == "ok", "state": state, "hip_status": status,
            "raw_ms": value if math.isfinite(value) else raw, "raw_bits": bits_text}


def metric_stats(values):
    return {"n": len(values), "median": statistics.median(values), "min": min(values), "max": max(values),
            "mean": statistics.mean(values), "stdev": statistics.stdev(values) if len(values) > 1 else None} if values else {"n": 0}


def phase_summary(operations):
    def coverage(intervals, with_stats=True):
        valid = [row["raw_ms"] for row in intervals if row["gpu_interval_valid"]]
        measured = len(intervals)
        missing = measured - len(valid)
        result = {"valid": len(valid), "invalid": missing,
                  "valid_fraction": len(valid)/measured if measured else None,
                  "invalid_fraction": missing/measured if measured else None}
        if with_stats:
            result["ms"] = metric_stats(valid)
        return result

    result = {}
    for phase in ("cold", "warmup", "warm"):
        ops = [op for op in operations if op["phase"] == phase]
        per_key = {key: [op["gpu_intervals"][key] for op in ops] for key in (*GPU_PARTS, "gpu_span_ms")}
        for key in ("gpu_dequant_ms", "gpu_sgemm_ms"):
            per_key[key] = [row["gpu_intervals"][key] for op in ops for row in op["experts"]]
        complete = [op for op in ops if op["gpu_timing_valid"]]
        result[phase] = {
            "ops": len(ops), "complete_gpu_ops": len(complete),
            "gpu_coverage": coverage([row for rows in per_key.values() for row in rows], with_stats=False),
            "gpu_by_interval": {key: coverage(rows) for key, rows in per_key.items()},
            "gpu_totals_ms": {key: metric_stats([op["gpu_ms"][key] for op in ops if op["gpu_ms"][key] is not None])
                              for key in ("gpu_dequant_total_ms", "gpu_sgemm_total_ms",
                                          "gpu_expert_total_ms", "gpu_classified_total_ms", "gpu_unclassified_ms")},
            "cpu_ns": {key: metric_stats([op["cpu_ns"][key] for op in ops]) for key in (ops[0]["cpu_ns"] if ops else ())},
        }
    return result


def read_profile(path, mode, enabled, outer):
    lines = [line.split(",") for line in path.read_text(encoding="utf-8-sig").splitlines() if line.startswith("TG4A,")]
    if not enabled:
        expect(not lines, "unexpected timing records while OFF")
        return None
    count = 1 if mode == "verify" else 37
    expect(len(lines) == 2 + count*11, "missing, truncated or excess timing records")
    version = lines[0][1]
    expect(version in ("v1", "v2") and lines[0][:3] == ["TG4A", version, "meta"] and
           lines[-1][:3] == ["TG4A", version, "end"], "profile framing")
    v2 = version == "v2"
    meta, footer = (fields(row[3:]) for row in (lines[0], lines[-1]))
    expect(meta["api_stage"] == "none" and integer(meta["hip_status"]) == 0 and footer["status"] in (("ok", "partial") if v2 else ("ok",)),
           "invalid or incomplete profile")
    expect(tuple(integer(meta[key]) for key in ("ops", "events_created", "events_destroyed", "destroy_errors"))
           == (count, 48, 48, 0), "event lifetime mismatch")
    operations = []
    for step in range(count):
        at = 1 + step*11
        op = lines[at]
        expect(op[:3] == ["TG4A", version, "op"], f"missing op {step}")
        value = fields(op[3:])
        expect(integer(value["step"]) == step, f"op order {step}")
        if v2:
            expect(value["structural_valid"] == "1" and value["cpu_timing_valid"] == "1",
                   f"op structure or CPU timing invalid at {step}")
        else:
            expect(value["status"] == "ok", f"op status {step}")
        expect(tuple(integer(value[key]) for key in ("u", "expansions", "sgemms", "record_calls"))
               == (10, 10, 10, 48), "dispatch counts")
        pool = {key: integer(value[key]) for key in POOL_KEYS}
        expect(pool["allocs"] == pool["releases"] == pool["reuses"] + pool["misses"] == 13 and
               pool["oom_retries"] == pool["evictions"] == 0 and pool["request_bytes"] == 65_664_080,
               "unexpected pool behavior")
        cpu = {key: integer(value[key]) for key in (*CPU_PARTS, "cpu_wall_ns", "cpu_collect_ns")}
        intervals = {}

        def gpu_fields(row, keys, details):
            if not v2:
                return {key: number(row[key]) for key in keys}
            for key in keys:
                details[key] = read_interval(row, key)
            return {key: detail["raw_ms"] if detail["gpu_interval_valid"] else None for key, detail in details.items()}

        gpu = gpu_fields(value, (*GPU_PARTS, "gpu_span_ms"), intervals)
        experts = []
        for ordinal, row in enumerate(lines[at + 1:at + 11]):
            expect(row[:3] == ["TG4A", version, "expert"], "expert record")
            expert = fields(row[3:])
            actual = tuple(integer(expert[key]) for key in ("step", "ordinal", "id", "n"))
            expect(actual == (step, ordinal, sorted(expected_ids(mode, step))[ordinal], 1), f"expert order {step}")
            detail = {}
            reading = {"id": actual[2], "n": actual[3], "cpu_sgemm_ns": integer(expert["cpu_sgemm_ns"]),
                       **gpu_fields(expert, ("gpu_dequant_ms", "gpu_sgemm_ms"), detail)}
            if v2:
                reading["gpu_intervals"] = detail
            experts.append(reading)
        cpu["cpu_sgemm_total_ns"] = sum(row["cpu_sgemm_ns"] for row in experts)
        cpu["cpu_other_ns"] = cpu["cpu_wall_ns"] - sum(cpu[k] for k in CPU_PARTS) - cpu["cpu_sgemm_total_ns"]
        expect(cpu["cpu_other_ns"] >= 0 and cpu["cpu_wall_ns"] > 0, "CPU partitions overlap or empty wall")
        if outer:
            cpu["cpu_outer_remainder_ns"] = round(outer[step]*1_000_000) - cpu["cpu_wall_ns"] - cpu["cpu_collect_ns"]
            if v2:
                expect(cpu["cpu_outer_remainder_ns"] >= 0, "CPU wall and collection exceed outer timer")
        for name in ("dequant", "sgemm"):
            components = [row[f"gpu_{name}_ms"] for row in experts]
            gpu[f"gpu_{name}_total_ms"] = math.fsum(components) if None not in components else None
        components = [gpu[k] for k in (*GPU_PARTS, "gpu_dequant_total_ms", "gpu_sgemm_total_ms")]
        complete = None not in (*components, gpu["gpu_span_ms"])
        gpu["gpu_unclassified_ms"] = gpu["gpu_span_ms"] - math.fsum(components) if complete else None
        operation = {"step": step, "cpu_ns": cpu, "gpu_ms": gpu, "pool": pool, "experts": experts}
        if v2:
            expert_totals = [gpu["gpu_dequant_total_ms"], gpu["gpu_sgemm_total_ms"]]
            gpu["gpu_expert_total_ms"] = math.fsum(expert_totals) if None not in expert_totals else None
            gpu["gpu_classified_total_ms"] = math.fsum(components) if None not in components else None
            expect(value["gpu_timing_valid"] == str(int(complete)), f"GPU timing flag mismatch at {step}")
            operation.update(phase="cold" if step == 0 else "warmup" if step < 5 else "warm",
                             structural_valid=True, cpu_timing_valid=True, gpu_timing_valid=complete,
                             gpu_intervals=intervals)
        operations.append(operation)
    result = {"schema": version, "init_ns": integer(meta["init_ns"]), "cleanup_ns": integer(meta["cleanup_ns"]),
              "host_state_bytes": integer(meta["host_state_bytes"]),
              "output_ns": integer(footer["output_ns"]), "operations": operations}
    if v2:
        complete = all(op["gpu_timing_valid"] for op in operations)
        expect(footer["status"] == ("ok" if complete else "partial"), "profile footer/status mismatch")
        result.update(gpu_timing_valid=complete, phases=phase_summary(operations))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("verify", "fixed", "rotate"))
    parser.add_argument("instrumentation", choices=("off", "on"))
    parser.add_argument("stdout", type=Path)
    parser.add_argument("stderr", type=Path)
    parser.add_argument("--require-v2", action="store_true", help="require v2 for new ON runs")
    args = parser.parse_args()
    try:
        outer = read_bench(args.stdout, args.mode)
        profile = read_profile(args.stderr, args.mode, args.instrumentation == "on", outer)
        expect(not args.require_v2 or profile is None or profile["schema"] == "v2", "expected v2")
        partial = profile is not None and not profile.get("gpu_timing_valid", True)
        result = {"mode": args.mode, "outer_ms": outer, "profile": profile, "status": "PARTIAL" if partial else "PASS",
                  "gpu_complete_for_analysis": None if profile is None else not partial}
        if outer:
            result["outer_warm"] = {"n": len(outer[5:]), "median_ms": statistics.median(outer[5:]),
                                    "min_ms": min(outer[5:]), "max_ms": max(outer[5:]),
                                    "mean_ms": statistics.mean(outer[5:]), "stdev_ms": statistics.stdev(outer[5:])}
        print(json.dumps(result, allow_nan=False, indent=2))
        return 2 if partial else 0
    except (IndexError, KeyError, OSError, OverflowError, ValueError) as error:
        parser.exit(1, f"HOLD: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
