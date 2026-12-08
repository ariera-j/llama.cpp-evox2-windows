"""Exercise the pinned R4 connector with synthetic journal and observer replies."""
import argparse
from collections import deque
import json
from pathlib import Path, PureWindowsPath
import sys
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
REVIEW = HERE.parent / "hip-5b-3b-r10b-r4-20261208" / "verified-review"
CANDIDATE = REVIEW / "candidate-source"
sys.path.insert(0, str(CANDIDATE / "live"))

import connect
from adapters import dll_inventory


CONFIG = json.loads((HERE / "fixtures.json").read_text(encoding="utf-8"))
CURSORS = {"System": 72608, "Application": 47630}
RUNTIME = dll_inventory(
    PureWindowsPath(r"C:\Fixture\h3n"),
    CANDIDATE / "r1/pp-a0/h3n-expected-runtime.tsv",
)


class Observer:
    """Supply replies at the transport boundary without launching a process."""

    pending = 1

    def __init__(self, replies=()):
        self.replies = deque(replies)
        self.polls = 0

    def healthy(self):
        pass

    def response(self, now, timeout):
        self.polls += 1
        return self.replies.popleft() if self.replies else None


def make_reply(snapshot, request_id):
    if snapshot is None:
        return None
    interval = CONFIG["snapshot"] | snapshot
    identity = CONFIG["identity"]
    paths = {name: str(path) for name, path in RUNTIME.items()} | CONFIG["external_modules"]
    for name in snapshot.get("omit", []):
        del paths[name]
    if name := snapshot.get("wrong_path"):
        paths[name] = str(PureWindowsPath(r"C:\Fixture\unapproved") / name)
    frame = {
        "kind": snapshot.get("kind", "modules"),
        "id": request_id,
        "capture": interval["capture"],
        "end": interval["end"],
        "pid": snapshot.get("pid", identity["pid"]),
        "filetime": snapshot.get("filetime", str(identity["filetime"])),
        "paths": list(paths.values()),
    }
    return frame, interval["received"]


def exercise(case):
    identity = CONFIG["identity"]
    initial = [
        {"event": "reserved"},
        {"event": "worker_bound", **identity},
        {"event": "worker_phase", "phase": "validate", "tick": CONFIG["validate"]},
    ]
    if case.get("teardown_known", True):
        initial.append({"event": "worker_phase", "phase": "backend_teardown",
                        "tick": CONFIG["teardown"]})
    replies = [make_reply(snapshot, index) for index, snapshot in enumerate(case["snapshots"], 1)]
    exit_event = {"event": "worker_exit", "tick": CONFIG["exit_tick"]}
    exit_batch = case.get("exit_batch", len(replies))
    if exit_batch == 0:
        journal = deque([initial + [exit_event]])
    else:
        journal = deque([initial, *([[]] * (exit_batch - 1)), [exit_event]])

    recorded = []
    # The fake owner allows exactly the journal batches above, then reports exit.
    owner = SimpleNamespace(
        process=SimpleNamespace(poll=lambda: None if journal else 0),
        healthy=lambda: None,
        send=recorded.append,
        close_input=lambda: None,
    )
    modules = Observer(replies)
    # Skip only the runtime constructor and startup. Use the real poll generator.
    sources = connect.WindowsSources.__new__(connect.WindowsSources)
    sources.active = {"presence": Observer(), "modules": modules, "gpu-host": Observer()}
    sources.runtime = RUNTIME
    sources.required = set(RUNTIME)
    sources.module_snapshot = None
    sources.host_data = None
    sources.probe_data = None
    sources.due = {"events": CONFIG["clock"] + 1}
    with patch.object(connect.r1, "tick", return_value=CONFIG["clock"]), patch.object(
        connect.time, "sleep", return_value=None
    ):
        _, reason = connect.drive_loop(
            owner, sources, HERE, connect.Connection(CURSORS),
            SimpleNamespace(read=journal.popleft), SimpleNamespace(read=lambda: []),
            CONFIG["clock"] + 1, False, None, None, None,
        )
    evidence = [frame for frame in recorded if frame["kind"] == "image_evidence"]
    if not reason and len(evidence) == 1:
        actual = "ACCEPT"
    elif reason and not evidence:
        actual = "HOLD"
    else:
        actual = "UNEXPECTED"
    return {
        "name": case["name"],
        "current": actual,
        "expected_current": case["current"],
        "design": case["design"],
        "design_match": actual == case["design"],
        "reason": reason,
        "module_polls": modules.polls,
        "responses_offered": len(replies),
        "image_evidence": evidence,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-design", action="store_true", help="Fail on current vs design gaps.")
    args = parser.parse_args()
    print(json.dumps({"connector": str(Path(connect.__file__).relative_to(HERE.parent)),
                      "python": sys.version.split()[0], "check_design": args.check_design}))
    results = [exercise(case) for case in CONFIG["cases"]]
    for row in results:
        print(json.dumps(row, sort_keys=True))
    baseline_errors = [
        row["name"]
        for case, row in zip(CONFIG["cases"], results, strict=True)
        if row["current"] != row["expected_current"] or row["reason"] != case.get("reason")
    ]
    design_gaps = [row["name"] for row in results if not row["design_match"]]
    print(json.dumps({"cases": len(results), "baseline_errors": baseline_errors, "design_gaps": design_gaps}))
    return int(bool(baseline_errors or (args.check_design and design_gaps)))


if __name__ == "__main__":
    raise SystemExit(main())
