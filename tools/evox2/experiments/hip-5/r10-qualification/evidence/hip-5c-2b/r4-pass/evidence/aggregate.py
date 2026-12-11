"""Summarize the three passed R3 runs without filtering steady samples."""

import csv
import json
import math
import statistics as st
import sys
from pathlib import Path

work, output = map(Path, sys.argv[1:])
runs = [json.loads((work / f"pp{i}-summary.json").read_bytes()) for i in range(1, 4)]
assert all(r["formal_pass"] and r["n"] == len(r["steady_ms"]) == 20 for r in runs)
assert len({r["run_id"] for r in runs}) == 3


def stats(values):
    q1, median, q3 = st.quantiles(values, n=4, method="inclusive")
    mean, sd = st.mean(values), st.stdev(values)
    return {"n": len(values), "median_ms": median, "min_ms": min(values), "max_ms": max(values),
            "q1_ms": q1, "q3_ms": q3, "iqr_ms": q3-q1, "mean_ms": mean, "sample_sd_ms": sd,
            "cv_pct": 100*sd/mean, "gflop_s_at_median": 33554.432/median,
            "routed_slots_s_at_median": 10240000/median}


medians = [r["median_ms"] for r in runs]
pooled = stats([value for r in runs for value in r["steady_ms"]])
rep = st.median(medians)
within_sd = math.sqrt(sum((r["n"]-1)*r["sample_sd_ms"]**2 for r in runs) / (pooled["n"]-len(runs)))
summary = {
    "method": {"quartiles": "linear interpolation, inclusive (Hyndman–Fan type 7)", "sd": "sample, n-1",
               "cv_pct": "100 × sample SD / mean", "timing_boundary": "input_ready_to_backend_stream_sync_return",
               "throughput": "work_per_op divided by median op wall",
               "representative": "median of the three independent process medians"},
    "runs": runs, "all_steady": pooled,
    "process_medians_ms": medians, "median_spread_ms": max(medians)-min(medians),
    "median_range_ms": [min(medians), max(medians)], "sample_sd_of_process_medians_ms": st.stdev(medians),
    "pooled_within_process_sample_sd_ms": within_sd, "pooled_within_cv_pct": 100*within_sd/pooled["mean_ms"],
    "cold_ms": [r["cold_ms"] for r in runs], "replay_ms": [r["replay_ms"] for r in runs],
    "warmup_medians_by_position_ms": [st.median(samples) for samples in zip(*(r["warmup_ms"] for r in runs))],
    "representative_ms": rep, "representative_gflop_s": 33554.432/rep,
    "representative_routed_slots_s": 10240000/rep,
    "hip_5c_1_single_sample_ms": 46.5488, "difference_vs_hip_5c_1_single_sample_ms": rep-46.5488,
}
(output / "performance.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
with (output / "steady-statistics.csv").open("w", newline="", encoding="utf-8") as target:
    fields = list(pooled)
    writer = csv.writer(target)
    writer.writerow(["group", *fields])
    for row in runs:
        writer.writerow([row["run_id"], *(row[k] for k in fields)])
    writer.writerow(["all", *(pooled[k] for k in fields)])
with (output / "op-times.csv").open("w", newline="", encoding="utf-8") as target:
    writer = csv.writer(target)
    writer.writerow(["run_id", "phase", "phase_index", "wall_ms"])
    for row in runs:
        for phase, values in (("cold", [row["cold_ms"]]), ("warmup", row["warmup_ms"]),
                              ("steady", row["steady_ms"]), ("replay", [row["replay_ms"]])):
            for index, value in enumerate(values, 1):
                writer.writerow([row["run_id"], phase, index, value])
