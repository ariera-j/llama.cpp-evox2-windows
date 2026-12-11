"""Reconcile a completed R3 formal run with the saved raw Windows evidence."""

from collections import Counter
from pathlib import Path
import csv
import hashlib
import importlib.util
import json
import math
import statistics
import sys

root, idx, pp_path = Path(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3])
tag = f"pp{idx}"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def obj(path):
    return json.loads(path.read_bytes())


def frames(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line.strip()]


fixture = obj(root / f"fixture{idx}.json")
run = fixture["run_id"]
src = root / "private" / fixture["fixture"]
conn = src / (run + ".connection")
worker = src / run / "worker" / run
records = {x["rel"].replace("\\", "/"): x for x in frames(root / f"{tag}-windows-files.jsonl")}
files = {p.relative_to(src).as_posix(): p for p in src.rglob("*") if p.is_file()}
assert files.keys() == records.keys()
for rel, path in files.items():
    assert sha(path) == records[rel]["sha256"].lower() and path.stat().st_size == records[rel]["bytes"], rel
for name, digest in fixture["sha256"].items():
    assert sha(src / name) == digest

controller = obj(root / f"{tag}-run.raw.stdout")
recover = frames(root / f"{tag}-recover.raw.jsonl")
assert len(recover) == 2 and recover[0] == recover[1] and recover[0]["state"] == "pass"
assert controller["state"] == "pass" and controller["terminal_commit_point"] == "terminal_confirmation_publish"
assert not any(v["exists"] for v in controller["locks"].values())
assert not any(v["exists"] for v in recover[0]["locks"].values())
sup = controller["r1_outcome"]
assert sup["post_clean"] and sup["process_released"] and sup["recovery_points"] == 3
assert sup["internal_census_verified"] and not sup["external_control_lost"] and sup["audit_failure_class"] is None
lease = controller["external_lease"]
assert not lease["expired"] and not lease["revoked"] and lease["rejected_count"] == 0
producers = controller["producers"]
assert all(p["released"] and p["exit"] == 0 and not p["forced"] and not p["output_error"] for p in producers)
assert {p["name"] for p in producers if p.get("shutdown_audit_ok")} >= {"gpu-host", "pmode"}
assert all(p.get("qpc_diagnostics", {}).get("dropped", 0) == 0 and
           p.get("qpc_diagnostics", {}).get("rejected", 0) == 0 and
           not p.get("qpc_diagnostics", {}).get("truncated", False) for p in producers)
terminal = obj(conn / "terminal-confirmation.json")
assert terminal == controller["terminal_confirmation"]
assert terminal["candidate"]["sha256"] == sha(conn / "outcome.candidate.json")
assert terminal["state"] == "pass"
census = obj(src / run / "census-audit.json")
assert census["verified"] and census["toctou_guard_verified"]
assert len(census["verified_modules"]["h3n"]) == 11 and len(census["verified_modules"]["external"]) == 5
assert census["sidecar_sha256"] == sup["census_sha256"] == sha(worker / "module-census.json")

assert sha(pp_path) == "1343a71c97c0997ca3615c1a0d5e3fc58284852d02848a08d4063e4eee0eb565"
spec = importlib.util.spec_from_file_location("pp", pp_path)
pp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pp)
cap = obj(src / "capsule.json")
result = pp.audit(cap["plan"], worker)
assert result["status"] == "PASS" and result["process_index"] == idx and result["run_id"] == run
numeric = result["numeric"]
assert (numeric["compared"], numeric["finite_checked"], numeric["mismatch"], numeric["nonfinite"]) == (1546, 26214400, 0, 0)
assert numeric["max_bound_fraction"] <= 1 and numeric["output_hash"] == "1cf617311d189595"
assert (result["weights_hash"], result["activation_hash"]) == (cap["weights_hash"], cap["activation_hash"])
with (worker / "ops.csv").open() as fh:
    ops = list(csv.DictReader(fh))
assert Counter(x["phase"] for x in ops) == {"cold": 1, "warmup": 5, "steady": 20}
times = {phase: [float(x["wall_ms"]) for x in ops if x["phase"] == phase]
         for phase in ("cold", "warmup", "steady")}
replay = result["timing"]["validation_replay_ms"]
assert math.isfinite(replay) and replay > 0

journal = frames(src / run / "journal.jsonl")
observer = frames(src / run / "observer.raw.jsonl")
exit_row = next(x for x in journal if x["event"] == "worker_exit")
assert exit_row["code"] == 0 and exit_row["process_wall_ms"] < 60000
recovery = [x["tick"] - exit_row["tick"] for x in journal if x["event"] == "recovery" and x["passed"]]
assert len(recovery) == 3
events = [x for x in journal if x["event"] == "event_classification"]
assert events and all(not x["rows"] and not any(x["counts"].values()) for x in events)
assert not any(x["event"] in {"stop_latch", "stop_requested"} for x in journal)
cursor = events[-1]["cursors"]
latest = obj(root / f"{tag}-after.json")
assert (latest["system"], latest["application"], latest["boot"]) == (cursor["System"], cursor["Application"], 74315)
ram = [x for x in observer if x["kind"] == "ram"]
gpu = [x for x in observer if x["kind"] == "gpu"]
memory = [x for x in journal if x["event"] == "process_memory" and x["role"] == "worker"]
host = [c for x in frames(conn / "gpu-host.stdout") for c in x.get("counters", [])
        if "luid_0x00000000_0x0000d880_phys_0" in c["path"].lower()]
steady = times["steady"]
q1, _, q3 = statistics.quantiles(steady, n=4, method="inclusive")
median = statistics.median(steady)
sd = statistics.stdev(steady)
mean = statistics.mean(steady)
summary = dict(
    formal_pass=True, run_id=run, n=20, steady_ms=steady, cold_ms=times["cold"][0],
    warmup_ms=times["warmup"], replay_ms=replay, median_ms=median, min_ms=min(steady), max_ms=max(steady),
    q1_ms=q1, q3_ms=q3, iqr_ms=q3-q1, mean_ms=mean, sample_sd_ms=sd, cv_pct=100*sd/mean,
    gflop_s_at_median=33554.432/median, routed_slots_s_at_median=10240000/median,
    output_hash=numeric["output_hash"], numerical=numeric, timer_summary=result["timing"],
    worker_ms=exit_row["process_wall_ms"], recovery_ms_from_exit=recovery,
    confirmation_ms_from_exit=terminal["publish_end_tick"]-exit_row["tick"], lease_seq=lease["last_seq"],
    event_cursors=cursor, samples=dict(Counter(x["kind"] for x in observer)), original_files=len(files),
    commit_growth_B=max(x["commit"] for x in ram)-ram[0]["commit"],
    max_commit_B=max(x["commit"] for x in ram),
    min_commit_headroom_B=min(x["limit"]-x["commit"] for x in ram),
    min_available_ram_B=min(x["available"] for x in ram),
    max_used_ram_B=latest["memory"]["Total"]-min(x["available"] for x in ram),
    worker_ws_B=max(x["working_set"] for x in memory), worker_private_B=max(x["private"] for x in memory),
    gpu_dedicated_B=max(c["value"] for c in host if c["path"].endswith("Dedicated Usage")),
    gpu_shared_B=max(c["value"] for c in host if c["path"].endswith("Shared Usage")),
    probe_max_local_B=max(g["usage"] for g in gpu), probe_min_hip_free_B=min(g["hip_free"] for g in gpu),
)
print(json.dumps(summary, indent=2))
