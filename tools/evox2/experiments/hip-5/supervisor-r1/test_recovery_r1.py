"""Postflight-only regressions. All monitor evidence is synthetic."""
import argparse
import copy
import csv
from pathlib import Path

from run_pp import apply_frame
from supervisor import GAPS, PHASES
from test_supervisor import GIB, RUN, begin, defender, frames, worker_output


def post():
    gate, journal, context = begin()
    for phase in (*PHASES, "complete"):
        worker_output(gate, f"PP-A0 phase={phase} utc_ms=400", RUN, 400)
    gate.released(500, 0)
    return gate, journal, context


def series(gate, context, first, last):
    for now in range(first, last + 1, 250):
        gate.tick(now)
        frames(gate, context, now)


def ready():
    g, journal, context = post()
    series(g, context, 750, 5750)
    assert g.recovered == 3
    return g, journal, context


def finish(g, context, now):
    try:
        apply_frame(g, {"kind": "finish"}, now, context)
    except ValueError as error:
        assert str(error) == "premature finish", error
        return "finish_rejected"
    return g.finalize(now, True)


CASES = {
    "ram_3_gib": ({"available": 3 * GIB}, "RAM floor"),
    "ram_4_gib": ({"available": 4 * GIB}, None),
    "ram_below_16_gib": ({"available": 16 * GIB - 1}, None),
    "commit_shortage": ({"commit": 17 * GIB}, None),
    "gpu_dedicated": ({"dedicated": 2 * GIB}, None),
    "gpu_shared": ({"shared": 2 * GIB}, None),
    "competitor": ({"competitor": [123]}, None),
    "named_event": ({"named": ["Local\\residual"]}, None),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    rows = []

    def record(name, fault, expected, actual):
        row = dict(case=name, injection=fault, expected=expected, actual=actual,
                   status="PASS" if expected == actual else "FAIL")
        rows.append(row)

    for name, (fault, safety) in CASES.items():
        if args.baseline and name not in {"ram_3_gib", "gpu_dedicated", "competitor"}:
            continue
        g, journal, context = ready()
        g.tick(6000)
        if not args.baseline and safety:
            apply_frame(g, dict(g.ram, kind="ram", capture=6000) | fault, 6000, context)
        else:
            frames(g, context, 6000, **fault)
        result = finish(g, context, 6000)
        if not args.baseline:
            assert g.recovered == 0 and g.stop_reason == safety
            assert g.release_tick == 500 and sum(e["event"] == "worker_exit" for e in journal) == 1
            assert not any(e["event"] == "stop_requested" for e in journal)
        record(name, str(fault), "pass" if args.baseline else "finish_rejected", result)

    if not args.baseline:
        for role in ("ram", "gpu"):
            g, _, context = ready()
            frame = dict(getattr(g, role), kind=role, capture=6000)
            frame.update({"available": 15 * GIB} if role == "ram" else {"shared": 2 * GIB})
            apply_frame(g, frame, 6000, context)
            assert g.recovered == 0
            record(f"{role}_without_presence", str(frame), "finish_rejected", finish(g, context, 6000))

        for now, reason in ((6000, "postflight recovery unconfirmed"), (6750, "missing or stale presence")):
            g, _, context = ready()
            for role in ("ram", "gpu"):
                apply_frame(g, dict(getattr(g, role), kind=role, capture=now), now, context)
            result = finish(g, context, now)
            assert g.stop_reason == reason
            record("presence_stale" if now == 6750 else "presence_not_updated",
                   f"RAM/GPU refreshed at {now}; presence remains at 5750", "hold", result)

        g, _, context = post()
        series(g, context, 750, 3250)
        assert g.recovered == 2
        frames(g, context, 3500, competitor=[123])
        series(g, context, 3750, 8500)
        assert g.recovered == 2
        record("reset_and_two_new", "competitor between credits; two subsequent credits",
               "finish_rejected", finish(g, context, 8500))
        series(g, context, 8750, 8750)
        record("three_new", "third independently clean credit after reset", "pass", finish(g, context, 8750))

        g, _, context = ready()
        apply_frame(g, dict(g.ram, kind="ram", capture=6000, available=3 * GIB), 6000, context)
        g.tick(6250)
        try:
            apply_frame(g, dict(g.ram, kind="ram", capture=6250, available=20 * GIB), 6250, context)
        except ValueError as error:
            assert str(error) == "observation window is closed"
        else:
            raise AssertionError("healthy sample reopened a safety HOLD")
        record("safety_latch_persists", "RAM 3 GiB followed by normal values",
               "hold", g.finalize(6250, True))
        assert g.stop_reason == "RAM floor" and g.release_tick == 500

        g, _, context = ready()
        record("healthy_control", "three healthy observations", "pass", finish(g, context, 5750))
        g, journal, context = post()
        frames(g, context, 750, system=defender())
        series(g, context, 1000, 5750)
        record("perf_disturbance", "correlated Defender events plus healthy recovery",
               "perf_disturbance", finish(g, context, 5750))

        g, journal, context = ready()
        frames(g, context, 6000, system=defender()[:1])
        record("unresolved_final_event", "a pending Defender 44 in final cursor range", "hold",
               finish(g, context, 6000))

        g, journal, context = ready()
        apply_frame(g, {"kind": "finish"}, 5750, context)
        assert g.state == "audit"
        evidence = copy.deepcopy(journal)
        try:
            apply_frame(g, dict(g.ram, kind="ram", capture=6000, available=3 * GIB), 6000, context)
        except ValueError as error:
            assert str(error) == "observation window is closed"
        else:
            raise AssertionError("post-close evidence accepted")
        result = g.finalize(5750 + GAPS["ram"] + 30000, True)
        assert journal == evidence, "closed recovery evidence changed"
        record("closed_before_audit", "fresh snapshot closes; late evidence rejected and audit outlasts window",
               "pass", result)

        g, journal, context = post()
        for role in ("ram", "gpu"):
            apply_frame(g, dict(getattr(g, role), kind=role, capture=1000), 1000, context)
        g.tick(1500)
        record("presence_missing", "no post-exit presence; RAM sample still fresh", "missing or stale presence",
               g.stop_reason)

        g, journal, context = ready()
        for now in range(6000, 10251, 250):
            for role in ("ram", "gpu"):
                apply_frame(g, dict(getattr(g, role), kind=role, capture=now), now, context)
            g.recovery(now, dict(capture=now, competitors=[], named_events=[]))
        g.tick(10250)
        record("event_monitor_stale", "last event capture 5750, other feeds remain fresh",
               "missing or stale events", g.stop_reason)

        g, _, context = ready()
        apply_frame(g, dict(g.ram, kind="ram", capture=6000, commit=29 * GIB), 6000, context)
        assert g.stop_reason == "commit floor" and g.release_tick == 500
        record("post_commit_safety_floor", "commit headroom 3 GiB without presence",
               "hold", g.finalize(6000, True))
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("case", "injection", "expected", "actual", "status"))
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print(row["status"], row["case"], row["actual"])
    return int(any(row["status"] == "FAIL" for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
