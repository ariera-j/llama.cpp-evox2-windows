"""Fault injection for the R11C changes using only temporary local files."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_r11b_external_lease import (
    CURSORS, GEN, TOKEN, ExternalLeaseController, FileLeaseChannel, connect, r1, renew_frame, write_lease_frame,
)


class LeaseTests(unittest.TestCase):
    def controller(self, created=0):
        return ExternalLeaseController("r11c", GEN, TOKEN, created_tick=created)

    def test_first_renew_after_controller_timeout_without_check(self):
        for now in (5000, 10000):
            controller = self.controller()
            with self.assertRaisesRegex(ValueError, "initial grant timeout"):
                controller.renew(renew_frame("r11c", 1, issued_tick=now), now)
            self.assertTrue(controller.revoked)
            self.assertIsNone(controller.deadline_tick)

    def test_first_file_already_expired_when_connector_created(self):
        with TemporaryDirectory() as tmp:
            controller = self.controller(10000)
            channel = FileLeaseChannel(tmp, controller)
            write_lease_frame(tmp, "lease.json", renew_frame("r11c", 1, issued_tick=5000))
            self.assertFalse(channel.poll(10000)[0])
            self.assertEqual(controller.last_seq, 0)
            self.assertFalse(channel.poll(15000)[0])
            write_lease_frame(tmp, "lease.json", renew_frame("r11c", 2, issued_tick=15001))
            self.assertFalse(channel.poll(15001)[0])

    def test_fresh_file_uses_issue_time_instead_of_read_time(self):
        with TemporaryDirectory() as tmp:
            controller = self.controller(10000)
            channel = FileLeaseChannel(tmp, controller)
            write_lease_frame(tmp, "lease.json", renew_frame("r11c", 1, issued_tick=9900))
            self.assertTrue(channel.poll(10100)[0])
            self.assertEqual(controller.deadline_tick, 14900)
            self.assertTrue(channel.poll(14899)[0])
            self.assertFalse(channel.poll(14900)[0])

    def test_future_frame_is_not_accepted_early(self):
        with TemporaryDirectory() as tmp:
            channel = FileLeaseChannel(tmp, self.controller())
            write_lease_frame(tmp, "lease.json", renew_frame("r11c", 1, issued_tick=200))
            self.assertFalse(channel.poll(199)[0])
            self.assertTrue(channel.poll(200)[0])

    def test_delayed_reader_cannot_extend_previous_deadline(self):
        controller = self.controller()
        controller.renew(renew_frame("r11c", 1, issued_tick=100), 100)
        with self.assertRaisesRegex(ValueError, "expired"):
            controller.renew(renew_frame("r11c", 2, issued_tick=5000), 5100)
        self.assertTrue(controller.revoked)

    def test_limit_and_invalid_json(self):
        with TemporaryDirectory() as tmp:
            channel = FileLeaseChannel(tmp, self.controller())
            path = Path(tmp) / "lease.json"
            with path.open("wb") as file:
                file.truncate(50 * 1024 * 1024)
            with self.assertRaisesRegex(ValueError, "size out of bounds"):
                channel._read_bounded_json(path)
            payload = json.dumps(renew_frame("r11c", 1, issued_tick=100)).encode()
            path.write_bytes(payload.ljust(4096))
            self.assertTrue(channel.poll(100)[0])
            path.write_bytes(b"[" * 4096)
            self.assertFalse(channel.poll(5100)[0])

    @unittest.skipIf(os.name == "nt", "POSIX file fixture")
    def test_links_parent_links_and_fifo_are_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            true_dir = root / "real"
            true_dir.mkdir()
            write_lease_frame(true_dir, "lease.json", renew_frame("r11c", 1))
            link = root / "symlink"
            link.symlink_to(true_dir, target_is_directory=True)
            self.assertFalse(FileLeaseChannel(link, self.controller()).poll(100)[0])
            path = root / "lease.json"
            path.symlink_to(true_dir / "lease.json")
            channel = FileLeaseChannel(root, self.controller())
            self.assertFalse(channel.poll(100)[0])
            path.unlink()
            os.mkfifo(path)
            self.assertFalse(channel.poll(100)[0])

    def test_lease_expires_during_observation_before_start(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            controller = self.controller()
            controller.renew(renew_frame("r11c", 1, issued_tick=100), 100)
            channel = FileLeaseChannel(root, controller)
            statuses = iter([None, 0])
            sent = []
            owner = SimpleNamespace(process=SimpleNamespace(poll=lambda: next(statuses)), healthy=lambda: None,
                                    send=sent.append)
            link = connect.Connection(CURSORS, modules_required=False)
            link.next_action = lambda _now, **_fields: {"kind": "start"}
            with patch.object(r1, "tick", side_effect=[5098, 5099, 5100]), patch.object(connect.time, "sleep"):
                _, reason = connect.drive_loop(
                    owner, SimpleNamespace(poll=lambda *_args: []), root, link,
                    SimpleNamespace(read=lambda: [{"event": "reserved"}]), SimpleNamespace(read=lambda: []),
                    9000, False, None, None, None, external_lease=channel)
            self.assertIsNone(reason)
            self.assertEqual(sent, [{"kind": "external_stop", "reason": "external lease expired", "capture": 5100}])

    def test_finish_audit_loop_detects_expiry(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            controller = self.controller()
            controller.renew(renew_frame("r11c", 1, issued_tick=100), 100)
            channel = FileLeaseChannel(root, controller)
            statuses = iter([None, None, 0])
            sent = []
            owner = SimpleNamespace(process=SimpleNamespace(poll=lambda: next(statuses)), healthy=lambda: None,
                                    send=sent.append)
            link = connect.Connection(CURSORS, modules_required=False)
            link.done = True
            with patch.object(r1, "tick", side_effect=[5099, 5100]), patch.object(connect.time, "sleep"):
                _, reason = connect.drive_loop(
                    owner, SimpleNamespace(children=[]), root, link, SimpleNamespace(read=lambda: []),
                    SimpleNamespace(read=lambda: []), 9000, False, None, None, None, external_lease=channel)
            self.assertEqual(link.external_stop_reason, "external lease expired")
            self.assertIsNone(reason)
            self.assertEqual(sent, [])

    def test_final_summary_write_failure_after_r1_nominal_outcome(self):
        self.assert_final_hold(summary_failure=True)

    def test_lease_expires_between_r1_and_connector_outcomes(self):
        self.assert_final_hold(summary_failure=False)

    def assert_final_hold(self, summary_failure):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            controller = self.controller()
            controller.renew(renew_frame("r11c", 1, issued_tick=100), 100)
            channel = FileLeaseChannel(root, controller)
            write = r1.exclusive_json

            def inject(path, contents):
                if summary_failure and path.name == "external-lease-summary.json":
                    raise OSError("injected disk full")
                return write(path, contents)

            def start(_log, token):
                with patch.object(r1.os, "getppid", return_value=os.getpid()):
                    directory = r1.reserve(root, "r11c", token)
                write(directory / "outcome.json", {"state": "pass", "process_released": True})
                # Current R1 releases early. This fixture preserves evidence of the remaining lock gap.
                (root / "pp-a0-admission.lock").unlink()
                return SimpleNamespace(close_input=lambda: None, join=lambda _t: 0,
                                       stdout_error=None, stderr=SimpleNamespace(error=None))

            sources = SimpleNamespace(start=lambda: None, close=lambda: [
                {"name": "gpu-host", "released": True, "exit": 0, "shutdown_audit_ok": True}])
            cap = {"run_id": "r11c", "wall_ms": 60000, "event_cursors": CURSORS}
            link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
            with patch.object(connect, "drive", return_value=(link, None)), \
                 patch.object(r1, "exclusive_json", side_effect=inject), \
                 patch.object(r1, "tick", return_value=100 if summary_failure else 5100):
                outcome = connect.run_connection(root, cap, lambda _log: sources, start, external_lease=channel)
            self.assertEqual(outcome["state"], "hold")
            self.assertIn("summary write" if summary_failure else "expired", outcome["reason"])
            self.assertTrue((root / r1.CONNECTION_LOCK).exists())
            self.assertFalse((root / "pp-a0-admission.lock").exists())
            self.assertEqual(json.loads((root / "r11c/outcome.json").read_text())["state"], "pass")


if __name__ == "__main__":
    unittest.main(verbosity=2)
