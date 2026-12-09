"""Exercise the connector with a real journal, RAM Tail, and staggered admissions."""
from contextlib import ExitStack
import importlib.util
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import test_r11d_2_r2a_plan_b as plan
from transport import Tail

connect, r1 = plan.connect, plan.r1


class NativeRamRefreshTests(TestCase):
    def setUp(self):
        stack = self.enterContext(ExitStack())
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        self.now = 10000
        self.reserved = 14600
        self.duration = 1250
        self.timing = []
        self.accepted = []
        self.frames = []
        self.probe_boundary = []
        self.sequence = 0
        self.mutate = lambda row: row
        self.sample_enabled = lambda: True
        self.lease = None
        self.owner = Mock()
        self.owner.process.poll.side_effect = lambda: 0 if any(row["kind"] == "start" for row in self.frames) else None
        self.owner.send.side_effect = self.frames.append
        self.journal = self.root / "journal.jsonl"
        self.raw = self.root / "observer.raw.jsonl"
        self.link = connect.Connection(plan.CURSORS, modules_required=False)
        observe = self.link.observation

        def observation(row, now):
            observe(row, now)
            if row["kind"] == "ram":
                self.accepted.append((row["sequence"], row["capture"], now))

        self.link.observation = observation
        self.source = connect.WindowsSources.__new__(connect.WindowsSources)
        self.source.log = self.root
        self.source.capsule = {"binding": plan.GPU_BINDING}
        self.source.host_admission_capture = self.source.pmode_capture = self.now
        self.source.pmode_state_write = self.source.pmode_captured_at = None
        self.source.schedule_presence = Mock()
        self.source.poll = self.poll
        self.source.stop_probe = Mock()
        self.source.active = {}
        self.requests = {}
        for role in ("gpu-host", "pmode"):
            child = Mock()
            child.request.side_effect = lambda _op, role=role: self.requests.update({role: self.now})
            child.response.side_effect = lambda now, timeout, role=role: self.response(role, now, timeout)
            self.source.active[role] = child
        self.source.children = list(self.source.active.values())
        stack.enter_context(patch.object(r1, "tick", lambda: self.now))
        stack.enter_context(patch.object(connect.time, "sleep", self.step))

    @staticmethod
    def append(path, row):
        with path.open("a", encoding="utf-8") as out:
            out.write(json.dumps(row) + "\n")

    def step(self, _seconds):
        self.now += 10
        if self.now == self.reserved:
            self.append(self.journal, {"event": "reserved", "tick": self.now})
        if self.now >= self.reserved and (self.now - self.reserved) % 250 == 0 and self.sample_enabled():
            self.sequence += 1
            row = dict(kind="ram", capture=self.now, sequence=self.sequence, available=20 * 2**30,
                       commit=8 * 2**30, limit=64 * 2**30)
            self.append(self.raw, self.mutate(row))

    def response(self, role, now, timeout):
        start = self.requests[role]
        delay = 10 if role == "gpu-host" else self.duration
        self.assertEqual(timeout, 1000 if role == "gpu-host" else 2500)
        if now - start >= timeout:
            raise ValueError(f"{role} response timeout")
        if now >= start + delay:
            self.assertEqual(self.probe_boundary, [])
            self.assertEqual(self.frames, [])
            self.timing.append((role, now))
            make = plan.make_gpu_host_frame if role == "gpu-host" else plan.make_pmode_raw_frame
            return make(start, start + delay), start + delay

    def poll(self, link, now):
        self.assertTrue(self.source.admission_fresh(now))
        self.assertEqual(len(self.timing), 2)
        if self.probe_boundary:
            return
        self.probe_boundary.append(now)
        channels = {name: dict(before=cur, after=cur, oldest=1, status="ok", count=0, records=[])
                    for name, cur in plan.CURSORS.items()}
        yield dict(kind="gpu", capture=now)
        yield dict(kind="pmode", capture=now)
        yield dict(kind="events", capture=now, channels=channels)
        yield dict(kind="presence", capture=now, competitors=[], named_events=[])

    def drive(self, drive_loop=connect.drive_loop):
        _, reason = drive_loop(self.owner, self.source, self.root, self.link,
                               Tail(self.journal), Tail(self.raw), 24000, False,
                               None, None, StringIO(), external_lease=self.lease)
        return reason

    def assert_hold(self, expected, drive_loop=connect.drive_loop):
        self.assertIn(expected, self.drive(drive_loop))
        self.assertFalse(self.probe_boundary)
        self.assertEqual([row["kind"] for row in self.frames], ["monitor_stop"])
        self.owner.close_input.assert_called_once()

    def test_old_r2c_reproduction(self):
        old_path = os.environ.get("R2C_CONNECT")
        if old_path is None:
            self.skipTest("Set R2C_CONNECT to verified R2C candidate-source/live/connect.py")
        spec = importlib.util.spec_from_file_location("r2c_connect", old_path)
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
        with patch.object(old, "WindowsSources", connect.WindowsSources):
            self.assert_hold("invalid ram capture", old.drive_loop)
        self.assertEqual(self.timing[-1], ("pmode", 15850))
        self.assertEqual(self.accepted, [])
        print("\nR2C: first RAM capture=14600, first processing attempt=15850, age=1250 ms, HOLD")

    def test_timely_contiguous_processing_then_start(self):
        self.assertIsNone(self.drive())
        self.assertEqual(self.probe_boundary, [15850])
        self.assertEqual([row["kind"] for row in self.frames][-2:], ["lease", "start"])
        self.assertEqual([seq for seq, _, _ in self.accepted], list(range(1, 7)))
        self.assertTrue(all(0 <= now - capture < 1000 for _, capture, now in self.accepted))
        self.assertTrue(all(now <= self.probe_boundary[0] for _, _, now in self.accepted))
        print(f"\nR2D: capture / processing sequence {self.accepted}; probe boundary={self.probe_boundary[0]}")

    def test_duplicate_capture(self):
        self.mutate = lambda row: {**row, "capture": self.reserved} if row["sequence"] == 2 else row
        self.assert_hold("invalid ram capture")

    def test_out_of_order_capture(self):
        self.mutate = lambda row: {**row, "capture": self.reserved - 1} if row["sequence"] == 2 else row
        self.assert_hold("invalid ram capture")

    def test_stale_capture(self):
        self.mutate = lambda row: {**row, "capture": self.now - 1000}
        self.assert_hold("invalid ram capture")

    def test_native_sequence_duplicate(self):
        native = r1.NativeRam()
        native.applied = 1
        with self.assertRaisesRegex(ValueError, "native RAM sequence gap or duplicate"):
            native.apply(Mock(state="pre"), {}, BytesIO(), ({"kind": "ram", "sequence": 1},), None, 2)

    def test_ram_missing(self):
        self.sample_enabled = lambda: self.now == self.reserved
        self.assert_hold("missing or stale ram")

    def test_ram_floor(self):
        self.mutate = lambda row: {**row, "available": 4 * 2**30 - 1}
        self.assert_hold("RAM floor")

    def test_commit_floor(self):
        self.mutate = lambda row: {**row, "commit": row["limit"] - 4 * 2**30 + 1}
        self.assert_hold("commit floor")

    def test_r1_stop_during_refresh(self):
        def latch():
            if self.now == self.reserved + 500:
                self.append(self.journal, {"event": "stop_latch", "tick": self.now, "reason": "test R1 latch"})
            return True

        self.sample_enabled = latch
        self.assert_hold("R1 stop latch: test R1 latch")

    def test_lease_expiration_during_refresh(self):
        lease_path = self.root / "lease"
        lease_path.mkdir()
        controller = plan.ExternalLeaseController("r2d", plan.GEN, plan.TOKEN, expiry_ms=5000, created_tick=self.now)
        controller.renew(plan.renew_frame("r2d", 1, issued_tick=self.now), self.now)
        self.lease = plan.FileLeaseChannel(lease_path, controller)
        self.assert_hold("external lease expired")

    def test_observer_failure_during_refresh(self):
        self.source.active["pmode"].healthy.side_effect = lambda: self.fail_observer()
        self.assert_hold("P-MODE observer failed")

    def fail_observer(self):
        if self.now >= self.reserved + 500:
            raise ValueError("P-MODE observer failed")

    def test_pmode_response_deadline(self):
        self.duration = 2500
        self.assert_hold("pmode response timeout")

    def test_preparation_deadline_during_refresh(self):
        self.reserved = 21000
        self.assert_hold("startup preparation deadline")
