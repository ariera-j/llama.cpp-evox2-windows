"""Replay R2D wire records through the formal connector and R1 up to a mocked spawn."""
from collections import deque
from contextlib import ExitStack
from io import StringIO
import importlib.util
import json
import os
from pathlib import Path
import queue
import threading
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import test_r11d_2_r2a_plan_b as plan
import transport

connect, r1 = plan.connect, plan.r1
FIXTURE = Path(__file__).parent / "fixtures/r2d"


def raw(name):
    return (FIXTURE / name).read_bytes()


def records(name):
    return [json.loads(line) for line in raw(name).splitlines()]


def frame_line(name, serial):
    return next(line for line in raw(name).splitlines(keepends=True) if json.loads(line)["id"] == serial)


class RecordedProbeTests(unittest.TestCase):
    def setUp(self):
        self.stack = self.enterContext(ExitStack())
        self.root = Path(self.stack.enter_context(TemporaryDirectory()))
        self.now = 5477205
        self.stack.enter_context(patch.object(r1, "tick", lambda: self.now))
        self.stack.enter_context(patch.object(transport, "tick", lambda: self.now))
        self.probe_raw = raw("gpu-probe-5476972.stdout")
        self.probe = json.loads(self.probe_raw)
        row = json.loads(raw("probe-stop.json"))
        self.release = Mock(return_value=row)
        self.stack.enter_context(patch.object(connect, "close_owned", self.release))
        self.identity = SimpleNamespace(pid=row["pid"], filetime=row["identity_release"]["filetime"])
        self.capsule = json.loads(raw("capsule.json"))
        self.config = json.loads(raw("config.json"))
        self.diagnostics = []

    def child(self, name, *, oneshot=False, serial=0, issued=None, exit_code=0):
        child = transport.Child.__new__(transport.Child)
        child.name = name
        child.oneshot = oneshot
        child.started = issued
        child.pending = None
        child.pending_op = None
        child.serial = serial
        child.memory = None
        child.owner = SimpleNamespace(identity=self.identity) if name == "gpu-probe" else None
        child.received = queue.Queue()
        child.failed = threading.Event()
        child.error = None
        child.stderr = Mock(error=None)
        child.stdout_error = None
        child.process = Mock(returncode=exit_code)
        child.process.poll.return_value = exit_code if oneshot else None
        child._record_diagnostic = lambda **row: self.diagnostics.append((name, row))
        return child

    def once(self, data=None, *, owned=True, exit_code=0, received=5477192, module=connect):
        source = module.WindowsSources.__new__(module.WindowsSources)
        source.log = self.root
        child = self.child("gpu-probe", oneshot=True, issued=5476972, exit_code=exit_code)
        if not owned:
            child.owner = None
        child.received.put((received, self.probe_raw if data is None else data))
        source.active = {"gpu-probe": child}
        return source.once_result("gpu-probe", self.now, 3000)

    def encode(self, **changes):
        return transport.wire({**self.probe, **changes})

    def test_original_reproduction(self):
        if not (path := os.environ.get("R2D_CONNECT")):
            self.skipTest("R2D_CONNECT must point to verified R2D connect.py")
        spec = importlib.util.spec_from_file_location("r2d_connect", path)
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
        with self.assertRaisesRegex(ValueError, "invalid Creation FILETIME"):
            self.once(module=old)

    def test_raw_integer_accepted_without_precision_loss(self):
        record, received = self.once()
        self.assertEqual(type(record["creation_filetime"]), int)
        self.assertEqual(record["creation_filetime"], self.identity.filetime)
        self.assertEqual(received, 5477192)
        self.assertEqual(int(float(self.identity.filetime)) - self.identity.filetime, 6)
        self.release.assert_called_once()

    def test_canonical_string_accepted(self):
        record, _ = self.once(self.encode(creation_filetime=str(self.identity.filetime)))
        self.assertEqual(type(record["creation_filetime"]), str)

    def test_filetime_range_and_wire_type(self):
        for value in (True, False, float(self.identity.filetime), "1e17", "01", "-1", " 1", "",
                      None, 0, -1, 2**64, str(2**64), [], {}):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "invalid Creation FILETIME"):
                self.once(self.encode(creation_filetime=value))
        for data in (transport.wire({k: v for k, v in self.probe.items() if k != "creation_filetime"}),
                     self.probe_raw.replace(str(self.identity.filetime).encode(), b"1.34413056953322506e17")):
            with self.assertRaisesRegex(ValueError, "invalid Creation FILETIME"):
                self.once(data)
        self.release.assert_not_called()

    def test_one_tick_handle_mismatch(self):
        with self.assertRaisesRegex(ValueError, "differs from the owned handle"):
            self.once(self.encode(creation_filetime=self.identity.filetime + 1))
        self.release.assert_not_called()

    def test_pid_type_and_mismatch(self):
        for value in (True, float(self.identity.pid), str(self.identity.pid), 0, -1, None, 2**64):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "invalid GPU probe PID"):
                self.once(self.encode(pid=value))
        with self.assertRaisesRegex(ValueError, "differs from the owned handle"):
            self.once(self.encode(pid=self.identity.pid + 1))
        self.release.assert_not_called()

    def test_no_owner(self):
        with self.assertRaisesRegex(ValueError, "GPU probe ownership missing"):
            self.once(owned=False)

    def test_exit_and_release_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "probe EXIT 7"):
            self.once(exit_code=7)
        self.release.assert_not_called()
        release = self.release.return_value
        for change in (dict(released=False), dict(forced=True), dict(exit=1), dict(output_error="failed")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "release or output unconfirmed"):
                self.release.return_value = {**release, **change}
                self.once()

    def test_response_queue_age_is_checked(self):
        self.now = 5477442
        with self.assertRaisesRegex(ValueError, "queue_delay"):
            self.once()
        self.release.assert_not_called()

    def source_replay(self, *, probe_wire=None, host_wire=None, probe_age=None):
        # The file tails are real. R2D reserve time, original capture times, raw producer bytes
        # and available response receipt times are retained. Only unavailable delivery is simulated.
        self.now = 5475901
        capsule = self.capsule
        fixture = self.root / "replay"
        fixture.mkdir()
        journal = fixture / "journal.jsonl"
        journal.write_bytes(raw("journal.jsonl").splitlines(keepends=True)[0])
        ram_path = fixture / "observer.raw.jsonl"
        ram_rows = deque(row for row in records("observer.raw.jsonl") if row["kind"] == "ram")
        pending = []
        trace = []
        owner = Mock()
        owner.process.poll.side_effect = lambda: 0 if trace and trace[-1][1]["kind"] == "start" else None
        owner.send.side_effect = lambda frame: trace.append((self.now, frame))
        source = connect.WindowsSources.__new__(connect.WindowsSources)
        source.cfg, source.capsule, source.log = self.config, capsule, fixture
        source.mode = r1.INTERNAL_CENSUS_MODE
        source.power = Path(self.config["powershell"]["path"])
        source.host_data = source.probe_data = source.last_presence = source.gpu_captures = None
        source.active = {}
        source.due = {"gpu": 5476972, "pmode": 5476972, "events": 5476972, "presence": 5476985}
        source.host_admission_capture = 5470303
        initial = connect.pmode(json.loads(frame_line("pmode.stdout", 2)), capsule["binding"], 5471395)
        source.pmode_capture = initial["capture"]
        source.pmode_state_write = initial["state_write_utc"]
        source.pmode_captured_at = initial["captured_at"]
        original_presence = frame_line("presence.stdout", 2)
        fresh_presence = transport.wire(dict(json.loads(original_presence), id=3, capture=5477990, end=5478000))
        streams = {
            "gpu-host": deque([(5475919, frame_line("gpu-host.stdout", 3)),
                               (5476978, host_wire or frame_line("gpu-host.stdout", 4))]),
            "pmode": deque([(5476950, frame_line("pmode.stdout", 3)), (5478041, frame_line("pmode.stdout", 4))]),
            "presence": deque([(5477047, original_presence), (5478005, fresh_presence)]),
        }
        for name, serial in (("gpu-host", 2), ("pmode", 2), ("presence", 1)):
            child = self.child(name, serial=serial)
            child.send = lambda _frame, child=child, name=name: (
                pending.append((child, *streams[name].popleft())) if streams[name] else None)
            source.active[name] = child
        source.children = list(source.active.values())

        def one_shot(role, argv, now):
            child = self.child(role, oneshot=True, issued=now)
            source.active[role] = child
            if role == "gpu-probe":
                child.started = 5476972 if probe_age is None else 5477192 - probe_age
                source.probe_start = child.started
                pending.append((child, 5477192, probe_wire or self.probe_raw))
            else:
                pending.append((child, 5477667, raw("events-5476972.stdout")))

        source.one_shot = one_shot
        source.stop_probe = Mock()

        def advance(_seconds=0):
            self.now += 1
            while ram_rows and ram_rows[0]["capture"] <= self.now:
                with ram_path.open("ab") as out:
                    out.write(transport.wire(ram_rows.popleft()))
            for item in pending[:]:
                child, received, data = item
                if received <= self.now:
                    child.received.put((received, data))
                    pending.remove(item)

        lease_dir = fixture / "lease"
        lease_dir.mkdir()
        lease = plan.ExternalLeaseController(capsule["run_id"], plan.GEN, plan.TOKEN,
                                             expiry_ms=5000, created_tick=self.now)
        lease.renew(plan.renew_frame(capsule["run_id"], 1, issued_tick=self.now), self.now)
        channel = plan.FileLeaseChannel(lease_dir, lease)
        link = connect.Connection(capsule["event_cursors"], modules_required=False,
                                  module_evidence_mode=r1.INTERNAL_CENSUS_MODE)
        with patch.object(connect.time, "sleep", advance):
            _, reason = connect.drive_loop(owner, source, fixture, link, transport.Tail(journal),
                                           transport.Tail(ram_path), self.now + 6000, False,
                                           None, None, StringIO(), external_lease=channel)
        return trace, reason

    def r1_replay(self, trace):
        # The clear boundary is Popen. R1.live, the native RAM application, input JSON,
        # Gate, runtime-env check and the worker-launch decision all execute unchanged.
        capsule = self.capsule
        root = self.root / "r1"
        root.mkdir()
        directory = root / capsule["run_id"]
        directory.mkdir()
        incoming = deque(trace)
        recorded_ram = deque(row for row in records("observer.raw.jsonl") if row["kind"] == "ram")
        poll = r1.NativeRam.poll

        def get(_timeout=None, **_kwargs):
            if recorded_ram and recorded_ram[0]["capture"] <= incoming[0][0]:
                self.now = recorded_ram[0]["capture"]
                raise queue.Empty
            self.now, frame = incoming.popleft()
            return self.now, transport.wire(frame)

        def poll_ram(native, gate, context, out):
            while recorded_ram and recorded_ram[0]["capture"] <= self.now:
                row = recorded_ram.popleft()
                self.assertEqual(row["sequence"], native.published + 1)
                native.collect(lambda: dict(row))
            poll(native, gate, context, out)

        thread = Mock()
        thread.is_alive.return_value = True
        thread.join.side_effect = lambda **_kwargs: setattr(thread.is_alive, "return_value", False)
        spawn = Mock(side_effect=OSError("test worker Popen boundary"))
        argv = list(capsule["argv"])
        self.now = 5475901
        with patch.object(r1, "os", Mock(wraps=os, name="windows")), \
             patch.object(r1, "reserve", return_value=directory), \
             patch.object(r1, "approved", return_value=(argv, directory / "worker" / capsule["run_id"])), \
             patch.object(r1, "PinnedFileGuard"), \
             patch.object(r1, "windows_process_metrics", return_value=lambda: (100, 100, 1)), \
             patch.object(r1, "threading", SimpleNamespace(
                 Thread=Mock(return_value=thread), Event=threading.Event, Lock=threading.Lock)), \
             patch.object(r1, "queue", SimpleNamespace(Queue=Mock(return_value=SimpleNamespace(get=get)), Empty=queue.Empty)), \
             patch.object(r1.NativeRam, "poll", poll_ram), \
             patch.object(r1.subprocess, "Popen", spawn):
            r1.os.name = "nt"
            r1.os.environ = capsule["runtime_env"].copy()
            outcome = r1.live(capsule, root)
        return outcome, spawn

    def test_formal_wire_reaches_r1_spawn(self):
        trace, reason = self.source_replay()
        self.assertIsNone(reason)
        frames = [row for _, row in trace]
        self.assertEqual([row["kind"] for row in frames][-2:], ["lease", "start"])
        gpu = next(row for row in frames if row["kind"] == "gpu")
        for key, expected in dict(budget=119080601600, usage=158273536, hip_free=115659599872,
                                  dedicated=433479680, shared=69853184).items():
            self.assertEqual(gpu[key], expected)
        self.assertEqual(gpu["capture"], 5476972)
        outcome, spawn = self.r1_replay(trace)
        self.assertEqual(outcome["reason"], "test worker Popen boundary")
        spawn.assert_called_once()
        self.assertEqual(spawn.call_args.args[0], self.capsule["argv"])
        print(f"\nFormal replay: GPU capture {gpu['capture']}, start at {trace[-1][0]}, mocked Popen once")

    def test_formal_pairing_rejects_bad_binding(self):
        data = json.loads(frame_line("gpu-host.stdout", 4))
        data["boot_end"] = "1"
        trace, reason = self.source_replay(host_wire=transport.wire(data))
        self.assertIn("GPU boot mismatch", reason)
        self.assertNotIn("start", [row["kind"] for _, row in trace])

    def test_formal_pairing_rejects_stale_capture(self):
        trace, reason = self.source_replay(probe_age=2900)
        # Child still accepts its response before 3,000 ms, but GPU pairing rejects skew.
        self.assertIn("GPU source skew", reason)
        self.assertNotIn("start", [row["kind"] for _, row in trace])
        with self.assertRaisesRegex(ValueError, "invalid source bracket"):
            host = json.loads(frame_line("gpu-host.stdout", 4))
            connect.gpu(dict(capture=5476972, end=5477192, raw=self.probe), host,
                        self.capsule["binding"], self.config["hardware"], 5481472)

    def test_r1_gpu_budget_refuses_worker_spawn(self):
        self.probe["dxgi"]["local_after"]["budget"] = self.probe["dxgi"]["local_after"]["current_usage"] + 1
        trace, reason = self.source_replay(probe_wire=transport.wire(self.probe))
        self.assertIsNone(reason)
        outcome, spawn = self.r1_replay(trace)
        self.assertEqual(outcome["reason"], "preflight GPU budget shortage")
        spawn.assert_not_called()

    def test_finish_fence_waits_for_pending_sample(self):
        source = connect.WindowsSources.__new__(connect.WindowsSources)
        source.active = {name: self.child(name) for name in ("presence", "gpu-host", "pmode")}
        source.active["pmode"].pending = 5476972
        with self.assertRaisesRegex(ValueError, "observer tail outstanding"):
            source.verify_finish()
        source.active["pmode"].pending = None
        source.verify_finish()
