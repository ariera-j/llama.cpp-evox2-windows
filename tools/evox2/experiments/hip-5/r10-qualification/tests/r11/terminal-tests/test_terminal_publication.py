"""Deterministic faults around candidate publication and terminal confirmation."""
from contextlib import ExitStack
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_r11c_r1_terminal_and_lease as baseline_tests
from test_r11c_r1_terminal_and_lease import (
    CURSORS, clean_sources, connect, r1,
    recover_cli, renew_frame, write_lease_frame,
)


class TerminalPublicationTests(unittest.TestCase):
    run_id = "r11d1r1-boundary"

    def setUp(self):
        stack = self.enterContext(ExitStack())
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        self.lease = baseline_tests.TerminalCommitAndLockTests()._make_channel(self.root, self.run_id)
        self.conn = self.root / f"{self.run_id}.connection"
        self.cap = {"run_id": self.run_id, "wall_ms": 60000, "event_cursors": CURSORS}
        self.time = 5099
        self.publish = connect.publish_exclusive_file
        link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
        stack.enter_context(patch.object(connect, "drive", return_value=(link, None)))
        stack.enter_context(patch.object(r1, "tick", side_effect=lambda: self.time))

    def run_connection(self):
        return connect.run_connection(self.root, self.cap, lambda _log: clean_sources(),
                                      baseline_tests.TerminalCommitAndLockTests()._start_r1_candidate(self.root, self.run_id),
                                      external_lease=self.lease)

    def recover(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        rc, result = recover_cli(self.root, self.run_id)
        self.assertEqual(rc, 0)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        return result

    def assert_guarded_hold(self, candidate=True):
        self.assertEqual(self.recover()["state"], "hold")
        self.assertEqual((self.conn / r1.CONNECTOR_CANDIDATE).exists(), candidate)
        if candidate:
            self.assertEqual(r1.pp.read_json(self.conn / r1.CONNECTOR_CANDIDATE)["state"], "candidate_pass")
        self.assertFalse((self.conn / r1.TERMINAL_CONFIRMATION).exists())
        self.assertTrue((self.root / r1.ADMISSION_LOCK).exists())
        self.assertTrue((self.root / r1.CONNECTION_LOCK).exists())

    def test_timely_publish(self):
        result = self.run_connection()
        self.assertEqual(result, self.recover())
        self.assertEqual(result["state"], "pass")
        proof = result["terminal_confirmation"]
        self.assertEqual(proof["lease"]["deadline_tick"], 5100)
        self.assertEqual((proof["publish_start_tick"], proof["publish_end_tick"], proof["revoke_checked_tick"]),
                         (5099, 5099, 5099))
        self.assertFalse(any(row["exists"] for row in result["locks"].values()))

    def test_known_5099_5100_gap(self):
        def delayed(staging, target):
            self.time = 5100
            return self.publish(staging, target)
        with patch.object(connect, "publish_exclusive_file", side_effect=delayed):
            result = self.run_connection()
        self.assertEqual(result["state"], "hold")
        self.assertEqual(result["terminal_attempt"]["publish_start_tick"], 5099)
        self.assertEqual(result["terminal_attempt"]["publish_end_tick"], 5100)
        self.assert_guarded_hold()

    def test_publish_crosses_fixed_deadline(self):
        def delayed(staging, target):
            self.publish(staging, target)
            self.time = 5101
        with patch.object(connect, "publish_exclusive_file", side_effect=delayed):
            result = self.run_connection()
        self.assertIn("expired during candidate publication", result["reason"])
        self.assert_guarded_hold()

    def test_revoke_read_crosses_fixed_deadline(self):
        def delayed(_now):
            self.time = 5100
        with patch.object(self.lease, "confirm_no_revoke", side_effect=delayed):
            result = self.run_connection()
        self.assertIn("during revoke check", result["reason"])
        self.assert_guarded_hold()

    def test_post_publication_clock_failure(self):
        def publish_then_fail(staging, target):
            self.publish(staging, target)
            r1.tick.side_effect = OSError("clock unavailable")
        with patch.object(connect, "publish_exclusive_file", side_effect=publish_then_fail):
            result = self.run_connection()
        self.assertIn("clock unavailable", result["reason"])
        self.assert_guarded_hold()

    def test_later_renew_cannot_hide_overrun(self):
        def delayed(staging, target):
            self.publish(staging, target)
            write_lease_frame(self.lease.dir, "lease.json", renew_frame(self.run_id, 2, issued_tick=5000))
            self.time = 5100
        with patch.object(connect, "publish_exclusive_file", side_effect=delayed):
            result = self.run_connection()
        self.assertEqual(result["terminal_attempt"]["lease"]["seq"], 1)
        self.assertEqual(result["terminal_attempt"]["lease"]["deadline_tick"], 5100)
        self.assert_guarded_hold()

    def test_revoke_during_publication(self):
        def revoked(staging, target):
            self.publish(staging, target)
            frame = {**renew_frame(self.run_id, 2), "kind": "revoke", "reason": "injected control EOF"}
            write_lease_frame(self.lease.dir, "revoke.json", frame)
        with patch.object(connect, "publish_exclusive_file", side_effect=revoked):
            result = self.run_connection()
        self.assertEqual(result["reason"], "injected control EOF")
        self.assertTrue(self.lease.controller.revoked)
        self.assert_guarded_hold()

    def test_candidate_publication_failure(self):
        with patch.object(connect, "publish_exclusive_file", side_effect=OSError("rename failed")):
            self.assertEqual(self.run_connection()["state"], "hold")
        self.assert_guarded_hold(candidate=False)

    def test_confirmation_write_failure(self):
        write = r1.exclusive_json
        def fail(path, data):
            if path.name == "terminal-confirmation.staging.json":
                raise OSError("fsync failed")
            return write(path, data)
        with patch.object(r1, "exclusive_json", side_effect=fail):
            self.assertIn("fsync failed", self.run_connection()["reason"])
        self.assert_guarded_hold()

    def test_crash_before_confirmation(self):
        def crash(staging, target):
            if target.name == r1.TERMINAL_CONFIRMATION:
                raise SystemExit("crash before confirmation publish")
            self.publish(staging, target)
        with patch.object(connect, "publish_exclusive_file", side_effect=crash):
            with self.assertRaises(SystemExit):
                self.run_connection()
        self.assertFalse((self.conn / "outcome.json").exists())
        self.assert_guarded_hold()

    def test_confirmation_cannot_authorize_missing_corrupt_or_altered_evidence(self):
        self.assertEqual(self.run_connection()["state"], "pass")
        path = self.conn / r1.TERMINAL_CONFIRMATION
        raw = path.read_bytes()
        path.unlink()
        self.assertEqual(self.recover()["state"], "hold")
        path.write_bytes(b"{")
        self.assertEqual(self.recover()["state"], "hold")
        proof = json.loads(raw)
        proof["candidate"]["sha256"] = "0" * 64
        path.write_text(json.dumps(proof))
        self.assertEqual(self.recover()["state"], "hold")
        path.write_bytes(raw)
        candidate = self.conn / r1.CONNECTOR_CANDIDATE
        replacement = self.conn / "replacement"
        replacement.write_bytes(candidate.read_bytes())
        replacement.replace(candidate)
        self.assertEqual(self.recover()["state"], "hold")

    def test_confirmation_may_be_saved_after_fixed_deadline(self):
        def slow_confirmation(staging, target):
            if target.name == r1.TERMINAL_CONFIRMATION:
                self.time = 5200
                self.lease.controller.revoke("result collection disconnected", self.time)
            self.publish(staging, target)
        with patch.object(connect, "publish_exclusive_file", side_effect=slow_confirmation):
            result = self.run_connection()
        self.assertEqual(result, self.recover())
        self.assertEqual(result["state"], "pass")
        self.assertEqual(result["terminal_confirmation"]["revoke_checked_tick"], 5099)


if __name__ == "__main__":
    unittest.main(verbosity=2)
