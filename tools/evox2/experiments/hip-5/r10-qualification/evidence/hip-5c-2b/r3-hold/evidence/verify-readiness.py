"""Check the recorded, read-only observations before a separately approved launch."""

import json
import sys
from pathlib import Path

root, number = Path(sys.argv[1]), int(sys.argv[2])
tag = f"pp{number}"
fixture = json.loads((root / f"fixture{number}.json").read_bytes())
capsule = json.loads((root / fixture["fixture"] / "capsule.json").read_bytes())
cursors = capsule["event_cursors"]
states = [json.loads(line) for line in (root / f"{tag}-ready-series.raw.jsonl").read_bytes().splitlines()]
assert len(states) == 4
for state in states:
    assert state["system"] == cursors["System"] and state["application"] == cursors["Application"]
    assert state["boot"] == 74315 and state["boot_filetime"] == capsule["binding"]["boot"]
    assert not any(state[k] for k in ("conflicts", "pending", "locks", "named_events"))
    assert state["coordinator_stable"] and state["update_service"] == "Stopped"
    assert state["task"]["instances"] == 0 and state["task"]["last_result"] == 0
    assert min(state["memory"]["Available"], state["memory"]["CommitLimit"] - state["memory"]["Commit"]) >= 16 * 2**30

observations = [json.loads(line) for line in (root / f"{tag}-observation.raw.jsonl").read_bytes().splitlines()]
assert next(x["adapter"]["luid_str"] for x in observations if "adapter" in x) == capsule["binding"]["adapter"]
for kind in ("gpu_host", "pmode"):
    data = next(x["data"] for x in observations if x.get("kind") == kind)
    assert data["exit"] == 0 and data["frames"][0]["startup_audit"]["ok"] and data["frames"][-1]["shutdown_audit"]["ok"]
    assert data["frames"][1]["boot"] == capsule["binding"]["boot"]
    if kind == "pmode":
        assert data["frames"][1]["pmode"] == "Performance"
        assert data["frames"][1]["pmode_observation"]["mode"]["MethodId"] == 2
    else:
        host = [c for c in data["frames"][1]["counters"] if capsule["binding"]["adapter"] in c["path"].lower()]
        assert len(host) == 2 and all(c["status"] == 0 for c in host)
print(json.dumps({"boot": states[-1]["boot"], "cursors": cursors,
                  "commit_samples_B": [x["memory"]["Commit"] for x in states],
                  "gpu_counters": host}, indent=2))
