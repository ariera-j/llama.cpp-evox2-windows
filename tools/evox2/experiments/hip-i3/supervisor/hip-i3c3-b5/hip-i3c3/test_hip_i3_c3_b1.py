"""C3-B-1 native-contract mocks. No Windows process or SSH operation is performed."""
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from audit_hip_i3_c3 import recovery_status, replay
from hip_i3_b1_interface import driver_config, event_prefix
from hip_i3_c3_contract import COMMON_RAW, DEADLINES, HERE, LIMITS, WINDOWS_AUDIT_FILES, capsule
from hip_i3_c3_windows import audit_synthetic_events, compare_snapshots, validate_snapshot
from hip_i3_contract import GIB, raw_manifest, sha, write_json
from hip_i3_process_audit import CENSUS_VERSION, census_entry
from pathlib import PureWindowsPath
from hip_i3_state import MONITOR_KEYS
from hip_i3_supervisor import Gate, Run
from test_hip_i3_c3 import ADLX, CHILD, ID, RAM, STAMP, approval, event_batch, event_xml, native_census

OWNER = [110, CHILD[1]]
WRAPPER = [109, CHILD[1] - 1]
AUDIT = {"pre": [112, CHILD[1] + 1], "post": [113, CHILD[1] + 2], "events": [114, CHILD[1] + 3]}


def snapshot(role):
    return {
        "Memory": {"Available": 30 * GIB, "Commit": 8 * GIB, "CommitLimit": 128 * GIB},
        "Startup": {"LastBootUpTimeUtc": STAMP, "UptimeSource": "GetTickCount64",
                    "UptimeSeconds": 100 if role == "pre" else 140},
        "PMode": {"Mode": "Performance", "ProbeSucceeded": True, "MethodId": 2},
        "EventCursors": {"System": {"Oldest": 1, "Latest": 10}, "Application": {"Oldest": 1, "Latest": 20}},
        "Conflicts": [], "Metrics": [],
        "C3Audit": native_census(role, WRAPPER, OWNER, AUDIT[role]),
    }


def checked_snapshot(role, row=None):
    return validate_snapshot(snapshot(role) if row is None else row, ID, role, OWNER, AUDIT[role], wrapper=WRAPPER)


