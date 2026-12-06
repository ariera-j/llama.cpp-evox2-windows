"""Synthetic replay and fault injection. No Windows, GPU or memory stress."""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from events import EventAudit, CHANNELS
from run_pp import OwnedProcess, apply_frame, approved, digest, pin_check, pp, reserve, worker_output
from supervisor import Gate, Identity, GIB, RAM_FLOOR, PHASES, require

BINDING = dict(boot="boot-1", adapter="LUID:gfx1151:bdf", segment="local", pmode="Performance")
MEMORY = dict(device_required=GIB, host_required=GIB, arena=GIB // 2, device_runtime_reserve=128,
              pool_reserve=64, blas_reserve=256)
IDENTITY = Identity(42, 12345, 77)
CURSORS = dict.fromkeys(CHANNELS, 100)
RESULTS = []
RUN = {"run_id": "case", "process_index": 1}


def gate():
    log = []
    return Gate(MEMORY, BINDING, CURSORS, IDENTITY.ppid, 15000,
                lambda event, **fields: log.append(dict(event=event, **fields))), log


def delta(cursors, system=(), application=()):
    data = {}
    for channel, rows in zip(CHANNELS, (system, application)):
        before = cursors[channel]
        rows = [dict(row, channel=channel, record=before + n) for n, row in enumerate(rows, 1)]
        data[channel] = dict(before=before, after=before + len(rows), oldest=10,
                             count=len(rows), records=rows, status="ok")
    return data


def event(code, msg, provider="Microsoft-Windows-WindowsUpdateClient", **fields):
    return dict(id=code, provider=provider, level=4, utc_ms=100 + code, message=msg, package="",
                version="", correlation="") | fields


def defender():
    return [event(code, "Microsoft Defender KB2267602", package="KB2267602", version="1.2.3",
                  correlation="activity-01", utc_ms=i + 100) for i, code in enumerate((44, 43, 19))]


def frames(g, context, now, available=20 * GIB, commit=9 * GIB, budget=10 * GIB, usage=GIB,
           hip_free=8 * GIB, competitor=None, named=None, system=(), application=(), **gpu_changes):
    apply_frame(g, dict(kind="ram", capture=now, available=available, commit=commit, limit=32 * GIB), now, context)
    apply_frame(g, dict(kind="gpu", capture=now, budget=budget, usage=usage, hip_free=hip_free,
                        dedicated=GIB, shared=GIB) | BINDING | gpu_changes, now, context)
    apply_frame(g, dict(kind="events", capture=now,
                        channels=delta(g.events.cursors, system, application)), now, context)
    apply_frame(g, dict(kind="presence", capture=now, competitors=competitor or [],
                        named_events=named or []), now, context)


def begin(**kwargs):
    g, journal = gate()
    c = {}
    frames(g, c, 100, **kwargs)
    apply_frame(g, dict(kind="lease", capture=100), 100, c)
    apply_frame(g, dict(kind="start"), 100, c)
    g.bind(IDENTITY, 100)
    worker_output(g, "PP-A0 start run_id=case process_index=1 pid=42 creation_filetime=12345 utc_ms=100", RUN, 100)
    return g, journal, c


def complete(disturb=False, recovered=True, worker_ok=True):
    g, journal, c = begin()
    if disturb:
        frames(g, c, 250, system=defender())
    for phase in (*PHASES, "complete"):
        worker_output(g, f"PP-A0 phase={phase} utc_ms=400", RUN, 400)
    g.released(500, 0)
    for t in range(750, 5751, 250):
        g.tick(t)
        frames(g, c, t, available=20 * GIB if recovered else 5 * GIB)
    if recovered:
        apply_frame(g, dict(kind="finish"), 5750, c)
    return g.finalize(5750, worker_ok), journal


def check(name, expected, action):
    try:
        actual = action()
        passed = actual == expected
    except (ValueError, OSError, KeyError, TypeError) as error:
        actual = str(error)
        passed = actual == expected or (expected.startswith("reject:") and expected[7:] in actual)
    RESULTS.append(dict(case=name, expected=expected, actual=actual, status="PASS" if passed else "FAIL"))


def after_frame(which, **changes):
    g, log, c = begin()
    frames(g, c, 350, **changes)
    if which == "stop":
        return g.stop_reason
    return str(g.stop_tick is None)


def timed(now, **kwargs):
    g, log, _ = begin()
    if now > 1000 and now != 1100:
        c = {}
        for t in range(350, now, 250):
            if kwargs.get("connected", True) and t % 1000 == 350 and now != 5100:
                g.login(t, t)
            frames(g, c, t)
    g.tick(now, **kwargs)
    return g.stop_reason


def event_result(system=(), application=(), change=None, finish=True):
    obj = EventAudit(CURSORS)
    batch = delta(obj.cursors, system, application)
    if change:
        change(batch["System"])
    rows = obj.ingest(batch)
    if finish:
        rows += obj.finish()
    return ",".join(r["class"] for r in rows)


