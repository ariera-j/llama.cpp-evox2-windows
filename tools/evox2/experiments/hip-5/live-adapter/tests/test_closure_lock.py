"""Deterministic RAM publication interleavings and connection lock exercises."""
from io import BytesIO
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "live"))
import connect
from connect import Connection, ConnectionLock, r1, run_connection
from qualify_driver import BINDING, CURSORS, synthetic
from supervisor import GIB, RECOVERY
from test_live import MockSources
from test_recovery_r1 import ready
from transport import Child, close_owned


class FinishLock:
    """Release the mock reader only once the closer has entered the timed acquire."""
    def __init__(self):
        self.lock = threading.Lock()
        self.attempt = threading.Event()

    def __enter__(self):
        self.lock.acquire()

    def __exit__(self, *_args):
        self.lock.release()

    def acquire(self, **kwargs):
        if "timeout" in kwargs:
            self.attempt.set()
        return self.lock.acquire(**kwargs)

    def release(self):
        self.lock.release()


class RamFinish(unittest.TestCase):
    def setUp(self):
        self.gate, self.journal, self.context = ready()
        self.log = BytesIO()
        self.ram = r1.NativeRam()
        self.now = 5801
        self.stop = threading.Event()
        self.addCleanup(self.stop.set)
        self.clock = patch.object(r1, "tick", side_effect=lambda: self.now)
        self.clock.start()
        self.addCleanup(self.clock.stop)

    def frame(self, **change):
        return dict(self.gate.ram, kind="ram", capture=5800) | change

    def finish(self):
        try:
            self.ram.finish(self.gate, self.context, self.log)
        except ValueError as error:
            # The real live loop turns the same exception into the original stop latch.
            self.gate.latch(self.now, str(error))

    def start_reader(self, callback, *, stay_alive=True):
        acquired = threading.Event()

        def run():
            self.ram.collect(callback)
            acquired.set()
            if stay_alive:
                self.stop.wait(2)

        thread = threading.Thread(target=run)
        self.ram.thread = thread
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.stop.set)
        return acquired

    def delayed(self, **change):
        self.ram.lock = FinishLock()
        captured = threading.Event()

        def read():
            frame = self.frame(**change)
            captured.set()
            if not self.ram.lock.attempt.wait(2):
                raise ValueError("test synchronization failed")
            return frame

        self.start_reader(read)
        self.assertTrue(captured.wait(1))
        self.assertEqual(self.ram.published, 0)
        self.finish()
        self.assertEqual(self.ram.applied, 1)
        self.assertIn(b'"sequence": 1', self.log.getvalue())

    def test_delayed_ram_3_gib_cannot_pass(self):
        self.delayed(available=3 * GIB)
        self.assertEqual((self.gate.state, self.gate.stop_reason), ("hold", "RAM floor"))

    def test_delayed_commit_safety_floor_cannot_pass(self):
        self.delayed(commit=29 * GIB)
        self.assertEqual((self.gate.state, self.gate.stop_reason), ("hold", "commit floor"))

    def test_delayed_below_16_gib_resets_streak(self):
        self.delayed(available=16 * GIB - 1)
        self.assertEqual((self.gate.state, self.gate.recovered), ("post", 0))
        self.assertEqual(self.journal[-1]["event"], "finish_deferred")
        self.assertNotIn("event_final", {row["event"] for row in self.journal})

    def test_read_failure_publication_precedes_finish(self):
        self.ram.lock = FinishLock()
        failed = threading.Event()

        def read():
            failed.set()
            if not self.ram.lock.attempt.wait(2):
                raise ValueError("test synchronization failed")
            raise OSError("GetPerformanceInfo failed")

        self.start_reader(read, stay_alive=False)
        self.assertTrue(failed.wait(1))
        self.finish()
        self.assertEqual(self.gate.state, "hold")
        self.assertIn(b"GetPerformanceInfo failed", self.log.getvalue())
        self.assertEqual(self.ram.applied, 1)

    def test_new_ram_requires_new_presence_then_audits(self):
        self.delayed()
        self.assertFalse(self.ram.closed)
        self.assertEqual(self.journal[-1]["event"], "finish_deferred")
        self.now = 5850
        r1.apply_frame(self.gate, dict(kind="presence", capture=self.now, competitors=[], named_events=[]),
                       self.now, self.context)
        self.finish()
        self.assertTrue(self.ram.closed)
        self.assertEqual(self.gate.state, "audit")
        self.assertEqual(self.gate.finalize(self.now, True), "pass")
        self.assertTrue(any(row["event"] == "native_ram_closed" for row in self.journal))

    def test_sequence_gap(self):
        self.assertTrue(self.start_reader(self.frame).wait(1))
        with self.ram.lock:
            self.ram.pending.clear()
        self.finish()
        self.assertEqual((self.gate.state, self.gate.stop_reason), ("hold", "native RAM sequence high-water mismatch"))

    def test_sequence_duplicate(self):
        self.assertTrue(self.start_reader(self.frame).wait(1))
        with self.ram.lock:
            self.ram.pending.append(self.ram.pending[-1].copy())
        self.finish()
        self.assertEqual((self.gate.state, self.gate.stop_reason), ("hold", "native RAM sequence gap or duplicate"))

    def test_queue_full_retains_overflow_sample_and_holds(self):
        self.ram.capacity = 1
        self.assertTrue(self.start_reader(lambda: self.frame(capture=5775)).wait(1))
        self.assertFalse(self.ram.collect(self.frame))
        self.finish()
        self.assertEqual((self.gate.state, self.gate.stop_reason), ("hold", "native RAM queue full"))
        self.assertIn(b'"sequence": 2', self.log.getvalue())

    def test_producer_stopped(self):
        self.assertTrue(self.start_reader(lambda: self.frame(capture=5775), stay_alive=False).wait(1))
        self.ram.thread.join(1)
        self.finish()
        self.assertEqual((self.gate.state, self.gate.stop_reason), ("hold", "native RAM producer stopped"))

    def test_mutex_timeout_is_bounded_and_holds(self):
        captured = threading.Event()

        def read():
            captured.set()
            self.stop.wait(2)
            return self.frame()

        self.start_reader(read)
        self.assertTrue(captured.wait(1))
        self.finish()
        self.assertEqual((self.gate.state, self.gate.stop_reason), ("hold", "native RAM finish synchronization timeout"))
        self.stop.set()
        self.ram.thread.join(1)
        self.ram.record_shutdown(self.log)
        self.assertIn(b'"after_stop": true', self.log.getvalue())
        self.assertFalse(self.ram.closed)

    def test_recovery_deadline_stays_closed_to_retry(self):
        self.delayed()
        self.now = self.gate.release_tick + RECOVERY
        self.finish()
        self.assertEqual(self.gate.state, "hold")

    def test_no_acquisition_after_successful_closure(self):
        self.now = 5750
        self.assertTrue(self.start_reader(lambda: self.frame(capture=5750)).wait(1))
        # Seed the observer Gate below this final mock frame's capture.
        self.gate.last["ram"] = 5749
        self.finish()
        self.assertEqual(self.gate.state, "audit")
        self.assertFalse(self.ram.collect(lambda: self.fail("post-closure read was called")))
        self.assertEqual(self.ram.published, 1)

    def test_finishing_outside_post_does_not_close(self):
        self.gate.state = "running"
        self.finish()
        self.assertFalse(self.ram.closed)
        self.assertEqual(self.gate.stop_reason, "premature finish")


