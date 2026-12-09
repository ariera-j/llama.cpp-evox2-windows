"""Faults specific to the R2B shutdown and final-observation fixes."""

import ast
import os
from queue import Queue
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import test_r11d_2_r2a_plan_b as plan_b

connect = plan_b.connect
r1 = plan_b.r1


class ReviewTests(unittest.TestCase):
    def test_shutdown_evidence_write_fault_holds_for_either_observer(self):
        for failing in ("gpu-host", "pmode"):
            with self.subTest(observer=failing), TemporaryDirectory() as tmp:
                root = Path(tmp)
                run_id = "r2b-audit-write-fault"
                lease_dir = root / f"{run_id}.lease-control"
                lease_dir.mkdir()
                ctrl = plan_b.ExternalLeaseController(
                    run_id, plan_b.GEN, plan_b.TOKEN, expiry_ms=5000, created_tick=0
                )
                ctrl.renew(plan_b.renew_frame(run_id, 1), 100)
                channel = plan_b.FileLeaseChannel(lease_dir, ctrl)
                cap = {"run_id": run_id, "wall_ms": 60000, "event_cursors": plan_b.CURSORS,
                       "binding": plan_b.BINDING, "module_evidence_mode": r1.INTERNAL_CENSUS_MODE}
                link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
                audit = {"ok": True, "matched_startup": True, "boot": {"filetime": plan_b.BINDING["boot"]}}

                def make_sources(log):
                    sources = connect.WindowsSources.__new__(connect.WindowsSources)
                    sources.log, sources.capsule = log, cap
                    sources.start = lambda: None
                    sources.active = {}
                    sources.children = []
                    for name in ("gpu-host", "pmode"):
                        child = Mock(name=name)
                        child.name = name
                        child.pending = None
                        child.process.poll.return_value = None
                        child.failed.is_set.return_value = False
                        child.received.empty.return_value = True
                        child.response.return_value = ({"kind": "closed", "shutdown_audit": audit}, 200)
                        child.diagnostic_summary.return_value = {}
                        sources.children.append(child)
                    return sources

                def start_sup(_log, token):
                    with patch.object(r1.os, "getppid", return_value=os.getpid()):
                        stage = r1.reserve(root, run_id, token)
                    r1.exclusive_json(stage / "outcome.json", plan_b.make_r1_candidate_outcome())
                    return SimpleNamespace(close_input=lambda: None, join=lambda _t: 0,
                                           stdout_error=None, stderr=SimpleNamespace(error=None))

                write_json = r1.exclusive_json

                def fail_one(path, doc):
                    if path.name == f"{failing}-shutdown-audit.json":
                        self.assertEqual(doc, audit)
                        raise OSError("injected shutdown evidence write failure")
                    return write_json(path, doc)

                with patch.object(connect, "drive", return_value=(link, None)), \
                     patch.object(connect, "close_owned", side_effect=lambda child, _: {
                         "name": child.name, "released": True, "exit": 0
                     }), patch.object(r1, "tick", return_value=200), \
                     patch.object(r1, "exclusive_json", side_effect=fail_one):
                    result = connect.run_connection(root, cap, make_sources, start_sup, external_lease=channel)
                self.assertEqual(result["state"], "hold")
                self.assertIn("shutdown audit unconfirmed", result["reason"])
                self.assertTrue((root / r1.ADMISSION_LOCK).is_file())
                self.assertTrue((root / r1.CONNECTION_LOCK).is_file())
                self.assertFalse(list(root.rglob("terminal-confirmation.json")))
                status, recovered = plan_b.recover_cli(root, run_id)
                self.assertEqual((status, recovered["state"]), (0, "hold"))

    def test_final_sample_never_reissues_after_slow_accepted_response(self):
        # Load the real check function without executing the diagnostic CLI.
        path = plan_b.CANDIDATE / "diagnostic" / "single-probe.py"
        parsed = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        node = next(node for node in parsed.body if isinstance(node, ast.FunctionDef) and node.name == "check")
        for cutoff, reissue in ((999, False), (1000, True)):
            with self.subTest(cutoff=cutoff):
                child = Mock()
                child.pending = 1000
                raw = plan_b.make_pmode_raw_frame(1000, 2450)

                def response(_now, timeout):
                    self.assertEqual(timeout, 2500)
                    child.pending = None
                    return raw, 2500

                child.response.side_effect = response
                env = dict(guard=Mock(), tick=lambda: 2500, ram_frames=Queue(),
                           ram={"capture": 2500, "available": 32, "limit": 32, "commit": 0},
                           require=plan_b.adapters.require, fresh=plan_b.connect.fresh, GAPS=plan_b.GAPS,
                           presence_started=False, pmode_started=True, pmode_child=child,
                           adapters=plan_b.adapters, binding=plan_b.GPU_BINDING, pmode_last=None,
                           pmode_state_write=None, pmode_captured_at=None,
                           pmode_due=2400, state={"pmode_samples": []})
                exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), env)
                env["check"](16, final_pmode_after=cutoff)
                self.assertEqual(env["pmode_last"], 1000)
                self.assertEqual(child.request.call_count, int(reissue))
