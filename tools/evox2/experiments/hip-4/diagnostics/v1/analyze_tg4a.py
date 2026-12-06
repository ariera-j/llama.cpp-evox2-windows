"""Validate TG-A0 stdout and optional v1 profile stderr. CPU and GPU metrics stay separate."""
import argparse
import json
import math
from pathlib import Path
import statistics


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


def read_profile(path, mode, enabled, outer):
    lines = [line.split(",") for line in path.read_text(encoding="utf-8-sig").splitlines() if line.startswith("TG4A,")]
    if not enabled:
        expect(not lines, "unexpected timing records while OFF")
        return None
    count = 1 if mode == "verify" else 37
    expect(len(lines) == 2 + count*11, "missing, truncated or excess timing records")
    expect(lines[0][:3] == ["TG4A", "v1", "meta"] and lines[-1][:3] == ["TG4A", "v1", "end"], "profile framing")
    meta, footer = (fields(row[3:]) for row in (lines[0], lines[-1]))
    expect(meta["api_stage"] == "none" and integer(meta["hip_status"]) == 0 and footer["status"] == "ok",
           "invalid or incomplete profile")
    expect(tuple(integer(meta[key]) for key in ("ops", "events_created", "events_destroyed", "destroy_errors"))
           == (count, 48, 48, 0), "event lifetime mismatch")
    operations = []
    for step in range(count):
        at = 1 + step*11
        op = lines[at]
        expect(op[:3] == ["TG4A", "v1", "op"], f"missing op {step}")
        value = fields(op[3:])
        expect(value["status"] == "ok" and integer(value["step"]) == step, f"op status/order {step}")
        expect(tuple(integer(value[key]) for key in ("u", "expansions", "sgemms", "record_calls"))
               == (10, 10, 10, 48), "dispatch counts")
        pool = {key: integer(value[key]) for key in POOL_KEYS}
        expect(pool["allocs"] == pool["releases"] == pool["reuses"] + pool["misses"] == 13 and
               pool["oom_retries"] == pool["evictions"] == 0 and pool["request_bytes"] == 65_664_080,
               "unexpected pool behavior")
        cpu = {key: integer(value[key]) for key in (*CPU_PARTS, "cpu_wall_ns", "cpu_collect_ns")}
        gpu = {key: number(value[key]) for key in (*GPU_PARTS, "gpu_span_ms")}
        experts = []
        for ordinal, row in enumerate(lines[at + 1:at + 11]):
            expect(row[:3] == ["TG4A", "v1", "expert"], "expert record")
            expert = fields(row[3:])
            actual = tuple(integer(expert[key]) for key in ("step", "ordinal", "id", "n"))
            expect(actual == (step, ordinal, sorted(expected_ids(mode, step))[ordinal], 1), f"expert order {step}")
            experts.append({"id": actual[2], "n": actual[3], "cpu_sgemm_ns": integer(expert["cpu_sgemm_ns"]),
                            "gpu_dequant_ms": number(expert["gpu_dequant_ms"]),
                            "gpu_sgemm_ms": number(expert["gpu_sgemm_ms"])})
        cpu["cpu_sgemm_total_ns"] = sum(row["cpu_sgemm_ns"] for row in experts)
        cpu["cpu_other_ns"] = cpu["cpu_wall_ns"] - sum(cpu[k] for k in CPU_PARTS) - cpu["cpu_sgemm_total_ns"]
        expect(cpu["cpu_other_ns"] >= 0 and cpu["cpu_wall_ns"] > 0, "CPU partitions overlap or empty wall")
        if outer:
            cpu["cpu_outer_remainder_ns"] = round(outer[step]*1_000_000) - cpu["cpu_wall_ns"] - cpu["cpu_collect_ns"]
        gpu["gpu_dequant_total_ms"] = math.fsum(row["gpu_dequant_ms"] for row in experts)
        gpu["gpu_sgemm_total_ms"] = math.fsum(row["gpu_sgemm_ms"] for row in experts)
        gpu["gpu_unclassified_ms"] = gpu["gpu_span_ms"] - math.fsum(
            gpu[k] for k in (*GPU_PARTS, "gpu_dequant_total_ms", "gpu_sgemm_total_ms"))
        operations.append({"step": step, "cpu_ns": cpu, "gpu_ms": gpu, "pool": pool, "experts": experts})
    return {"init_ns": integer(meta["init_ns"]), "cleanup_ns": integer(meta["cleanup_ns"]),
            "host_state_bytes": integer(meta["host_state_bytes"]),
            "output_ns": integer(footer["output_ns"]), "operations": operations}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("verify", "fixed", "rotate"))
    parser.add_argument("instrumentation", choices=("off", "on"))
    parser.add_argument("stdout", type=Path)
    parser.add_argument("stderr", type=Path)
    args = parser.parse_args()
    try:
        outer = read_bench(args.stdout, args.mode)
        result = {"mode": args.mode, "outer_ms": outer, "profile": read_profile(
            args.stderr, args.mode, args.instrumentation == "on", outer)}
        if outer:
            result["outer_warm"] = {"n": len(outer[5:]), "median_ms": statistics.median(outer[5:]),
                                    "min_ms": min(outer[5:]), "max_ms": max(outer[5:]),
                                    "mean_ms": statistics.mean(outer[5:]), "stdev_ms": statistics.stdev(outer[5:])}
        print(json.dumps(result, allow_nan=False, indent=2))
    except (KeyError, OSError, ValueError) as error:
        parser.exit(1, f"HOLD: {error}\n")


if __name__ == "__main__":
    main()
