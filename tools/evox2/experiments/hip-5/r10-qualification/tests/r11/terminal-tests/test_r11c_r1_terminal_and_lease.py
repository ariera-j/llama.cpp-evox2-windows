"""Comprehensive offline verification for HIP-5B-3B-R11C-R1.

Exercises real reserve(), live(), run_connection(), interpret_run_outcome() / recover,
ExternalLeaseController, FileLeaseChannel, ControlHeartbeatSession, and ssh_control_driver.
"""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

WORK = Path(__file__).resolve().parents[1]
CANDIDATE = WORK / "candidate-source"
R11C_FIXTURES = WORK / "r11c-extracted" / "tests" / "fixtures"

sys.path.insert(0, str(CANDIDATE / "live"))
sys.path.insert(0, str(CANDIDATE / "r1"))

import connect
from external_lease import (
    CONTROL_HEARTBEAT_SCHEMA,
    EXTERNAL_LEASE_EXPIRY_MS,
    EXTERNAL_LEASE_SCHEMA,
    ControlHeartbeatSession,
    ExternalLeaseController,
    FileLeaseChannel,
    write_lease_frame,
)
import run_pp as r1
import ssh_control_driver
from supervisor import GIB, Gate, Identity, PHASES

REC_FIXTURE = json.loads((R11C_FIXTURES / "recovery.json").read_text(encoding="utf-8"))
CURSORS = REC_FIXTURE["cursors"]
BINDING = REC_FIXTURE["binding"]
IDENTITY = Identity(**REC_FIXTURE["identity"])
MEMORY = {
    "device_required": 2, "host_required": 1, "arena": 1,
    "device_runtime_reserve": 1, "pool_reserve": 1, "blas_reserve": 1,
}
TOKEN = "a1b2c3d4" * 8
GEN = "gen-r11c-r1-00001"
NONCE1 = "1122334455667788"
NONCE2 = "8877665544332211"


def renew_frame(run_id, seq, *, gen=GEN, token=TOKEN, issued_tick=100):
    return {
        "schema": EXTERNAL_LEASE_SCHEMA,
        "kind": "renew",
        "run_id": run_id,
        "generation": gen,
        "token": token,
        "seq": seq,
        "issued_tick": issued_tick,
    }


def make_r1_candidate_outcome(*, state="candidate_pass", candidate_state="pass",
                              mode=r1.LEGACY_EXTERNAL_MODE, census_ok=False):
    doc = {
        "state": state,
        "candidate_state": candidate_state,
        "final_authority": "connector",
        "admission_lock_deferred": True,
        "reason": None,
        "process_released": True,
        "post_clean": True,
        "recovery_points": 3,
        "external_control_lost": False,
        "module_evidence_mode": mode,
        "audit_failure_class": None,
        "internal_census_verified": census_ok,
        "census_sha256": ("a" * 64) if census_ok else None,
    }
    return doc


def recover_cli(root, run_id):
    buf = io.StringIO()
    with patch.object(sys, "argv", ["run_pp.py", "recover", str(root), run_id]), redirect_stdout(buf):
        rc = r1.main()
    return rc, json.loads(buf.getvalue())


def clean_sources():
    return SimpleNamespace(
        start=lambda: None,
        close=lambda: [{"name": "gpu-host", "released": True, "exit": 0, "shutdown_audit_ok": True}],
    )


def obs_frames(gate, context, now):
    channels = {name: {"before": c, "after": c, "oldest": 1, "status": "ok", "count": 0, "records": []}
                for name, c in CURSORS.items()}
    for frame in (
        {"kind": "ram", "available": 32 * GIB, "limit": 64 * GIB, "commit": 16 * GIB},
        {"kind": "events", "channels": channels},
        {"kind": "gpu", **BINDING, "budget": GIB, "usage": 0, "hip_free": GIB, "dedicated": 0, "shared": 0},
    ):
        r1.apply_frame(gate, dict(frame, capture=now), now, context)


def pres_frame(gate, context, now):
    r1.apply_frame(gate, {"kind": "presence", "capture": now, "competitors": [], "named_events": []}, now, context)