def write_lines(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def synthetic_windows_mock(directory):
    """Use a virtual clock and simulated Windows audit files to exercise the native replay contract."""
    approved = approval(offline=False)
    digest = "c" * 64
    ledger = []

    def emit(tick, kind, **fields):
        ledger.append(dict(ticks_ms=tick, kind=kind, **fields))

    def process(role, ident, tick):
        emit(tick, "process_requested", role=role)
        emit(tick, "process_held", role=role, identity=ident)

    closed = {}

    def exit_(role, ident, tick):
        row = dict(identity=ident, code=0, handle_closed=True, identity_confirmed=True)
        closed[role] = row
        emit(tick, "process_exit", role=role, **row)

    cfg = driver_config(LIMITS, OWNER)
    write_json(directory / "driver-config.json", cfg)
    emit(900, "run_open")
    emit(901, "named_events", present=True, session=0, results=dict.fromkeys(("start", "stop", "heartbeat"), 0))
    process("pre", AUDIT["pre"], 902)
    exit_("pre", AUDIT["pre"], 999)
    gate = Gate(approved, emit)
    gate.boot_deadline = 6000
    emit(1000, "supervisor", run_id=ID, scope=approved["scope"], profile=approved["profile"],
         approval_sha256=digest, supervisor=OWNER, prefix=event_prefix(ID), first_lease_deadline_ms=6000)
    emit(1000, "config", sha256=sha(directory / "driver-config.json"))
    for tick in range(1000, 31001, 250):
        if tick % 1000 == 0:
            emit(tick, "challenge", nonce=f"{tick:032x}", deadline_ms=tick + 5000)
            gate.renew(tick, tick + 5000)
        values = {"ram": RAM}
        if (tick - 1000) % 2000 == 0:
            values |= {"monitor": dict.fromkeys(MONITOR_KEYS["monitor"], 0), "adlx": ADLX}
        for name, data in values.items():
            gate.observed(tick, dict(source=name, values=data, proof={}, capture_lo_ms=tick,
                                     capture_hi_ms=tick, received_ms=tick))
        if tick == 1000:
            gate.reserve(tick)
            process("child", CHILD, tick)
            gate.hold(tick, CHILD)
            gate.permit(tick, CHILD, CHILD, lambda _: None)
        else:
            gate.heartbeat(tick, lambda _: None)
    exit_("child", CHILD, 31001)
    gate.exit(31001, 0, CHILD)
    for role, t in (("post", 31100), ("events", 31200)):
        process(role, AUDIT[role], t)
        exit_(role, AUDIT[role], t + 1)
    emit(31201, "synthetic_event_audit", cursors={"system": 10, "application": 20})
    emit(31300, "named_events", present=False, session=0, results=dict.fromkeys(("start", "stop", "heartbeat"), 2))
    for seq, row in enumerate(ledger, 1):
        row["seq"] = seq
    write_lines(directory / "supervisor.jsonl", ledger)
    write_json(directory / "provenance.json", dict(profile=approved["profile"], run_id=ID, source=approved["source"],
               pins=approved["pins"], approval_sha256=digest, binding=None, session=0,
               census_version=CENSUS_VERSION, approval_schema=approved["schema"], supervisor=OWNER, wrapper=WRAPPER))
    write_json(directory / "lifecycle.json", dict(processes=closed, pending=[], worker_pending=[],
               forced=[], unconfirmed=False, candidate_complete=True))
    driver = [
        dict(kind="limits", process=CHILD[0], ticks_ms=1000, config=cfg),
        dict(kind="driver_ready", pid=CHILD[0], process_start_100ns=CHILD[1], ticks_ms=1000),
        *(dict(kind="heartbeat_consumed", ticks_ms=tick) for tick in range(1000, 31001, 250)),
        dict(kind="driver_end", ticks_ms=31000, exit_code=0),
    ]
    write_lines(directory / "driver.jsonl", [dict(row, schema=1, seq=seq) for seq, row in enumerate(driver, 1)])
    write_json(directory / "pre.stdout.log", snapshot("pre"))
    write_json(directory / "post.stdout.log", snapshot("post"))
    write_lines(directory / "events.jsonl", [event_batch()])
    (directory / "child.stdout.log").write_bytes(b"fixture start\n")
    for name in COMMON_RAW | WINDOWS_AUDIT_FILES:
        path = directory / name
        if not path.exists():
            path.touch()
    return approved, digest, ledger


class WindowsAuditTests(unittest.TestCase):
    def test_medium1_windows_synthetic_gate_runs_audits_without_live_monitors(self):
        run = Run.__new__(Run)
        run.live, run.session, run.exit_tick = False, 0, 42000
        run.pre_audit = checked_snapshot("pre")
        run.snapshot = Mock(return_value=checked_snapshot("post"))
        run.launch, run.wait_audit, run.emit = Mock(), Mock(return_value={"system": 10, "application": 20}), Mock()
        run.directory, run.owner, run.approval = Path("."), OWNER, {"run_id": ID}
        with patch("hip_i3_supervisor.event_command", return_value=["fixed", "-Once"]) as command:
            run.postflight()
        run.snapshot.assert_called_once_with("post")
        command.assert_called_once_with(Path("."), OWNER, run.pre_audit["cursors"], ID, once=True)
        run.launch.assert_called_once_with("events", ["fixed", "-Once"])
        run.wait_audit.assert_called_once()
        self.assertEqual(run.emit.call_args.args[1], "synthetic_event_audit")

    def test_medium1_full_windows_synthetic_replay_requires_raw_audits(self):
        with tempfile.TemporaryDirectory() as path:
            root = Path(path)
            approved, digest, ledger = synthetic_windows_mock(root)
            required = COMMON_RAW | WINDOWS_AUDIT_FILES
            result = replay(root, approved, digest, raw_manifest(root, required))
            self.assertEqual(result["status"], "SYNTHETIC_PERIODIC_PASS", result)
            self.assertEqual(result["windows_safety_audit"], "verified")
            self.assertEqual(result["monitor_source"], "synthetic")
            self.assertEqual(result["pid_gpu"], "unverified")
            missing = root / "pre.stderr.log"
            missing.unlink()
            result = replay(root, approved, digest, raw_manifest(root, required - {missing.name}))
            self.assertEqual(result["status"], "FAIL", result)
            missing.touch()
            for bad in (ledger[:-1], ledger[:-1] + [ledger[-1] | {"session": 1}],
                        ledger[:-1] + [ledger[-1] | {"results": dict(start=2, stop=5, heartbeat=2)}]):
                write_lines(root / "supervisor.jsonl", bad)
                result = replay(root, approved, digest, raw_manifest(root, required))
                self.assertEqual(result["status"], "FAIL", result)

    def test_medium1_preflight_native_snapshot_and_probe_precede_leasing(self):
        run = Run.__new__(Run)
        run.live, run.session = False, 0
        run.probe_events, run.snapshot, run.emit = Mock(), Mock(return_value=checked_snapshot("pre")), Mock()
        run.gate = SimpleNamespace(deadlines=DEADLINES)
        run.directory, run.cfg, run.owner = Path("."), {}, OWNER
        run.approval, run.approval_hash, run.prefix = approval(offline=False), "a"*64, event_prefix(ID)
        with patch("hip_i3_supervisor.write_json"), patch("hip_i3_supervisor.sha", return_value="c"*64):
            run.preflight()
        run.probe_events.assert_called_once_with(True)
        run.snapshot.assert_called_once_with("pre")
        self.assertEqual(run.emit.call_args_list[0].args[1], "supervisor")
        run.snapshot.side_effect = ValueError("residual found")
        run.emit.reset_mock()
        with patch("hip_i3_supervisor.write_json"), patch("hip_i3_supervisor.sha"), self.assertRaisesRegex(ValueError, "residual"):
            run.preflight()
        run.emit.assert_not_called()

    def test_medium1_synthetic_events_and_pre_post_fail_closed(self):
        pre, post = checked_snapshot("pre"), checked_snapshot("post")
        compare_snapshots(pre, post)
        self.assertEqual(audit_synthetic_events([event_batch()], pre, post), pre["cursors"])
        for raw in ([event_batch(event_xml())], [], [event_batch(), event_batch()]):
            with self.assertRaises(ValueError):
                audit_synthetic_events(raw, pre, post)
        for change in ({"boot_filetime": post["boot_filetime"] + 1}, {"cursors": {"system":9,"application":20}},
                       {"memory": post["memory"] | {"Commit": 13 * GIB}}):
            with self.assertRaises(ValueError):
                compare_snapshots(pre, post | change)

    def test_medium2_residual_pid_reuse_missing_metadata_and_conflict(self):
        self.assertEqual(checked_snapshot("pre")["wrapper"], WRAPPER)
        for change in ("foreign", "reused", "missing", "conflict", "wrong_wrapper", "unavailable"):
            data = snapshot("post")
            rows = data["C3Audit"]["rows"]
            if change == "foreign":
                row = rows[-1] | {"pid": 2222, "selector": rows[-1]["selector"] | {
                    "entry": "hip_i3_c3_fixture.py", "run_id": "b" * 32}}
                rows.append(row)
                data["C3Audit"]["recheck"].append([row["pid"], row["parent"], row["image"]])
                data["C3Audit"]["counts"] = [len(rows)] * 2
            elif change == "reused":
                rows[1]["creation"] += 1
            elif change == "missing":
                del rows[2]
            elif change == "conflict":
                data["Conflicts"] = [{"Id": 432, "ProcessName": "ninja"}]
            elif change == "wrong_wrapper":
                rows[0]["selector"]["run_id"] = "b"*32
            else:
                data["C3Audit"]["rows"] = None
            with self.subTest(change=change), self.assertRaises(ValueError):
                checked_snapshot("post", data)

    def test_medium2_census_selector_retains_past_staging_candidates(self):
        stage = PureWindowsPath(r"C:\llama-build\automation\hip-i3c3")
        fixed = census_entry(["python.exe", "-I", "-B", str(stage / "hip_i3_supervisor.py"), "--run-id", ID],
                             "python.exe", stage, 1, True)
        past = census_entry(["python.exe", str(stage.with_name("hip-i3c3-old") / "hip_i3_supervisor.py")],
                            "python.exe", stage, 1, True)
        self.assertTrue(fixed["fixed"])
        self.assertEqual(past["entry"], fixed["entry"])
        self.assertFalse(past["fixed"])

    def test_medium3_coverage_final_and_sustained_are_independent(self):
        def point(t, values, used=60*GIB):
            return {"capture_lo_ms": t, "capture_hi_ms": t+10, "values": values, "proof": {"used": used}}

        for source, baseline, healthy, above in (
            ("adlx", {"vram": 300}, {"vram": 428}, {"vram": 429}),
            ("ram", RAM, RAM | {"commit": RAM["commit"] + 128*(1<<20)},
             RAM | {"commit": RAM["commit"] + 128*(1<<20) + 1}),
            ("host", {"shared": 0, "dedicated": 0}, {"shared": 4*GIB, "dedicated": 0},
             {"shared": 4*GIB+1, "dedicated": 0}),
        ):
            with self.subTest(source=source):
                span = [point(t, healthy) for t in range(250, 5751, 250)]
                base = point(0, baseline)
                self.assertTrue(all(recovery_status(source, base, span, 0).values()))
                self.assertEqual(recovery_status(source, base, span[:3], 0),
                                 dict(post_coverage=False, final_recovery=True, sustained_recovery=False))
                self.assertEqual(recovery_status(source, base, span + [point(6000, above)], 0),
                                 dict(post_coverage=True, final_recovery=False, sustained_recovery=False))
                burst = span[:-2] + [point(5500, above), point(5750, healthy)]
                self.assertEqual(recovery_status(source, base, burst, 0),
                                 dict(post_coverage=True, final_recovery=True, sustained_recovery=False))
                self.assertFalse(any(recovery_status(source, base, [], 0).values()))
                with self.assertRaises(KeyError):
                    recovery_status(source, base, [point(100, {})], 0)

    def test_low1_signal_checks_deadline_and_stop_after_identity(self):
        for case in ("expiry", "stop", "freshness", "valid"):
            with self.subTest(case=case):
                run = Run.__new__(Run)
                run.stop_tick = None
                run.approval = approval()
                run.transport = SimpleNamespace(disconnected=threading.Event())
                run.gate = Gate(run.approval, lambda *_a, **_k: None)
                run.gate.phase, run.gate.lease = "ready", 2000
                run.gate.ready_deadline, run.gate.wall = 1500, 9000
                run.gate.samples = dict.fromkeys(MONITOR_KEYS, 900)
                if case == "freshness":
                    run.gate.samples["ram"] = 200
                fake = Mock()
                fake.poll.return_value = None
                run.processes = SimpleNamespace(held={"child": (fake, CHILD)})
                run.active_error = Mock(return_value=None)  # Final monotonic guard remains real.
                run.events = Mock()
                tick = 1000

                def identify(_):
                    nonlocal tick
                    tick = {"expiry": 1500, "freshness": 1200}.get(case, 1100)
                    if case == "stop":
                        run.stop_tick = tick
                    return CHILD

                with patch("hip_i3_supervisor.now_ms", side_effect=lambda: tick), (
                        patch("hip_i3_supervisor.process_identity", side_effect=identify)):
                    if case == "valid":
                        run.guarded("start")
                        run.events.signal.assert_called_once_with("start")
                    else:
                        with self.assertRaisesRegex(ValueError, "after identity"):
                            run.guarded("start")
                        run.events.signal.assert_not_called()

    def test_schema2_and_schema3_cannot_be_mixed_with_native_audit_contract(self):
        for profile in ("synthetic-periodic", "live-host-only", "live-strict"):
            data = approval(profile, offline=False)
            capsule(data, profile, ID)
            with self.assertRaises(ValueError):
                capsule(data | {"schema": 2}, profile, ID)
            with self.assertRaises(ValueError):
                capsule(data | {"schema": 3}, profile, ID)


if __name__ == "__main__":
    unittest.main()