def latch_stable():
    g, log, c = begin()
    frames(g, c, 350, available=RAM_FLOOR - 1)
    g.tick(1350)
    frames(g, c, 1500)
    require(len([x for x in log if x["event"] == "stop_latch"]) == 1, "stop was reset or repeated")
    return g.stop_reason


def local_process():
    with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(4)"]) as child:
        owned = OwnedProcess(child)
        owned.stop()
        child.wait(timeout=3)
        require(child.returncode != 0, "owned process did not stop")
    with subprocess.Popen([sys.executable, "-c", "pass"]) as child:
        owned = OwnedProcess(child)
        require(owned.identity.pid == child.pid and child.wait(timeout=3) == 0, "short exit lost")
    return "owned stop and short exit"


def audit_controls(root, cpu, test_cpu):
    cfg = pp.read_json(Path(__file__).parent / "pp-a0/fixtures.json")["cases"]["small-16-compact"]
    plan = pp.make_plan(cpu, cfg)
    out = root / "offline-schema-control"
    subprocess.run([str(test_cpu.resolve()), "verify", str(out)], check=True)
    path = out / "result.json"
    original = pp.read_json(path)
    for bound, expected in ((0.5, "PASS"), (1.0, "PASS"), (2.0, "reject:bound fraction")):
        data = original | {"numeric": original["numeric"] | {"max_bound_fraction": bound}}
        path.write_text(json.dumps(data))
        check(f"numeric-bound-{bound}", expected, lambda: pp.audit(plan, out)["status"])
    data["status"] = "FAIL"
    data["numeric"]["mismatch"] = 1
    data["numeric"]["first_mismatch"] = data["numeric"]["worst_abs_position"]
    path.write_text(json.dumps(data))
    check("numeric-consistent-fail", "FAIL", lambda: pp.audit(plan, out)["status"])
    cap = {"run_id": "args", "process_index": 1, "plan": plan, "argv": ["wrong"],
           "executable": str(root / "evox2-pp-a0.exe")}
    check("wrong-argv", "reject:argv differs", lambda: approved(cap, root))
    blob = root / "mock.dll"
    blob.write_bytes(b"abc")
    check("runtime-pin-mismatch", "reject:file pin mismatch", lambda: pin_check(blob, 3, "0" * 64))
    check("runtime-pin-ok", "ok", lambda: (pin_check(blob, 3, digest(blob)), "ok")[1])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("cpu", type=Path)
    parser.add_argument("test_cpu", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    check("normal", "pass", lambda: complete()[0])
    check("performance-disturbance", "perf_disturbance", lambda: complete(disturb=True)[0])
    check("failed-recovery", "hold", lambda: complete(recovered=False)[0])
    check("worker-audit-fail", "hold", lambda: complete(worker_ok=False)[0])
    check("floor-equal", "True", lambda: after_frame("equal", available=RAM_FLOOR))
    check("floor-minus-one", "RAM floor", lambda: after_frame("stop", available=RAM_FLOOR - 1))
    check("live-commit-floor", "commit floor", lambda: after_frame("stop", commit=30 * GIB))
    check("live-GPU-budget", "GPU budget exhausted", lambda: after_frame("stop", budget=GIB))
    check("low-pre-RAM", "reject:RAM shortage", lambda: begin(available=15 * GIB))
    check("low-pre-commit", "reject:commit shortage", lambda: begin(commit=17 * GIB))
    check("low-pre-DXGI", "reject:GPU budget shortage", lambda: begin(budget=GIB))
    check("low-pre-HIP", "reject:GPU budget shortage", lambda: begin(hip_free=0))
    check("wrong-binding", "reject:binding mismatch", lambda: begin(adapter="wrong"))
    check("stale-RAM", "missing or stale ram", lambda: timed(1100))
    check("stale-GPU", "reject:stale, future or repeated gpu",
          lambda: begin()[0].sample(4600, "gpu", {"capture": 100}))
    check("monitor-death", "required monitor stopped", lambda: timed(250, monitor_alive=False))
    check("lease-expiry", "lease expired", lambda: timed(5100))
    check("wall-timeout", "wall timeout", lambda: timed(15100))
    check("disconnect", "control disconnected", lambda: timed(250, connected=False))
    check("monitor-gap-after-stop", "RAM floor", latch_stable)
    check("start-while-latched", "reject:duplicate worker launch",
          lambda: apply_frame(begin()[0], {"kind": "start"}, 400, {"start": True}))
    check("wrong-ppid", "reject:owned worker parent mismatch",
          lambda: wrong_parent())
    check("pid-reuse", "reject:worker marker identity mismatch",
          lambda: begin()[0].start_marker(42, 12346, 200))
    check("unavailable-handle", "reject:owned process",
          lambda: missing_handle())
    check("preexisting-worker", "reject:occupancy", lambda: begin(competitor=[42]))
    check("residual-named-event", "reject:occupancy", lambda: begin(named=["Local\\orphan"]))
    check("local-owned-process", "owned stop and short exit", local_process)
    for msg in ("Successfully scheduled Software Protection service for restart at time. Reason: RulesEngine.",
                "Successfully scheduled Software Protection service for re-start at time. Reason: RulesEngine.",
                "ソフトウェア保護サービスの再起動をスケジュールしました。RulesEngine"):
        check(f"spp-{len(RESULTS)}", "allowed_info", lambda: event_result(application=[
              event(16384, msg, "Microsoft-Windows-Security-SPP")]))
    check("spp-16394", "allowed_info", lambda: event_result(application=[
          event(16394, "Offline downlevel migration succeeded.", "Microsoft-Windows-Security-SPP")]))
    for state in ("ON", "OFF"):
        check(f"sc15-{state}", "allowed_info" if state == "ON" else "safety_hold", lambda: event_result(application=[
              event(15, f"Updated Windows Defender status successfully to SECURITY_PRODUCT_STATE_{state}.",
                    "SecurityCenter")]))
    check("defender-paired", ",".join(["perf_disturbance"] * 3), lambda: event_result(system=defender()))
    check("defender-other-KB", ",".join(["safety_hold"] * 4), lambda: event_result(
          system=[defender()[0], event(43, "KB111111"), *defender()[1:]]))
    check("defender-generic-44", ",".join(["safety_hold"] * 3), lambda: event_result(
          system=[event(44, "Windows Update started downloading an update."), *defender()[1:]]))
    check("defender-wrong-version", ",".join(["safety_hold"] * 3), lambda: event_result(
          system=[defender()[0], defender()[1] | {"version": "9.9.9"}, defender()[2]]))
    for name, change in (("cursor-roll", {"oldest": 101}), ("event-count", {"count": 1}),
                         ("read-denied", {"status": "access denied"}), ("cursor-reset", {"after": 99})):
        check(name, "reject:cursor, query, or raw count disagreement",
              lambda: event_result(change=lambda frame: frame.update(change)))
    check("wrong-record-id", "reject:malformed, duplicate or missing event",
          lambda: event_result(system=defender(), change=lambda frame: frame["records"][1].update(record=101)))
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        prior = reserve(root, "first")
        (prior / "outcome.json").write_text('{"state":"hold"}\n')
        check("duplicate-run", "reject:File exists", lambda: reserve(root, "first"))
        check("admission-lock", "reject:File exists", lambda: reserve(root, "second"))
        check("worker-output-conflict", "reject:worker output already exists",
              lambda: output_conflict(root, args.cpu))
        recovered = subprocess.check_output([sys.executable, "-B", str(Path(__file__).with_name("run_pp.py")),
                                             "recover", str(root), "first"], text=True)
        check("reconnect-read-only", "hold", lambda: json.loads(recovered)["state"])
        check("original-hold-preserved", '{"state":"hold"}\n', lambda: (prior / "outcome.json").read_text())
        audit_controls(root, args.cpu, args.test_cpu)
    RESULTS.append(dict(case="historical-Windows-raw-replay", expected="original provider payload",
                        actual="reference implementation available; original event XML not supplied", status="SKIP"))
    with args.output.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, ["case", "expected", "actual", "status"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(RESULTS)
    with args.output.with_name("normal-replay.json").open("w", encoding="utf-8") as f:
        json.dump(complete(disturb=True)[1], f, ensure_ascii=False, indent=2)
    for r in RESULTS:
        print(r["status"], r["case"], repr(r["actual"]))
    return int(any(r["status"] == "FAIL" for r in RESULTS))


def wrong_parent():
    g, _ = gate()
    c = {}
    frames(g, c, 100)
    g.login(100, 100)
    g.admit(100, c["presence"])
    g.bind(Identity(42, 12345, 999), 100)


def missing_handle():
    with subprocess.Popen([sys.executable, "-c", "pass"]) as child:
        owned = OwnedProcess(child)
        child.wait(timeout=3)
        try:
            owned.read_identity()
        except OSError as error:
            raise ValueError("owned process identity unavailable") from error
        return "unexpected identity"


def output_conflict(root, cpu):
    cfg = pp.read_json(Path(__file__).parent / "pp-a0/fixtures.json")["cases"]["small-2-valid"]
    plan = pp.make_plan(cpu, cfg)
    (root / "conflict/worker/conflict").mkdir(parents=True)
    return approved({"plan": plan, "run_id": "conflict", "process_index": 1,
                     "executable": str(root / "evox2-pp-a0.exe")}, root)


if __name__ == "__main__":
    raise SystemExit(main())