class Retry(unittest.TestCase):
    def test_supervisor_deferral_reopens_only_with_new_tail(self):
        link = Connection(CURSORS, modules_required=False)
        for frame in synthetic(8000)[1:]:
            link.observation(frame, 8000)
        link.started = link.done = True
        link.last_lease = 8000
        link.release = 1000
        link.status(dict(event="finish_deferred", tick=8100, streak=3, ram_capture=8075))
        self.assertIsNone(link.next_action(8110))
        for frame in synthetic(8230)[1:]:
            link.observation(frame, 8230)
        self.assertEqual(link.next_action(8230), {"kind": "finish"})
        link.status(dict(event="finish_deferred", tick=8250, streak=0, ram_capture=8250))
        self.assertFalse(link.done)
        self.assertIsNone(link.tail_after)


class Sources(MockSources):
    def __init__(self, log, scenario, cleanup_check=None):
        super().__init__("stop" if scenario == "r1-hold" else "normal")
        self.log, self.mode, self.cleanup_check = log, scenario, cleanup_check
        self.child = None

    def start(self):
        code = 3 if self.mode == "observer-failure" else 0
        self.child = Child([sys.executable, "-B", "-c", f"import sys; sys.stdin.read(); sys.exit({code})"],
                           self.log, "fixture-observer")
        if self.mode == "start-failure":
            raise ValueError("producer initialization failed")

    def close(self):
        if self.cleanup_check:
            self.cleanup_check(self.child)
        return [close_owned(self.child, 2)]


