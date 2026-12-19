#!/usr/bin/env python3
"""Summarize preserved D5C/D5D log directories without contacting EVO-X2."""
import argparse
from collections import Counter
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
from statistics import mean, stdev
from zipfile import ZipFile

ADOPTED_D5C = {
    "d5c3b-64k-p1-on-001", "d5c3b-64k-p1-off-003", "d5c3b-64k-p2-off-002",
    "d5c3b-64k-p2-on-001", "d5c3b-64k-p3-on-001", "d5c3b-64k-p3-off-001",
}

TIMING = r"\s*=\s*([\d.]+) ms /\s*(\d+) tokens"
RATE = r".*?([\d.]+) tokens per second"
GIB = 1024 ** 3
MIB = 1024 ** 2


def read(path):
    return path.read_text(encoding="utf-8-sig", errors="strict")


def seconds(start, end):
    return (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()


def single(pattern, log):
    matches = re.findall(pattern, log, re.MULTILINE)
    if len(matches) > 1:
        raise ValueError(f"Ambiguous final timing: {pattern}")
    return matches[0] if matches else None


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract(path):
    directory = path.parent
    result = json.loads(read(path))
    run = directory.name
    assert result["attempt"] == run
    cli_path = directory / "cli.stderr"
    log = read(cli_path)
    stdout_path = directory / "cli.stdout"
    condition_path = directory / "conditions.json"
    condition = json.loads(read(condition_path))
    mr = result.get("ram_detail") or {}
    monitor = mr.get("Monitor") or {}
    boot = result.get("boot_before") or {}
    before = result.get("wddm_before") or {}
    after = result.get("wddm_after") or {}
    baseline, post = mr.get("Baseline"), mr.get("PostFinal")
    ram_rows = csv_rows(directory / "ram-detail.csv")
    adlx = csv_rows(directory / "adlx-gpu.csv")
    resources = csv_rows(directory / "resources.csv")

    prompt = single(r"prompt eval time" + TIMING + RATE, log)
    gen = single(r"(?<!prompt )\beval time" + TIMING + RATE, log)
    total = single(r"\btotal time" + TIMING, log)
    draft = single(r"draft acceptance = [\d.]+\s+\(\s*(\d+) accepted /\s*(\d+) generated\)", log)
    # LLAMA_TRACE emits the first decision as INFO. The DEBUG summary is the same step.
    decisions = re.findall(r"\bI slot .*?accepted\s+(\d+)/\s*(\d+) draft tokens( \(restore checkpoint\))?\s*$", log, re.M)
    restore = sum(bool(marker) for _, _, marker in decisions)
    patterns = Counter(f"{accepted}/{proposed}" for accepted, proposed, _ in decisions)
    if draft and decisions and restore == 0:
        assert (sum(int(a) for a, _, _ in decisions), sum(int(n) for _, n, _ in decisions)) == tuple(map(int, draft))

    metrics = result.get("cli_metrics") or {}
    if prompt and gen:
        assert all(metrics[key] == val for key, val in {
            "PromptEvalMilliseconds": float(prompt[0]), "PromptTokens": int(prompt[1]),
            "PromptTokensPerSecond": float(prompt[2]), "GenerationEvalMilliseconds": float(gen[0]),
            "GeneratedTokens": int(gen[1]), "GenerationTokensPerSecond": float(gen[2]),
        }.items()), run
        assert abs(float(prompt[0]) + float(gen[0]) - float(total[0])) <= 0.011, run
    if draft:
        assert (metrics["DraftAccepted"], metrics["DraftGenerated"]) == tuple(map(int, draft)), run
    timings = {
        "prompt_ms": float(prompt[0]), "prompt_tokens": int(prompt[1]), "pp": float(prompt[2]),
        "tg_ms": float(gen[0]), "generated": int(gen[1]), "tg": float(gen[2]),
        "total_eval_ms": float(total[0]),
    } if prompt and gen else {}
    is_d5d = run.startswith("d5db-")
    adopted = run in ADOPTED_D5C or is_d5d
    if adopted:
        assert result["status"] == "OPERATOR_REVIEW_REQUIRED" and result["child_exit"] == 0
        assert result["released"] and result["job_query_ok"] and not result["residual_pids"] and not result["stop_reason"]
        assert boot == result["boot_after"] and before["instance_name"] == after["instance_name"]
        assert result["pmode_after"]["Mode"] == "Performance"
        assert mr["Status"] == "Complete" and len(ram_rows) == mr["Samples"]
        assert len(adlx) == result["adlx_samples"] and resources
        assert timings["prompt_tokens"] == (52 if "-short-" in run else 61789)
        assert timings["generated"] == (96 if "-short-" in run else 512)
    return {
        "run": run, "included": adopted, "case": result["case"],
        "build": "w73/b12709" if "\\w73\\" in condition["executable"] else "w72/b12708",
        "executable": condition["executable"], "argument_line": condition["argument_line"],
        "environment": condition["environment"],
        "started_utc": result.get("started_utc"), "finished_utc": result.get("finished_utc"),
        "wall_s": seconds(result["started_utc"], result["finished_utc"]),
        "owner_span_definition": "finished_utc - started_utc (setup, child and post-run collection)",
        "boot": boot.get("boot_record_id"), "boot_start_utc": boot.get("boot_start_time_utc"),
        "luid": before.get("luid"), "phys": before.get("phys"), "status": result["status"],
        "event_before": result.get("event_observed_before"), "event_after": result.get("event_observed_after"),
        "exit": result.get("child_exit"), "stop": result.get("stop_reason"),
        "residual_pids": result.get("residual_pids"), "job_query_ok": result.get("job_query_ok"),
        "system_recovery": mr.get("SystemRecovery"), "gpu_recovery": mr.get("GpuRecovery"),
        "ram_post_minus_pre_mib": (int(post["UsedRAMBytes"]) - int(baseline["UsedRAMBytes"])) / MIB if baseline and post else None,
        "ram_min_available_gib": min((int(r["AvailableRAMBytes"]) / GIB for r in ram_rows if r["Phase"] == "Running" and r["AvailableRAMBytes"]), default=None),
        "wddm_delta_mib": {k: (after[k] - before[k]) / MIB for k in ("dedicated_bytes", "shared_bytes") if before.get(k) is not None and after.get(k) is not None},
        "ram_rows": len(ram_rows), "ram_native_missing": mr.get("NativeMissing"), "ram_process_failures": monitor.get("ProcessFailures"),
        "adlx_rows": len(adlx), "adlx_nonzero_result": sum(row["adlx_result"] != "0" for row in adlx),
        "resource_rows": len(resources),
        "resource_gpu_process_counters_available_rows": sum(row["GpuProcessCountersAvailable"] == "True" for row in resources),
        "monitor_stderr_bytes": {name: (directory / name).stat().st_size for name in ("adlx.stderr", "resource.stderr", "ram-monitor.stderr.log")},
        "target_context": metrics.get("ActualContext"), "draft_context": metrics.get("DraftActualContext"),
        "offload": re.findall(r"load_tensors: offloaded (\d+/\d+) layers to GPU", log),
        "gpu_model_mib": list(map(float, re.findall(r"load_tensors:\s+ROCm0 model buffer size =\s+([\d.]+) MiB", log))),
        "draft_accepted": int(draft[0]) if draft else None, "draft_proposed": int(draft[1]) if draft else None,
        "trace_decisions": dict(sorted(patterns.items())), "trace_checkpoint_restore": restore,
        "warnings": [line for line in log.splitlines() if "does not match expectation" in line],
        "timing_excerpt": [line for line in log.splitlines() if "slot print_timing:" in line and any(k in line for k in ("eval time =", "total time =", "draft acceptance ="))],
        "result_sha256": digest(path), "cli_stderr_sha256": digest(cli_path), "cli_stdout_sha256": digest(stdout_path),
        "conditions_sha256": digest(condition_path),
    } | timings


def distribution(values):
    average = mean(values)
    return {"mean": average, "sample_sd": stdev(values), "cv_percent": 100 * stdev(values) / average,
            "min": min(values), "max": max(values), "span": max(values) - min(values)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, help="Directory of copied ZIPs and extracted runs")
    parser.add_argument("output", type=Path)
    opts = parser.parse_args()
    runs = sorted((extract(path) for path in opts.inputs.glob("d5*/**/result.json")), key=lambda row: row["started_utc"])
    assert len(runs) == 19 and len({row["run"] for row in runs}) == 19
    selected = [row for row in runs if row["included"]]
    assert len(selected) == 13
    series = {}
    for mode in ("0", "1"):
        subset = [row for row in selected if row["run"] in ADOPTED_D5C and row["environment"]["GGML_HIP_FAST_PP_MMQ"] == mode]
        assert len(subset) == 3
        series[mode] = {metric: distribution([row[metric] for row in subset]) for metric in ("pp", "tg")}
        accepted, proposed = (sum(row[key] for row in subset) for key in ("draft_accepted", "draft_proposed"))
        series[mode].update(draft_accepted=accepted, draft_proposed=proposed, acceptance_percent=100*accepted/proposed)
    changes = {}
    long_runs = {row["run"]: row for row in selected if row["run"].startswith("d5db-64k-")}
    off = long_runs["d5db-64k-off-001"]
    for mode in ("dense", "qsa"):
        row = long_runs[f"d5db-64k-{mode}-001"]
        pp_overhead = row["prompt_ms"] - off["prompt_ms"]
        # CLI counts n_decoded, including the first sampled token. Eval rate uses n_decoded - 1.
        per_step_saving = (off["tg_ms"] - row["tg_ms"]) / (off["generated"] - 1)
        break_even = pp_overhead / per_step_saving + 1
        changes[mode] = {"pp_percent": 100*(row["pp"]/off["pp"]-1), "tg_percent": 100*(row["tg"]/off["tg"]-1),
                         "prompt_overhead_ms": pp_overhead, "tg_saving_ms_per_decode_step": per_step_saving,
                         "approx_generated_tokens_break_even": break_even,
                         "eval_ms_delta": row["total_eval_ms"] - off["total_eval_ms"],
                         "wall_s_delta": row["wall_s"] - off["wall_s"]}
    archives = {}
    for path in sorted(opts.inputs.glob("*.zip")):
        with ZipFile(path) as archive:
            bad = archive.testzip()
            if bad:
                raise ValueError(f"{path}: invalid member {bad}")
            archives[path.name] = {"bytes": path.stat().st_size, "sha256": digest(path), "members": archive.namelist()}
    opts.output.mkdir(parents=True, exist_ok=True)
    details = {"runs": runs, "d5c_mmq": series,
               "d5c_pp_gain_percent": 100*(series["1"]["pp"]["mean"]/series["0"]["pp"]["mean"]-1),
               "d5d_64k_comparison": changes}
    for name, data in (("runs-summary.json", details), ("input-archives.json", archives)):
        (opts.output / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    fields = ("run", "included", "case", "build", "started_utc", "finished_utc", "boot", "luid",
              "prompt_tokens", "generated", "prompt_ms", "tg_ms", "total_eval_ms", "pp", "tg",
              "draft_accepted", "draft_proposed", "wall_s", "exit", "system_recovery", "ram_post_minus_pre_mib")
    with (opts.output / "runs-summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(runs)


if __name__ == "__main__":
    main()
