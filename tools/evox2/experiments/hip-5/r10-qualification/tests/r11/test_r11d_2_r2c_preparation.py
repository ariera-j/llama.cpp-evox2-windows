"""Drive the real connector loop and observer health checks across delayed reserve."""
from contextlib import ExitStack
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import test_r11d_2_r2a_plan_b as plan_b
import transport
from run_limits import MemoryLimit

connect, r1 = plan_b.connect, plan_b.r1
CURSORS = plan_b.CURSORS
RUN_ID = "r2c-preparation"


class Clock:
    def __init__(self):
        self.now = 10000
        self.advance = 250

    def tick(self):
        return self.now

    def sleep(self, _seconds):
        self.now += self.advance


def healthy_child(clock, role, read):
    child = transport.Child.__new__(transport.Child)
    child.name = role
    child.process = Mock(_handle=1, pid=123)
    child.process.poll.return_value = None
    child.oneshot = False
    child.failed = Event()
    child.error = None
    child.stderr = Mock()
    child.memory = MemoryLimit(read, role)
    child.filetime = 1
    return child


class PreparationTests(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(ExitStack())
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        self.clock = Clock()
        self.frames = []
        self.ready_at = self.clock.now + 4750
        self.entries = []
        self.polls = []
        self.capture = None
        self.ram_capture = None
        self.owner = Mock()
        self.owner.process.poll.side_effect = lambda: 0 if self.has_start() else None
        self.owner.send.side_effect = self.frames.append
        self.owner.stderr.error = None
        self.owner.stdout_error = None
        self.owner.join.return_value = 1
        self.child = healthy_child(self.clock, "presence", lambda: (10, 20, 30))
        self.child.memory_log = self.root / "observer.memory.jsonl"
        self.sources = SimpleNamespace(children=[self.child], poll=self.poll_sources,
                                       schedule_presence=Mock(), start=Mock(), close=Mock(return_value=[]))
        stack.enter_context(patch.object(r1, "tick", self.clock.tick))
        stack.enter_context(patch.object(transport, "tick", self.clock.tick))
        stack.enter_context(patch.object(connect.time, "sleep", self.clock.sleep))
        stack.enter_context(patch.object(transport, "os", SimpleNamespace(name="nt")))
        self.child.healthy()
        self.baseline = self.child.memory.baseline

    def has_start(self):
        return any(frame["kind"] == "start" for frame in self.frames)

    def read_journal(self):
        if self.clock.now >= self.ready_at and not self.entries:
            self.entries.append({"event": "reserved", "tick": self.clock.now})
            return self.entries.copy()
        return []

    def read_observations(self):
        if self.ram_capture == self.clock.now:
            return []
        self.ram_capture = self.clock.now
        return [{"kind": "ram", "capture": self.ram_capture, "available": 20 * 2**30,
                 "limit": 64 * 2**30, "commit": 8 * 2**30}]

    def poll_sources(self, _link, _now):
        self.assertTrue(self.entries, "full poll entered before reserve")
        self.polls.append(self.clock.now)
        self.child.healthy()
        if self.capture is None:
            self.capture = self.clock.now
            channels = {name: {"before": cur, "after": cur, "oldest": 1, "status": "ok",
                               "count": 0, "records": []} for name, cur in CURSORS.items()}
            yield {"kind": "gpu", "capture": self.capture}
            yield {"kind": "pmode", "capture": self.capture}
            yield {"kind": "events", "capture": self.capture, "channels": channels}
            yield {"kind": "presence", "capture": self.capture, "competitors": [], "named_events": []}

    def drive(self, channel=None):
        link = connect.Connection(CURSORS, modules_required=False)
        return connect.drive_loop(self.owner, self.sources, self.root / RUN_ID, link,
                                  SimpleNamespace(read=self.read_journal),
                                  SimpleNamespace(read=self.read_observations), 24000,
                                  True, None, None, StringIO(), external_lease=channel)

    def test_same_baseline_and_continuous_sampling_through_pin_delay_then_fresh_start(self):
        _, reason = self.drive()
        self.assertIsNone(reason)
        self.assertTrue(self.has_start())
        self.assertEqual(self.polls[0], self.ready_at)
        self.assertEqual(self.capture, self.ready_at)
        samples = [json.loads(s)["capture"] for s in self.child.memory_log.read_text().splitlines()]
        self.assertGreaterEqual(samples[-1] - samples[0], 4600)
        self.assertEqual(max(b-a for a,b in zip(samples,samples[1:])), 250)
        self.assertIs(self.child.memory.baseline, self.baseline)
        self.assertEqual(self.child.memory.last, samples[-1])

    def test_stale_admission_is_reacquired_before_first_probe_poll(self):
        sources = connect.WindowsSources.__new__(connect.WindowsSources)
        sources.log = self.root
        sources.capsule = {"binding": plan_b.GPU_BINDING}
        sources.host_admission_capture = self.clock.now
        sources.pmode_capture = self.clock.now
        sources.pmode_state_write = sources.pmode_captured_at = None
        sources.poll = self.poll_sources
        sources.schedule_presence = Mock()
        sources.children = [self.child]
        sources.active = {"presence": self.child}
        issued = {}

        def response(role, now, timeout):
            start = issued[role]
            delay = 10 if role == "gpu-host" else 1250
            self.assertEqual(timeout, 1000 if role == "gpu-host" else 2500)
            if now < start + delay:
                return None
            make = (plan_b.make_gpu_host_frame if role == "gpu-host" else plan_b.make_pmode_raw_frame)
            return make(start, start + delay), start + delay

        for role in ("gpu-host", "pmode"):
            child = Mock()
            child.request.side_effect = lambda operation, r=role: issued.update({r: self.clock.now})
            child.response.side_effect = lambda now, timeout, r=role: response(r, now, timeout)
            sources.active[role] = child
        self.sources = sources
        _, reason = self.drive()
        self.assertIsNone(reason)
        self.assertEqual(issued, {"gpu-host": self.ready_at, "pmode": self.ready_at})
        self.assertEqual(self.polls[0], self.ready_at + 1250)
        self.assertTrue(self.has_start())
        self.assertTrue((self.root / "gpu-host-admission-refresh.json").is_file())
        self.assertTrue((self.root / "pmode-admission-refresh.json").is_file())
        self.assertGreater(sources.pmode_capture, 10000)

    def assert_preparation_stop(self, reason, channel=None):
        _, actual = self.drive(channel)
        self.assertIn(reason, actual)
        self.assertEqual([f["kind"] for f in self.frames], ["monitor_stop"])
        self.owner.close_input.assert_called_once()
        self.assertFalse(self.polls)

    def test_real_missing_sample_boundary_holds(self):
        self.clock.advance = 1000
        self.assert_preparation_stop("presence: resource sample missing")

    def test_memory_growth_holds(self):
        self.child.memory.read = lambda: (10 + 64 * 2**20, 20, 30)
        self.assert_preparation_stop("presence: memory growth limit exceeded")

    def test_observer_exit_or_output_failure_holds(self):
        self.child.process.poll.side_effect = lambda: 1 if self.clock.now >= 10250 else None
        self.assert_preparation_stop("presence: producer exited")

    def test_output_failure_holds(self):
        self.child.stderr.check.side_effect = ValueError("bounded output failed")
        self.assert_preparation_stop("bounded output failed")

    def test_revoked_lease_before_reserve_prevents_start(self):
        lease_path = self.root / "lease"
        lease_path.mkdir()
        ctrl = plan_b.ExternalLeaseController(RUN_ID, plan_b.GEN, plan_b.TOKEN, expiry_ms=5000, created_tick=10000)
        ctrl.renew(plan_b.renew_frame(RUN_ID, 1, issued_tick=10000), 10000)
        channel = plan_b.FileLeaseChannel(lease_path, ctrl)
        (lease_path / "revoke.json").write_text(json.dumps(
            dict(schema=plan_b.EXTERNAL_LEASE_SCHEMA, kind="revoke", run_id=RUN_ID,
                 generation=plan_b.GEN, token=plan_b.TOKEN, reason="test external EOF")))
        self.assert_preparation_stop("test external EOF", channel)
        self.assertTrue(ctrl.revoked)

    def test_pin_failure_after_real_reserve_preserves_both_locks(self):
        capsule = dict(run_id=RUN_ID, wall_ms=60000, event_cursors=CURSORS,
                       module_evidence_mode=r1.INTERNAL_CENSUS_MODE)

        def start(_log, token):
            real_reserve = r1.reserve
            def reserve(*args):
                with patch.object(r1, "os", os), patch.object(os, "getppid", return_value=os.getpid()):
                    return real_reserve(*args)

            windows_os = Mock(wraps=os, name="windows_os")
            windows_os.name = "nt"
            pin = self.root / "fixed-pin.bin"
            pin.write_bytes(b"wrong")
            with patch.object(r1, "os", windows_os), patch.object(r1, "reserve", side_effect=reserve), \
                 patch.object(r1, "windows_file_api", return_value=(None, None, None)), \
                 patch.object(r1, "approved", side_effect=lambda *_a, **_kw: r1.pin_check(pin, 5, "0" * 64)):
                with self.assertRaises(ValueError):
                    r1.live(capsule, self.root, connection_token=token)
            self.owner.process.poll.side_effect = None
            self.owner.process.poll.return_value = 1
            return self.owner

        outcome = connect.run_connection(self.root, capsule, lambda _log: self.sources, start)
        self.assertEqual(outcome["state"], "hold")
        recovered = r1.interpret_run_outcome(self.root, RUN_ID)
        self.assertTrue(all(row["exists"] and row["belongs_to_run"] for row in recovered["locks"].values()))
        self.assertEqual(recovered["r1_outcome"]["audit_failure_class"], "evidence_fail")
        self.assertFalse(self.frames)
        self.assertFalse((self.root / RUN_ID / "worker").exists())