class Locks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.path = self.root / r1.CONNECTION_LOCK

    def test_same_and_different_run_compete(self):
        first = ConnectionLock(self.root, "first")
        for run_id in ("first", "other"):
            with self.subTest(run_id=run_id), self.assertRaises(FileExistsError):
                ConnectionLock(self.root, run_id)
        with self.assertRaisesRegex(ValueError, "connection lock"):
            r1.reserve(self.root, "standalone")

    def test_does_not_remove_another_owners_lock(self):
        first = ConnectionLock(self.root, "first")
        first.path.rename(self.root / "saved-original.lock")
        second = ConnectionLock(self.root, "other")
        with self.assertRaisesRegex(ValueError, "ownership"):
            first.release()
        self.assertEqual(r1.pp.read_json(self.path), second.record)

    def test_foreign_admission_token_refused(self):
        first = ConnectionLock(self.root, "first")
        with self.assertRaisesRegex(ValueError, "different owner"):
            r1.reserve(self.root, "first", "different-token")
        self.assertFalse((self.root / "pp-a0-admission.lock").exists())
        self.assertEqual(r1.pp.read_json(self.path), first.record)

    def execute(self, name, scenario, during_cleanup=None):
        capsule = dict(run_id=name, event_cursors=CURSORS, wall_ms=9000)
        plan = {"plan": {"memory": dict(device_required=GIB, host_required=GIB, arena=GIB//2,
                                        device_runtime_reserve=128, pool_reserve=64, blas_reserve=256)}}
        cap = self.root / (name + ".json")
        r1.exclusive_json(cap, dict(capsule, qualification="harmless-cpu-v1", worker_sha256=r1.digest(
            r1.ROOT / "qualification_worker.py"), process_index=1, delay_ms=2500 if scenario == "r1-hold" else 100,
            plan=plan, binding=BINDING))

        def source_factory(log):
            self.assertEqual(r1.pp.read_json(self.path)["run_id"], name)
            return Sources(log, scenario, during_cleanup)

        def launch(log, token):
            return Child([sys.executable, "-B", str(r1.ROOT / "run_pp.py"), "qualify", str(self.root),
                          str(cap), "--approval-sha256", r1.digest(cap), "--connection-token", token],
                         log, "r1", control=True)

        actual_drive = connect.drive
        with patch.object(connect, "drive", side_effect=lambda *a, **kw: actual_drive(*a, qualify=True, **kw)):
            return run_connection(self.root, capsule, source_factory, launch)

    def test_active_cleanup_blocks_other_run_then_clean_release(self):
        def during_cleanup(child):
            self.assertIsNone(child.process.poll())
            self.assertFalse((self.root / "pp-a0-admission.lock").exists())
            outcome = r1.pp.read_json(self.root / "normal/outcome.json")
            self.assertEqual(outcome["state"], "pass")
            self.assertTrue(outcome["process_released"])
            with self.assertRaises(FileExistsError):
                run_connection(self.root, {"run_id": "another"}, self.fail, self.fail)

        result = self.execute("normal", "normal", during_cleanup)
        self.assertEqual(result["state"], "pass", result)
        self.assertFalse(self.path.exists())
        self.assertTrue((self.root / "normal.connection/outcome.json").is_file())

    def test_observer_nonzero_keeps_lock(self):
        result = self.execute("bad-observer", "observer-failure")
        self.assertEqual(result["state"], "hold")
        self.assertEqual(result["producers"][0]["exit"], 3)
        self.assertTrue(result["producers"][0]["released"])
        self.assertTrue(self.path.is_file())

    def test_r1_hold_keeps_both_locks_and_recover_read_only(self):
        result = self.execute("r1-hold", "r1-hold")
        self.assertEqual(result["state"], "hold")
        admission = self.root / "pp-a0-admission.lock"
        before = self.path.read_bytes(), admission.read_bytes()
        output = subprocess.check_output([sys.executable, "-B", str(r1.ROOT / "run_pp.py"), "recover",
                                          str(self.root), "r1-hold"])
        self.assertIn(b'"state": "hold"', output)
        self.assertEqual(before, (self.path.read_bytes(), admission.read_bytes()))

    def test_success_saved_before_release_and_unlink_failure_holds(self):
        def fail_unlink(lock):
            outcome = r1.pp.read_json(self.root / "cannot-unlink.connection/outcome.json")
            self.assertEqual(outcome["state"], "pass")
            self.assertTrue(lock.path.is_file())
            raise OSError("injected unlink failure")

        with patch.object(ConnectionLock, "release", fail_unlink):
            result = self.execute("cannot-unlink", "normal")
        self.assertEqual(result["state"], "hold")
        self.assertTrue(self.path.is_file())
        self.assertEqual(r1.pp.read_json(self.root / "cannot-unlink.connection/lock-release-hold.json"), result)

    def test_partial_initialization_closes_observer_and_keeps_lock(self):
        result = self.execute("init-failed", "start-failure")
        self.assertEqual(result["state"], "hold")
        self.assertEqual(result["reason"], "producer initialization failed")
        self.assertTrue(result["producers"][0]["released"])
        self.assertTrue(self.path.exists())
        self.assertFalse((self.root / "init-failed").exists())
