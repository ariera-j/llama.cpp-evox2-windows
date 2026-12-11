"""Summarize the formal HOLD using the retained, hash-verified evidence."""

import collections
import json
import sys
from pathlib import Path


fixture = Path(sys.argv[1])
run = sys.argv[2]
destination = Path(sys.argv[3])


def read_json(path):
    return json.loads(path.read_bytes())


def read_lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line.strip()]


frames = read_lines(fixture / run / "observer.raw.jsonl")
journal = read_lines(fixture / run / "journal.jsonl")
controller = read_json(fixture / "controller.json")
post = read_json(fixture / "postflight.json")
ram = [frame for frame in frames if frame["kind"] == "ram"]
worker = [item for item in journal if item["event"] == "process_memory" and item["role"] == "worker"]
gpu = [frame for frame in frames if frame["kind"] == "gpu"]
host_frames = read_lines(fixture / (run + ".connection") / "gpu-host.stdout")
host_counters = [counter for frame in host_frames for counter in frame.get("counters", [])
                 if "luid_0x00000000_0x0000d880_phys_0" in counter["path"].lower()]
admission = next(item for item in journal if item["event"] == "admitted")
stop = next(item for item in journal if item["event"] == "stop_latch")
exit_record = next(item for item in journal if item["event"] == "worker_exit")
initial_commit = ram[0]["commit"]
charge = admission["commit_charge"]

result = {
    "decision": controller["state"],
    "reason": controller["reason"],
    "frame_counts": dict(collections.Counter(x["kind"] for x in frames)),
    "initial_commit_bytes": initial_commit,
    "allowed_commit_increase_bytes": charge,
    "commit_trigger_greater_than_bytes": initial_commit + charge,
    "accepted_max_commit_bytes": max(x["commit"] for x in ram),
    "accepted_min_commit_headroom_bytes": min(x["limit"] - x["commit"] for x in ram),
    "triggering_sample_commit_bytes": None,
    "postflight_system_peak_commit_bytes": post["memory"]["CommitPeak"],
    "minimum_available_ram_bytes": min(x["available"] for x in ram),
    "maximum_used_ram_bytes": post["memory"]["Total"] - min(x["available"] for x in ram),
    "maximum_worker_working_set_bytes": max(x["working_set"] for x in worker),
    "maximum_worker_private_bytes": max(x["private"] for x in worker),
    "maximum_host_dedicated_bytes": max(x["value"] for x in host_counters if x["path"].endswith("Dedicated Usage")),
    "maximum_host_shared_bytes": max(x["value"] for x in host_counters if x["path"].endswith("Shared Usage")),
    "probe_maximum_local_usage_bytes": max(x["usage"] for x in gpu),
    "probe_minimum_hip_free_bytes": min(x["hip_free"] for x in gpu),
    "stop": stop,
    "worker_exit": exit_record,
    "event_observations": [item for item in journal if item["event"] == "event_classification"],
    "postflight_cursors": {key: post[key] for key in ("system", "application")},
    "controller_r1_outcome": controller["r1_outcome"],
    "controller_locks": controller["locks"],
    "lease": {key: controller["external_lease"][key]
              for key in ("expired", "revoked", "rejected_count", "last_seq")},
    "performance_adopted": False,
    "accepted_steady_samples": 0,
}
destination.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