class TerminalCommitAndLockTests(unittest.TestCase):
    def _make_channel(self, root, run_id, issued_tick=100, now=100):
        lease_dir = root / f"{run_id}.lease-control"
        lease_dir.mkdir(exist_ok=True)
        ctrl = ExternalLeaseController(run_id, GEN, TOKEN, expiry_ms=5000, created_tick=0)
        ctrl.renew(renew_frame(run_id, 1, issued_tick=issued_tick), now)
        return FileLeaseChannel(lease_dir, ctrl)

    def _start_r1_candidate(self, root, run_id, *, outcome_doc=None, write_outcome=True,
                            release_early=False, exit_code=0):
        def start(_log, token):
            with patch.object(r1.os, "getppid", return_value=os.getpid()):
                d = r1.reserve(root, run_id, token)
            if write_outcome:
                r1.exclusive_json(d / "outcome.json", outcome_doc or make_r1_candidate_outcome())
            if release_early:
                (root / r1.ADMISSION_LOCK).unlink()
            return SimpleNamespace(
                close_input=lambda: None,
                join=lambda _t: exit_code,
                stdout_error=None,
                stderr=SimpleNamespace(error=None),
            )
        return start

    def test_01_normal_pass_releases_both_locks_and_recover_agrees(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = "r11cr1-pass"
            chan = self._make_channel(root, run_id)
            cap = {"run_id": run_id, "wall_ms": 60000, "event_cursors": CURSORS,
                   "module_evidence_mode": r1.INTERNAL_CENSUS_MODE}
            doc = make_r1_candidate_outcome(mode=r1.INTERNAL_CENSUS_MODE, census_ok=True)
            link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
            with patch.object(connect, "drive", return_value=(link, None)), \
                 patch.object(r1, "tick", return_value=200):
                res = connect.run_connection(
                    root, cap, lambda _log: clean_sources(),
                    self._start_r1_candidate(root, run_id, outcome_doc=doc),
                    external_lease=chan,
                )
            self.assertEqual(res["state"], "pass")
            self.assertEqual(res["r1_candidate_state"], "candidate_pass")
            self.assertFalse((root / r1.ADMISSION_LOCK).exists())
            self.assertFalse((root / r1.CONNECTION_LOCK).exists())
            r1_out = json.loads((root / run_id / "outcome.json").read_text(encoding="utf-8"))
            self.assertEqual(r1_out["state"], "candidate_pass")
            rc, rec = recover_cli(root, run_id)
            self.assertEqual(rc, 0)
            self.assertEqual(rec["state"], "pass")
            self.assertEqual(rec["authority"], "connector_outcome")

    def test_02_real_r1_live_defers_admission_lock_under_connection_token(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = "r11cr1-real-r1"
            worker_script = r1.ROOT / "qualification_worker.py"
            created_worker = False
            if not worker_script.exists():
                worker_script.write_text(
                    "import json, pathlib, sys\n"
                    "run_id, work, _ = sys.argv[1], pathlib.Path(sys.argv[2]), sys.argv[3]\n"
                    "work.mkdir(parents=True, exist_ok=True)\n"
                    "(work / 'qualification.json').write_text(json.dumps({'kind': 'harmless-cpu-v1'}))\n",
                    encoding="utf-8",
                )
                created_worker = True
            try:
                lock = connect.ConnectionLock(root, run_id)
                cap = {
                    "qualification": "harmless-cpu-v1",
                    "run_id": run_id,
                    "process_index": 1,
                    "delay_ms": 0,
                    "worker_sha256": r1.digest(worker_script),
                    "wall_ms": 5000,
                    "binding": BINDING,
                    "event_cursors": CURSORS,
                    "plan": {"plan": {"memory": MEMORY}},
                }
                # Patch Gate to reach pass cleanly without spawning real observer pipes
                def fake_apply(gate, frame, now, ctx):
                    gate.state = "pass"
                    gate.release_tick = now
                    gate.post_clean = True
                    gate.recovered = 3

                def fake_input(inbox):
                    inbox.put((r1.tick(), b'{"kind":"dummy"}\n'))

                with patch.object(r1.os, "getppid", return_value=os.getpid()), \
                     patch.object(r1, "input_reader", side_effect=fake_input), \
                     patch.object(r1, "apply_frame", side_effect=fake_apply):
                    out = r1.live(cap, root, qualification=True, connection_token=lock.token)
                self.assertEqual(out["state"], "candidate_pass")
                self.assertEqual(out["candidate_state"], "pass")
                self.assertEqual(out["final_authority"], "connector")
                self.assertTrue(out["admission_lock_deferred"])
                # Critical: R1 MUST NOT release admission lock under connection_token
                self.assertTrue((root / r1.ADMISSION_LOCK).exists())
                # And recover MUST NOT report pass before connector commits
                rc, rec = recover_cli(root, run_id)
                self.assertEqual(rc, 0)
                self.assertEqual(rec["state"], "hold")
                self.assertEqual(rec["authority"], "connector_unconfirmed")
            finally:
                if created_worker and worker_script.exists():
                    worker_script.unlink()

    def test_03_lease_expiry_between_r1_and_connector_preserves_both_locks(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = "r11cr1-lease-gap"
            chan = self._make_channel(root, run_id, issued_tick=100, now=100)
            cap = {"run_id": run_id, "wall_ms": 60000, "event_cursors": CURSORS}
            link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
            with patch.object(connect, "drive", return_value=(link, None)), \
                 patch.object(r1, "tick", return_value=5100):
                res = connect.run_connection(
                    root, cap, lambda _log: clean_sources(),
                    self._start_r1_candidate(root, run_id),
                    external_lease=chan,
                )
            self.assertEqual(res["state"], "hold")
            self.assertIn("expired", res["reason"])
            self.assertTrue((root / r1.ADMISSION_LOCK).exists())
            self.assertTrue((root / r1.CONNECTION_LOCK).exists())
            r1_out = json.loads((root / run_id / "outcome.json").read_text(encoding="utf-8"))
            self.assertEqual(r1_out["state"], "candidate_pass")
            rc, rec = recover_cli(root, run_id)
            self.assertEqual(rc, 0)
            self.assertEqual(rec["state"], "hold")

    def test_04_final_summary_write_failure_preserves_both_locks(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = "r11cr1-sum-fail"
            chan = self._make_channel(root, run_id)
            cap = {"run_id": run_id, "wall_ms": 60000, "event_cursors": CURSORS}
            link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
            orig_write = r1.exclusive_json

            def inject(path, val):
                if path.name == "external-lease-summary.json":
                    raise OSError("injected disk full")
                return orig_write(path, val)

            with patch.object(connect, "drive", return_value=(link, None)), \
                 patch.object(r1, "exclusive_json", side_effect=inject), \
                 patch.object(r1, "tick", return_value=200):
                res = connect.run_connection(
                    root, cap, lambda _log: clean_sources(),
                    self._start_r1_candidate(root, run_id),
                    external_lease=chan,
                )
            self.assertEqual(res["state"], "hold")
            self.assertIn("summary write", res["reason"])
            self.assertTrue((root / r1.ADMISSION_LOCK).exists())
            self.assertTrue((root / r1.CONNECTION_LOCK).exists())
            rc, rec = recover_cli(root, run_id)
            self.assertEqual(rc, 0)
            self.assertEqual(rec["state"], "hold")

    def test_05_missing_corrupt_or_legacy_r1_candidate_rejected_both_locks_preserved(self):
        for label, write_outcome, raw_bytes, release_early in (
            ("missing", False, None, False),
            ("corrupt", False, b"{corrupt", False),
            ("legacy_pass_no_defer", True, None, False),
            ("premature_admission_release", True, None, True),
        ):
            with self.subTest(label=label), TemporaryDirectory() as tmp:
                root = Path(tmp)
                run_id = f"r11cr1-{label}"
                cap = {"run_id": run_id, "wall_ms": 60000, "event_cursors": CURSORS}
                link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
                doc = {"state": "pass", "process_released": True} if label == "legacy_pass_no_defer" else make_r1_candidate_outcome()

                def start(_log, token):
                    with patch.object(r1.os, "getppid", return_value=os.getpid()):
                        d = r1.reserve(root, run_id, token)
                    if raw_bytes is not None:
                        (d / "outcome.json").write_bytes(raw_bytes)
                    elif write_outcome:
                        r1.exclusive_json(d / "outcome.json", doc)
                    if release_early:
                        (root / r1.ADMISSION_LOCK).unlink()
                    return SimpleNamespace(close_input=lambda: None, join=lambda _t: 0,
                                           stdout_error=None, stderr=SimpleNamespace(error=None))

                with patch.object(connect, "drive", return_value=(link, None)):
                    res = connect.run_connection(root, cap, lambda _log: clean_sources(), start)
                self.assertEqual(res["state"], "hold")
                self.assertTrue((root / r1.CONNECTION_LOCK).exists())
                if not release_early:
                    self.assertTrue((root / r1.ADMISSION_LOCK).exists())
                rc, rec = recover_cli(root, run_id)
                self.assertEqual(rc, 0)
                self.assertEqual(rec["state"], "hold")

    def test_06_observer_shutdown_audit_failure_preserves_both_locks(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = "r11cr1-obs-fail"
            cap = {"run_id": run_id, "wall_ms": 60000, "event_cursors": CURSORS}
            bad_sources = SimpleNamespace(
                start=lambda: None,
                close=lambda: [{"name": "gpu-host", "released": True, "exit": 0, "shutdown_audit_ok": False}],
            )
            link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
            with patch.object(connect, "drive", return_value=(link, None)):
                res = connect.run_connection(
                    root, cap, lambda _log: bad_sources,
                    self._start_r1_candidate(root, run_id),
                )
            self.assertEqual(res["state"], "hold")
            self.assertTrue((root / r1.ADMISSION_LOCK).exists())
            self.assertTrue((root / r1.CONNECTION_LOCK).exists())

    def test_07_final_outcome_publish_failure_preserves_both_locks(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = "r11cr1-pub-fail"
            cap = {"run_id": run_id, "wall_ms": 60000, "event_cursors": CURSORS}
            link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
            with patch.object(connect, "drive", return_value=(link, None)), \
                 patch.object(connect, "publish_exclusive_file", side_effect=OSError("injected rename fail")):
                res = connect.run_connection(
                    root, cap, lambda _log: clean_sources(),
                    self._start_r1_candidate(root, run_id),
                )
            self.assertEqual(res["state"], "hold")
            self.assertIn("injected rename fail", res["reason"])
            self.assertTrue((root / r1.ADMISSION_LOCK).exists())
            self.assertTrue((root / r1.CONNECTION_LOCK).exists())
            self.assertFalse((root / f"{run_id}.connection" / "outcome.staging.json").exists())

    def test_08_disconnect_immediately_before_commit_point_holds_both_locks(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = "r11cr1-pre-commit-cut"
            chan = self._make_channel(root, run_id, issued_tick=100, now=100)
            cap = {"run_id": run_id, "wall_ms": 60000, "event_cursors": CURSORS}
            link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
            # Poll sequence: 1) post-cleanup poll -> 200 (ok), 2) pre-summary poll -> 300 (ok),
            # 3) post-staging / pre-publish poll -> 5100 (EXPIRED!)
            ticks = iter([200, 300, 5100])
            with patch.object(connect, "drive", return_value=(link, None)), \
                 patch.object(r1, "tick", side_effect=lambda: next(ticks)):
                res = connect.run_connection(
                    root, cap, lambda _log: clean_sources(),
                    self._start_r1_candidate(root, run_id),
                    external_lease=chan,
                )
            self.assertEqual(res["state"], "hold")
            self.assertIn("expired", res["reason"])
            self.assertTrue((root / r1.ADMISSION_LOCK).exists())
            self.assertTrue((root / r1.CONNECTION_LOCK).exists())
            self.assertFalse((root / f"{run_id}.connection" / "outcome.staging.json").exists())
            conn_out = json.loads((root / f"{run_id}.connection" / "outcome.json").read_text(encoding="utf-8"))
            self.assertEqual(conn_out["state"], "hold")
            rc, rec = recover_cli(root, run_id)
            self.assertEqual(rc, 0)
            self.assertEqual(rec["state"], "hold")

    def test_09_disconnect_after_commit_point_distinguished_as_pass(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = "r11cr1-post-commit-cut"
            chan = self._make_channel(root, run_id, issued_tick=100, now=100)
            cap = {"run_id": run_id, "wall_ms": 60000, "event_cursors": CURSORS}
            link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
            with patch.object(connect, "drive", return_value=(link, None)), \
                 patch.object(r1, "tick", return_value=200):
                res = connect.run_connection(
                    root, cap, lambda _log: clean_sources(),
                    self._start_r1_candidate(root, run_id),
                    external_lease=chan,
                )
            self.assertEqual(res["state"], "pass")
            # Simulate later SSH disconnect / lease expiry during result retrieval
            chan.controller.revoke("external launcher exit", 5500)
            rc, rec = recover_cli(root, run_id)
            self.assertEqual(rc, 0)
            self.assertEqual(rec["state"], "pass")
            self.assertEqual(rec["terminal_commit_point"], "terminal_confirmation_publish")

    def test_10_admission_lock_release_failure_preserves_connection_lock(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = "r11cr1-adm-rel-fail"
            cap = {"run_id": run_id, "wall_ms": 60000, "event_cursors": CURSORS}
            link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
            with patch.object(connect, "drive", return_value=(link, None)), \
                 patch.object(connect, "release_admission_lock", side_effect=OSError("EBUSY")):
                res = connect.run_connection(
                    root, cap, lambda _log: clean_sources(),
                    self._start_r1_candidate(root, run_id),
                )
            self.assertEqual(res["state"], "hold")
            self.assertEqual(res["authority"], "connector_lock_release_hold")
            self.assertFalse(res["lock_cleanup"]["partial_release"])
            self.assertTrue(res["lock_cleanup"]["admission_exists"])
            self.assertTrue(res["lock_cleanup"]["connection_exists"])
            self.assertTrue((root / r1.ADMISSION_LOCK).exists())
            self.assertTrue((root / r1.CONNECTION_LOCK).exists())
            self.assertTrue((root / f"{run_id}.connection" / "lock-release-hold.json").exists())
            rc, rec = recover_cli(root, run_id)
            self.assertEqual(rc, 0)
            self.assertEqual(rec["state"], "hold")

    def test_11_connection_lock_release_failure_reports_partial_release_truthfully_and_blocks_relaunch(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = "r11cr1-conn-rel-fail"
            cap = {"run_id": run_id, "wall_ms": 60000, "event_cursors": CURSORS}
            link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
            with patch.object(connect, "drive", return_value=(link, None)), \
                 patch.object(connect.ConnectionLock, "release", side_effect=OSError("EACCES")):
                res = connect.run_connection(
                    root, cap, lambda _log: clean_sources(),
                    self._start_r1_candidate(root, run_id),
                )
            self.assertEqual(res["state"], "hold")
            self.assertTrue(res["lock_cleanup"]["partial_release"])
            self.assertTrue(res["lock_cleanup"]["admission_released"])
            self.assertFalse(res["lock_cleanup"]["connection_released"])
            # Must NOT recreate admission lock and must NOT falsely claim both locks exist
            self.assertFalse(res["lock_cleanup"]["admission_exists"])
            self.assertTrue(res["lock_cleanup"]["connection_exists"])
            self.assertFalse((root / r1.ADMISSION_LOCK).exists())
            self.assertTrue((root / r1.CONNECTION_LOCK).exists())
            rc, rec = recover_cli(root, run_id)
            self.assertEqual(rc, 0)
            self.assertEqual(rec["state"], "hold")
            # Next run with a NEW run_id MUST be rejected due to residual connection lock
            next_cap = {"run_id": "r11cr1-next-run", "wall_ms": 60000, "event_cursors": CURSORS}
            with self.assertRaisesRegex(ValueError, "prior run or admission lock"):
                connect.run_connection(root, next_cap, lambda _log: clean_sources(),
                                       self._start_r1_candidate(root, "r11cr1-next-run"))

    def test_12_crash_between_two_lock_releases_detected_by_recover_and_blocks_relaunch(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = "r11cr1-crash-mid-release"
            cap = {"run_id": run_id, "wall_ms": 60000, "event_cursors": CURSORS}
            link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
            with patch.object(connect, "drive", return_value=(link, None)), \
                 patch.object(connect.ConnectionLock, "release", side_effect=SystemExit("injected crash")):
                with self.assertRaises(SystemExit):
                    connect.run_connection(root, cap, lambda _log: clean_sources(),
                                           self._start_r1_candidate(root, run_id))
            self.assertFalse((root / r1.ADMISSION_LOCK).exists())
            self.assertTrue((root / r1.CONNECTION_LOCK).exists())
            rc, rec = recover_cli(root, run_id)
            self.assertEqual(rc, 0)
            self.assertEqual(rec["state"], "hold")
            self.assertEqual(rec["authority"], "connector_post_commit_cleanup_incomplete")
            self.assertEqual(rec["terminal_commit_state"], "pass")
            next_cap = {"run_id": "r11cr1-after-crash", "wall_ms": 60000, "event_cursors": CURSORS}
            with self.assertRaisesRegex(ValueError, "prior run or admission lock"):
                connect.run_connection(root, next_cap, lambda _log: clean_sources(),
                                       self._start_r1_candidate(root, "r11cr1-after-crash"))

    def test_13_lock_tampering_or_replacement_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = "r11cr1-tamper"
            cap = {"run_id": run_id, "wall_ms": 60000, "event_cursors": CURSORS}
            link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)

            def start_tampered(_log, token):
                with patch.object(r1.os, "getppid", return_value=os.getpid()):
                    d = r1.reserve(root, run_id, token)
                r1.exclusive_json(d / "outcome.json", make_r1_candidate_outcome())
                # Replace admission lock with foreign token
                adm = root / r1.ADMISSION_LOCK
                adm.unlink()
                r1.exclusive_json(adm, {"run_id": run_id, "connection_token": "foreign", "owner_mode": "connector_deferred"})
                return SimpleNamespace(close_input=lambda: None, join=lambda _t: 0,
                                       stdout_error=None, stderr=SimpleNamespace(error=None))

            with patch.object(connect, "drive", return_value=(link, None)):
                res = connect.run_connection(root, cap, lambda _log: clean_sources(), start_tampered)
            self.assertEqual(res["state"], "hold")
            self.assertIn("admission lock ownership", res["reason"])
            self.assertTrue((root / r1.ADMISSION_LOCK).exists())
            self.assertTrue((root / r1.CONNECTION_LOCK).exists())

    def test_14_recover_is_strictly_readonly_and_does_not_mutate_hold(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = "r11cr1-ro"
            chan = self._make_channel(root, run_id, issued_tick=100, now=100)
            cap = {"run_id": run_id, "wall_ms": 60000, "event_cursors": CURSORS}
            link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
            with patch.object(connect, "drive", return_value=(link, None)), \
                 patch.object(r1, "tick", return_value=5100):
                connect.run_connection(
                    root, cap, lambda _log: clean_sources(),
                    self._start_r1_candidate(root, run_id),
                    external_lease=chan,
                )
            files = [
                root / run_id / "outcome.json",
                root / f"{run_id}.connection" / "outcome.json",
                root / f"{run_id}.connection" / "external-lease-summary.json",
                root / r1.ADMISSION_LOCK,
                root / r1.CONNECTION_LOCK,
            ]
            before = [p.read_bytes() for p in files]
            rc, rec = recover_cli(root, run_id)
            after = [p.read_bytes() for p in files]
            self.assertEqual(rc, 0)
            self.assertEqual(rec["state"], "hold")
            self.assertEqual(before, after)

    def test_15_standalone_non_connector_path_preserved(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = "r11cr1-standalone"
            d = r1.reserve(root, run_id, None)
            self.assertEqual(json.loads((root / r1.ADMISSION_LOCK).read_text()), {"run_id": run_id})
            rc, rec = recover_cli(root, run_id)
            self.assertEqual(rc, 0)
            self.assertEqual(rec, {"state": "in_progress_or_unconfirmed"})
            r1.exclusive_json(d / "outcome.json", {"state": "pass", "process_released": True})
            rc2, rec2 = recover_cli(root, run_id)
            self.assertEqual(rc2, 0)
            self.assertEqual(rec2["state"], "pass")


class OuterControlHeartbeatTests(unittest.TestCase):
    def _ack_line(self, ch, **overrides):
        frame = {
            "schema": CONTROL_HEARTBEAT_SCHEMA,
            "kind": "ack",
            "run_id": ch["run_id"],
            "generation": ch["generation"],
            "seq": ch["seq"],
            "nonce": ch["nonce"],
            "echo_issued_tick": ch["issued_tick"],
        }
        frame.update(overrides)
        return json.dumps(frame)

    def test_16_heartbeat_normal_renewal_binds_to_issued_tick(self):
        hb = ControlHeartbeatSession("hb-ok", GEN, TOKEN, expiry_ms=5000, created_tick=1000)
        ctrl = ExternalLeaseController("hb-ok", GEN, TOKEN, expiry_ms=5000, created_tick=1000)
        ch1 = hb.issue_challenge(1100, NONCE1)
        renew1 = hb.accept_ack(self._ack_line(ch1), 1250)
        self.assertEqual(renew1["issued_tick"], 1100)
        ctrl.renew(renew1, 1250)
        self.assertEqual(ctrl.deadline_tick, 6100)
        ch2 = hb.issue_challenge(2100, NONCE2)
        renew2 = hb.accept_ack(self._ack_line(ch2), 2200)
        self.assertEqual(renew2["issued_tick"], 2100)
        ctrl.renew(renew2, 2200)
        self.assertEqual(ctrl.deadline_tick, 7100)

    def test_17_launcher_alive_but_control_signal_stops_expires_within_5000ms(self):
        hb = ControlHeartbeatSession("hb-drop", GEN, TOKEN, expiry_ms=5000, created_tick=1000)
        ctrl = ExternalLeaseController("hb-drop", GEN, TOKEN, expiry_ms=5000, created_tick=1000)
        ch1 = hb.issue_challenge(1000, NONCE1)
        ctrl.renew(hb.accept_ack(self._ack_line(ch1), 1050), 1050)
        # Control signal stops, no EOF arrives; launcher survives and keeps polling
        hb.issue_challenge(2000, NONCE2)
        self.assertFalse(hb.check_expired(5999))
        self.assertTrue(ctrl.check(5999)[0])
        self.assertTrue(hb.check_expired(6000))
        ok, reason = ctrl.check(6000)
        self.assertFalse(ok)
        self.assertEqual(reason, "external lease expired")

    def test_18_delayed_replayed_queued_foreign_acks_rejected(self):
        hb = ControlHeartbeatSession("hb-bad", GEN, TOKEN, expiry_ms=5000, max_ack_rtt_ms=2000, created_tick=1000)
        ch1 = hb.issue_challenge(1000, NONCE1)
        # Delayed RTT > 2000ms
        with self.assertRaisesRegex(ValueError, "delayed"):
            hb.accept_ack(self._ack_line(ch1), 3001)
        # Foreign run_id, generation, wrong seq, wrong nonce, wrong echo_issued_tick
        for bad in (
            {"run_id": "other"},
            {"generation": "gen-other-9999999"},
            {"seq": 99},
            {"nonce": NONCE2},
            {"echo_issued_tick": 999},
        ):
            with self.assertRaisesRegex(ValueError, "stale, replayed, or foreign"):
                hb.accept_ack(self._ack_line(ch1, **bad), 1100)
        # Valid ack succeeds
        hb.accept_ack(self._ack_line(ch1), 1100)
        # Replay of ch1 after consumption is rejected
        with self.assertRaisesRegex(ValueError, "unsolicited"):
            hb.accept_ack(self._ack_line(ch1), 1200)
        # Issue ch2; buffered old ack for ch1 is rejected
        ch2 = hb.issue_challenge(2000, NONCE2)
        with self.assertRaisesRegex(ValueError, "stale, replayed, or foreign"):
            hb.accept_ack(self._ack_line(ch1), 2050)
        # Valid ch2 ack succeeds
        renew2 = hb.accept_ack(self._ack_line(ch2), 2050)
        self.assertEqual(renew2["seq"], 2)

    def test_19_initial_grant_timeout_and_no_resurrection(self):
        hb = ControlHeartbeatSession("hb-init", GEN, TOKEN, expiry_ms=5000, created_tick=1000)
        with self.assertRaisesRegex(ValueError, "expired"):
            hb.issue_challenge(6000, NONCE1)
        self.assertTrue(hb.stopped)
        with self.assertRaisesRegex(ValueError, "expired"):
            hb.issue_challenge(6100, NONCE2)

    def test_20_stop_prevents_new_start_and_preserves_recovery_and_true_internal_eof(self):
        # Outer cut -> 3 recovery points + HOLD
        journal = []
        gate = Gate(MEMORY, BINDING, CURSORS, IDENTITY.ppid, 60000, lambda e, **f: journal.append((e, f)))
        ctx = {}
        obs_frames(gate, ctx, 1000)
        pres_frame(gate, ctx, 1000)
        r1.apply_frame(gate, {"kind": "lease", "capture": 1000}, 1000, ctx)
        r1.apply_frame(gate, {"kind": "start"}, 1000, ctx)
        gate.bind(IDENTITY, 1000)
        gate.start_marker(IDENTITY.pid, IDENTITY.filetime, 1000)
        for ph in (*PHASES, "complete"):
            gate.worker_phase(ph, 1000, 1000)
        r1.apply_frame(gate, {"kind": "external_stop", "reason": "external lease expired", "capture": 1100}, 1100, ctx)
        gate.released(1101, 1)
        for off in range(250, 5251, 250):
            now = 1101 + off
            gate.tick(now, connected=True)
            if gate.state == "hold":
                break
            obs_frames(gate, ctx, now)
            pres_frame(gate, ctx, now)
        gate.finalize(1101 + 5250, True)
        self.assertEqual(gate.state, "hold")
        self.assertEqual(gate.recovered, 3)
        self.assertTrue(gate.post_clean)

        # True internal EOF -> 0 recovery points + HOLD
        gate2 = Gate(MEMORY, BINDING, CURSORS, IDENTITY.ppid, 60000, lambda e, **f: None)
        ctx2 = {}
        obs_frames(gate2, ctx2, 1000)
        pres_frame(gate2, ctx2, 1000)
        r1.apply_frame(gate2, {"kind": "lease", "capture": 1000}, 1000, ctx2)
        r1.apply_frame(gate2, {"kind": "start"}, 1000, ctx2)
        gate2.bind(IDENTITY, 1000)
        gate2.tick(1100, connected=False)
        gate2.released(1101, 1)
        gate2.tick(1351, connected=False)
        self.assertEqual(gate2.state, "hold")
        self.assertEqual(gate2.recovered, 0)
        self.assertFalse(gate2.post_clean)

    def test_21_ssh_control_driver_e2e_challenge_ack(self):
        fake_launcher = (
            "import json, sys\n"
            "for seq in (1, 2):\n"
            "    ch = {'schema':'pp-a0-control-hb-v1','kind':'challenge','run_id':'drv-1',"
            "'generation':'gen-drv-00000001','seq':seq,'nonce':'0123456789abcdef','issued_tick':1000*seq}\n"
            "    print(json.dumps(ch), flush=True)\n"
            "    line = sys.stdin.readline()\n"
            "    ack = json.loads(line)\n"
            "    assert ack['kind'] == 'ack' and ack['seq'] == seq and ack['echo_issued_tick'] == 1000*seq\n"
            "print('{\"state\":\"pass\"}', flush=True)\n"
        )
        out_buf = io.BytesIO()
        rc = ssh_control_driver.run_driver(
            [sys.executable, "-c", fake_launcher],
            suppress_challenges=True,
            stdout_sink=out_buf,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out_buf.getvalue().decode("utf-8").strip()), {"state": "pass"})

    def test_22_invoke_pp_connection_ps1_static_contract(self):
        ps1 = CANDIDATE / "live" / "Invoke-PpConnection.ps1"
        raw = ps1.read_bytes()
        text = raw.decode("utf-8-sig")
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn("$input", text.lower())
        self.assertNotIn("readtoend", text.lower())
        self.assertIn("pp-a0-control-hb-v1", text)
        self.assertIn("stdin_challenge", text)
        self.assertIn("Evox2BoundedStdinReader", text)
        self.assertIn("Stopwatch.StartNew()", text)
        self.assertIn("$recover 'recover' $Root $runId", text)
        self.assertIn("$connExited -and $connExitCode -eq 0", text)
        self.assertIn("CreateProcessW", text)
        self.assertIn("ExactSpelling = true", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
