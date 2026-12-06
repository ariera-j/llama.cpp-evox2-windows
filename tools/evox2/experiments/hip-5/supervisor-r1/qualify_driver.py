"""Drive the harmless child through the production loop using synthetic local observations."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

from run_pp import ROOT, digest, exclusive_json, tick


def synthetic(capture):
    gib = 2**30
    return [
        dict(kind="lease", capture=capture),
        dict(kind="ram", capture=capture, available=20 * gib, commit=9 * gib, limit=32 * gib),
        dict(kind="gpu", capture=capture, budget=10 * gib, usage=gib, hip_free=8 * gib,
             dedicated=gib, shared=gib, **BINDING),
        dict(kind="events", capture=capture, channels={key: dict(before=1, after=1, oldest=1, count=0,
                                                               records=[], status="ok") for key in CURSORS}),
        dict(kind="presence", capture=capture, competitors=[], named_events=[]),
    ]


BINDING = dict(boot="synthetic-boot", adapter="synthetic-adapter", segment="local", pmode="Performance")
CURSORS = {"System": 1, "Application": 1}


def exercise(root, run_id, disconnect):
    capsule = root / (run_id + ".capsule.json")
    payload = dict(qualification="harmless-cpu-v1", worker_sha256=digest(ROOT / "qualification_worker.py"),
                   run_id=run_id, process_index=1, delay_ms=5000 if disconnect else 100,
                   plan={"plan": {"memory": dict(device_required=2**30, host_required=2**30,
                                                arena=2**29, device_runtime_reserve=128,
                                                pool_reserve=64, blas_reserve=256)}},
                   binding=BINDING, event_cursors=CURSORS, wall_ms=15000)
    exclusive_json(capsule, payload)
    with subprocess.Popen([sys.executable, "-B", str(ROOT / "run_pp.py"), "qualify", str(root),
                           str(capsule), "--approval-sha256", digest(capsule)],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as owner:
        deadline = tick() + 18000
        journal = root / run_id / "journal.jsonl"
        sent_start = False
        try:
            while owner.poll() is None and tick() < deadline:
                frames = synthetic(tick())
                # Wait for startup so first sample and lease do not age in the pipe.
                if not journal.exists():
                    time.sleep(0.05)
                    continue
                lines = journal.read_text().splitlines()
                if not sent_start:
                    frames.append({"kind": "start"})
                    sent_start = True
                elif disconnect and any('"event": "worker_bound"' in line for line in lines):
                    owner.stdin.close()
                    break
                elif any('"streak": 3' in line for line in lines):
                    frames.append({"kind": "finish"})
                try:
                    owner.stdin.write("".join(json.dumps(frame) + "\n" for frame in frames))
                    owner.stdin.flush()
                except BrokenPipeError:
                    break
                if frames[-1]["kind"] == "finish":
                    break
                time.sleep(0.25)
            owner.wait(timeout=max(1, (deadline - tick()) / 1000))
        finally:
            if owner.poll() is None:
                owner.kill()
        print(owner.stdout.read(), end="")
        errors = owner.stderr.read()
        if errors:
            print(errors, file=sys.stderr, end="")
    assert not errors and owner.returncode == (1 if disconnect else 0), (errors, owner.returncode)
    result = json.loads((root / run_id / "outcome.json").read_text())
    assert result["process_released"] and result["state"] == ("hold" if disconnect else "pass"), result
    journal_lines = [json.loads(line) for line in journal.read_text().splitlines()]
    if disconnect:
        assert any(row["event"] == "stop_requested" for row in journal_lines)
        assert result["reason"] == "control disconnected", result
    else:
        assert (root / run_id / "worker.stderr").read_text().strip() == "harmless qualification stderr"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    root.mkdir()
    exercise(root, "normal", False)
    exercise(root, "disconnect", True)
    print("PASS actual harmless child, original handle path, streams, controlled disconnect and PID release")


if __name__ == "__main__":
    main()
