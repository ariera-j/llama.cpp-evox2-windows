"""Offline regression and simulation tests for PMODE-FRESHNESS-1.

Distinguishes:
1. Real Python module tests (connect.py, adapters.py, supervisor.py)
2. Python state-machine simulation of PModeTaskObservation.ps1
3. Static verification of PModeTaskObservation.ps1 (UTF-8 BOM, no $input, safety invariants)
Note: Live Windows PowerShell 5.1 execution is not available on this Linux host.
"""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

STAGE = Path(__file__).resolve().parents[2] / "stage"
CANDIDATE = STAGE / "candidate-source"
RULES_LIVE = (
    Path(__file__).resolve().parents[3]
    / "rules-main/tools/evox2/experiments/hip-5/r10-qualification/candidate-source/live"
)
R3_PP2_CONN = (
    Path(__file__).resolve().parents[3]
    / "r3-review-import/extracted/evidence/pp2/hip-5c-2b-r3-balanced512-fixed-2.connection"
)

sys.path.insert(0, str(CANDIDATE / "live"))
sys.path.insert(0, str(CANDIDATE / "r1"))

import adapters  # noqa: E402
import connect  # noqa: E402
import run_pp as r1  # noqa: E402


class PModeObservationSim:
    """Python mirror of the updated Read-PModeTaskObservation contract."""

    def __init__(self, *, now_fn, task_fn, state_fn, sleep_fn, precheck_fn):
        self.now_fn = now_fn
        self.task_fn = task_fn
        self.state_fn = state_fn
        self.sleep_fn = sleep_fn
        self.precheck_fn = precheck_fn

    def run(self, task_timeout_ms=2500):
        pre = self.precheck_fn()
        boundary_wait_ms = 0.0
        effective_timeout_ms = task_timeout_ms
        last_run_local = datetime.fromisoformat(pre["task"]["last_run"])
        now_local = self.now_fn()
        if last_run_local.tzinfo is None and now_local.tzinfo is not None:
            last_run_local = last_run_local.replace(tzinfo=now_local.tzinfo)
        next_second_local = last_run_local + timedelta(seconds=1)

        if last_run_local <= now_local < next_second_local:
            remaining_ms = (next_second_local - now_local).total_seconds() * 1000.0
            sleep_ms = int(-(-remaining_ms // 1)) + 20
            effective_timeout_ms = task_timeout_ms - sleep_ms
            if effective_timeout_ms < 500:
                raise RuntimeError(
                    f"Insufficient P-MODE timeout budget ({task_timeout_ms}ms) "
                    f"for second-boundary wait ({sleep_ms}ms)"
                )
            elapsed_ms = 0.0
            self.sleep_fn(sleep_ms)
            elapsed_ms += sleep_ms
            while self.now_fn() < next_second_local and elapsed_ms < (sleep_ms + 100):
                self.sleep_fn(10)
                elapsed_ms += 10
            boundary_wait_ms = elapsed_ms
            effective_timeout_ms = task_timeout_ms - int(-(-boundary_wait_ms // 1))
            if effective_timeout_ms < 500:
                raise RuntimeError(
                    f"Insufficient P-MODE timeout budget ({task_timeout_ms}ms) "
                    f"after second-boundary wait ({int(-(-boundary_wait_ms // 1))}ms)"
                )
            pre = self.precheck_fn()

        utc_start = self.now_fn().astimezone(timezone.utc)
        mode, trace, task_elapsed_ms = self.task_fn(effective_timeout_ms, pre)
        utc_end = self.now_fn().astimezone(timezone.utc)
        after = self.state_fn()
        file_write_utc = datetime.fromisoformat(trace["accepted_write_utc"].replace("Z", "+00:00"))
        state_before_utc = datetime.fromisoformat(pre["state_before"].replace("Z", "+00:00"))

        capture_ok = False
        write_ok = False
        if mode["ProbeSucceeded"] and trace.get("fresh_file"):
            captured = datetime.fromisoformat(mode["CapturedAt"]).astimezone(timezone.utc)
            requested = datetime.fromisoformat(trace["request_utc"]).astimezone(timezone.utc)
            capture_ok = requested <= captured <= utc_end
            write_ok = (
                file_write_utc > state_before_utc
                and file_write_utc >= captured
                and file_write_utc <= utc_end
            )

        after_last_run = datetime.fromisoformat(after["last_run"])
        pre_last_run = datetime.fromisoformat(pre["task"]["last_run"])
        ok = (
            trace.get("direct_skipped") is True
            and mode["ProbeSucceeded"] is True
            and mode["Transport"] == "ScheduledTask"
            and mode["MethodId"] == 2
            and mode["Elevated"] is True
            and mode["Mode"] == "Performance"
            and mode["RawValue"] == 1
            and mode["OpenResult"] == 0
            and mode["ExecuteResult"] == 0
            and mode["CloseResult"] == 0
            and capture_ok
            and write_ok
            and after["state"] == 3
            and after["instances"] == 0
            and after["last_result"] == 0
            and after_last_run > pre_last_run
        )
        return {
            "ok": ok,
            "boundary_wait_ms": boundary_wait_ms,
            "effective_timeout_ms": effective_timeout_ms,
            "task_elapsed_ms": task_elapsed_ms,
            "total_budget_used_ms": boundary_wait_ms + task_elapsed_ms,
            "task_before": pre["task"],
            "task_after": after,
            "capture_ok": capture_ok,
            "write_ok": write_ok,
        }


class FakeChild:
    def __init__(self, role, clock):
        self.role = role
        self.clock = clock
        self.pending = None
        self.requests = []
        self._responses = []

    def healthy(self):
        return True

    def request(self, op, **kw):
        self.pending = op
        self.requests.append((op, self.clock["now"]))

    def push_response(self, row):
        self._responses.append((row, self.clock["now"]))

    def response(self, now, timeout, allow_exit=False):
        if self._responses:
            self.pending = None
            return (self._responses.pop(0)[0], now)
        return None


class TestConnectAdmissionScheduling(unittest.TestCase):
    """Real connect.py tests for admission -> first poll P-MODE interval."""

    def test_confirm_host_before_probe_sets_pmode_due_interval(self):
        clock = {"now": 1000}
        ws = object.__new__(connect.WindowsSources)
        ws.log = Path("/tmp")
        ws.due = {}
        ws.capsule = {"binding": {"boot": "134414579665000000", "pmode": "Performance", "segment": "local", "adapter": "luid_0x00000000_0x0000d880"}}
        ws.host_admission_capture = None
        ws.pmode_capture = None
        ws.pmode_state_write = None
        ws.pmode_captured_at = None

        gpu_host = FakeChild("gpu-host", clock)
        pmode_child = FakeChild("pmode", clock)
        ws.active = {"gpu-host": gpu_host, "pmode": pmode_child}

        gpu_host.push_response({
            "id": 2, "kind": "gpu_host", "capture": 1005, "end": 1015,
            "boot": "134414579665000000", "boot_end": "134414579665000000",
            "segment": "local", "counters": [],
        })
        pmode_child.push_response({
            "id": 2, "kind": "pmode_observation", "capture": 1005, "end": 1500,
            "boot": "134414579665000000", "boot_end": "134414579665000000",
            "pmode": "Performance",
            "pmode_observation": {
                "ok": True, "direct_skipped": True, "capture_ok": True, "write_ok": True,
                "state_before": "2026-12-11T11:53:26.0000000Z",
                "state_after": "2026-12-11T11:53:27.4083258Z",
                "task_after": {"state": 3, "instances": 0, "last_result": 0},
                "mode": {
                    "ProbeSucceeded": True, "Transport": "ScheduledTask", "MethodId": 2,
                    "Elevated": True, "Mode": "Performance", "RawValue": 1,
                    "OpenResult": 0, "ExecuteResult": 0, "CloseResult": 0,
                    "CapturedAt": "2026-12-11T20:53:27.2609293+09:00",
                },
            },
        })

        def tick_fn():
            clock["now"] = next(ticks)
            return clock["now"]

        ticks = iter([1000, 1500, 1505])
        with patch.object(r1, "tick", side_effect=tick_fn), \
             patch.object(r1, "exclusive_json"):
            ws.confirm_host_before_probe()

        self.assertEqual(ws.due["pmode"], 1000 + connect.PMODE_POLL_INTERVAL_MS)
        link = type("Link", (), {"tail_after": None, "captures": {}})()
        # Immediately after admission (at 1505ms, only 505ms after request), poll must NOT fire pmode.
        self.assertFalse(ws.when_due(link, "pmode", 1505))
        # At 1636ms (635.8ms after request, R3 collision point), poll must STILL NOT fire pmode.
        self.assertFalse(ws.when_due(link, "pmode", 1636))
        # At 2400ms (1400ms after request), poll fires pmode normally.
        self.assertTrue(ws.when_due(link, "pmode", 2400))

    def test_r3_pp2_evidence_confirms_635ms_gap_caused_same_second_collision(self):
        stdout_lines = [
            json.loads(line)
            for line in (R3_PP2_CONN / "pmode.stdout").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        obs_a = stdout_lines[2]["pmode_observation"]
        obs_b = json.loads((R3_PP2_CONN / "pmode.stderr").read_text(encoding="utf-8").splitlines()[0])

        req_a = datetime.fromisoformat(obs_a["timings"]["request_utc"])
        req_b = datetime.fromisoformat(obs_b["timings"]["request_utc"])
        gap_ms = (req_b - req_a).total_seconds() * 1000.0
        self.assertAlmostEqual(gap_ms, 635.8009, places=3)
        self.assertEqual(obs_a["task_after"]["last_run"], "2026-12-11T20:53:32.0000000")
        self.assertEqual(obs_b["task_before"]["last_run"], "2026-12-11T20:53:32.0000000")
        self.assertEqual(obs_b["task_after"]["last_run"], "2026-12-11T20:53:32.0000000")
        self.assertFalse(obs_b["ok"])
        self.assertTrue(obs_b["capture_ok"])
        self.assertTrue(obs_b["write_ok"])


class TestPModeObservationSimulation(unittest.TestCase):
    """Python simulation of the 11 required offline test cases."""

    def _make_sim(self, start_dt, *, task_ms=492.0, pre_fn=None, after_fn=None,
                  mode_overrides=None, write_delta_ms=400.0, capture_delta_ms=250.0,
                  stale_state=False, clock_jump_ms=None):
        state = {"now": start_dt, "pre_calls": 0, "sleeps": [], "last_run": start_dt.replace(microsecond=0)}
        jst = timezone(timedelta(hours=9))

        def now_fn():
            return state["now"]

        def sleep_fn(ms):
            state["sleeps"].append(ms)
            if clock_jump_ms is not None and len(state["sleeps"]) == 1:
                state["now"] = state["now"] + timedelta(milliseconds=clock_jump_ms)
            else:
                state["now"] = state["now"] + timedelta(milliseconds=ms)

        def default_pre():
            state["pre_calls"] += 1
            if pre_fn is not None:
                return pre_fn(state["pre_calls"], state["now"])
            return {
                "task": {
                    "state": 3,
                    "instances": 0,
                    "last_run": state["last_run"].replace(tzinfo=None).isoformat(timespec="microseconds") + "0",
                    "last_result": 0,
                },
                "state_before": (state["last_run"] - timedelta(milliseconds=100)).astimezone(timezone.utc).isoformat(),
            }

        def task_fn(effective_timeout_ms, pre):
            if task_ms > effective_timeout_ms:
                raise TimeoutError(f"Timed out after {effective_timeout_ms} ms")
            req_dt = state["now"]
            state["last_run"] = req_dt.replace(microsecond=0)
            cap_dt = req_dt + timedelta(milliseconds=capture_delta_ms)
            write_dt = (
                datetime.fromisoformat(pre["state_before"].replace("Z", "+00:00"))
                if stale_state
                else req_dt + timedelta(milliseconds=write_delta_ms)
            )
            state["now"] = req_dt + timedelta(milliseconds=task_ms)
            mode = {
                "ProbeSucceeded": True,
                "Transport": "ScheduledTask",
                "MethodId": 2,
                "Elevated": True,
                "Mode": "Performance",
                "RawValue": 1,
                "OpenResult": 0,
                "ExecuteResult": 0,
                "CloseResult": 0,
                "CapturedAt": cap_dt.astimezone(jst).isoformat(),
            }
            if mode_overrides:
                mode.update(mode_overrides)
            trace = {
                "direct_skipped": True,
                "fresh_file": not stale_state,
                "request_utc": req_dt.astimezone(timezone.utc).isoformat(),
                "accepted_write_utc": write_dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            }
            return mode, trace, task_ms

        def default_after():
            if after_fn is not None:
                return after_fn(state["last_run"])
            return {
                "state": 3,
                "instances": 0,
                "last_run": state["last_run"].replace(tzinfo=None).isoformat(timespec="microseconds") + "0",
                "last_result": 0,
            }

        return PModeObservationSim(
            now_fn=now_fn, task_fn=task_fn, state_fn=default_after,
            sleep_fn=sleep_fn, precheck_fn=default_pre,
        ), state

    def test_01_r3_same_second_collision_resolved_by_boundary_wait(self):
        jst = timezone(timedelta(hours=9))
        # R3: obs A ran at 20:53:32.171 -> last_run = 20:53:32.0000000; obs B starts at 20:53:32.807
        sim, state = self._make_sim(datetime(2026, 12, 11, 20, 53, 32, 807273, tzinfo=jst))
        state["last_run"] = datetime(2026, 12, 11, 20, 53, 32, 0, tzinfo=jst)
        res = sim.run(2500)
        self.assertTrue(res["ok"])
        self.assertEqual(state["pre_calls"], 2)  # precheck re-run after wait
        self.assertGreater(res["boundary_wait_ms"], 190.0)
        self.assertLess(res["total_budget_used_ms"], 2500.0)
        self.assertEqual(res["task_after"]["last_run"], "2026-12-11T20:53:33.0000000")

    def test_02_normal_second_boundary_crossing_no_wait(self):
        jst = timezone(timedelta(hours=9))
        sim, state = self._make_sim(datetime(2026, 12, 11, 20, 50, 53, 115578, tzinfo=jst))
        state["last_run"] = datetime(2026, 12, 11, 20, 50, 52, 0, tzinfo=jst)
        res = sim.run(2500)
        self.assertTrue(res["ok"])
        self.assertEqual(res["boundary_wait_ms"], 0.0)
        self.assertEqual(state["pre_calls"], 1)

    def test_03_sufficient_interval_no_unnecessary_wait(self):
        jst = timezone(timedelta(hours=9))
        sim, state = self._make_sim(datetime(2026, 12, 11, 20, 50, 54, 486076, tzinfo=jst))
        state["last_run"] = datetime(2026, 12, 11, 20, 50, 53, 0, tzinfo=jst)
        res = sim.run(2500)
        self.assertTrue(res["ok"])
        self.assertEqual(res["boundary_wait_ms"], 0.0)
        self.assertEqual(state["sleeps"], [])

    def test_04_foreign_instance_started_during_wait_rejected(self):
        jst = timezone(timedelta(hours=9))

        def pre_fn(call_idx, _now):
            if call_idx == 2:
                raise RuntimeError("PModeProbe task not Ready/idle before sample: state=4 instances=1")
            return {
                "task": {"state": 3, "instances": 0, "last_run": "2026-12-11T20:53:32.0000000", "last_result": 0},
                "state_before": "2026-12-11T11:53:32.6162106Z",
            }

        sim, _ = self._make_sim(datetime(2026, 12, 11, 20, 53, 32, 807000, tzinfo=jst), pre_fn=pre_fn)
        with self.assertRaisesRegex(RuntimeError, "not Ready/idle"):
            sim.run(2500)

    def test_05_stale_state_json_rejected(self):
        jst = timezone(timedelta(hours=9))
        sim, state = self._make_sim(datetime(2026, 12, 11, 20, 50, 54, 500000, tzinfo=jst), stale_state=True)
        state["last_run"] = datetime(2026, 12, 11, 20, 50, 53, 0, tzinfo=jst)
        res = sim.run(2500)
        self.assertFalse(res["ok"])
        self.assertFalse(res["write_ok"])

    def test_06_captured_at_mismatch_rejected(self):
        jst = timezone(timedelta(hours=9))
        sim, state = self._make_sim(datetime(2026, 12, 11, 20, 50, 54, 500000, tzinfo=jst), capture_delta_ms=-50.0)
        state["last_run"] = datetime(2026, 12, 11, 20, 50, 53, 0, tzinfo=jst)
        res = sim.run(2500)
        self.assertFalse(res["ok"])
        self.assertFalse(res["capture_ok"])

    def test_07_clock_rollback_no_hang_and_rejected(self):
        jst = timezone(timedelta(hours=9))
        # Case A: clock already rolled back before call -> no boundary wait, last_run regresses -> ok=False
        sim, state = self._make_sim(datetime(2026, 12, 11, 20, 53, 31, 500000, tzinfo=jst))
        state["last_run"] = datetime(2026, 12, 11, 20, 53, 32, 0, tzinfo=jst)
        res = sim.run(2500)
        self.assertEqual(res["boundary_wait_ms"], 0.0)
        self.assertFalse(res["ok"])

        # Case B: clock rolls back during wait -> bounded loop exits cleanly and rejects
        sim2, state2 = self._make_sim(
            datetime(2026, 12, 11, 20, 53, 32, 800000, tzinfo=jst),
            clock_jump_ms=-5000,
        )
        state2["last_run"] = datetime(2026, 12, 11, 20, 53, 32, 0, tzinfo=jst)
        res2 = sim2.run(2500)
        self.assertLessEqual(res2["boundary_wait_ms"], 350.0)
        self.assertFalse(res2["ok"])

    def test_08_task_abnormal_exit_rejected(self):
        jst = timezone(timedelta(hours=9))
        sim, state = self._make_sim(
            datetime(2026, 12, 11, 20, 50, 54, 500000, tzinfo=jst),
            after_fn=lambda lr: {"state": 3, "instances": 0, "last_run": lr.replace(tzinfo=None).isoformat(timespec="microseconds") + "0", "last_result": 1},
        )
        state["last_run"] = datetime(2026, 12, 11, 20, 50, 53, 0, tzinfo=jst)
        res = sim.run(2500)
        self.assertFalse(res["ok"])

    def test_09_not_ready_rejected(self):
        jst = timezone(timedelta(hours=9))

        def pre_not_ready(_idx, _now):
            raise RuntimeError("PModeProbe task not Ready/idle before sample: state=4 instances=0")

        sim, _ = self._make_sim(datetime(2026, 12, 11, 20, 50, 54, 500000, tzinfo=jst), pre_fn=pre_not_ready)
        with self.assertRaisesRegex(RuntimeError, "not Ready/idle"):
            sim.run(2500)

    def test_10_timeout_budget_exceeded_rejected(self):
        jst = timezone(timedelta(hours=9))
        # Tight timeout (1000ms) with 900ms boundary wait leaves <500ms budget -> rejected before run
        sim, state = self._make_sim(datetime(2026, 12, 11, 20, 53, 32, 100000, tzinfo=jst))
        state["last_run"] = datetime(2026, 12, 11, 20, 53, 32, 0, tzinfo=jst)
        with self.assertRaisesRegex(RuntimeError, "Insufficient P-MODE timeout budget"):
            sim.run(1000)

        # Standard 2500ms timeout with 800ms wait leaves 1680ms; 1800ms task times out within budget
        sim2, state2 = self._make_sim(datetime(2026, 12, 11, 20, 53, 32, 200000, tzinfo=jst), task_ms=1800.0)
        state2["last_run"] = datetime(2026, 12, 11, 20, 53, 32, 0, tzinfo=jst)
        with self.assertRaises(TimeoutError):
            sim2.run(2500)

    def test_11_normal_and_recovery_pacing_unaffected(self):
        jst = timezone(timedelta(hours=9))
        cur = datetime(2026, 12, 11, 20, 50, 47, 392000, tzinfo=jst)
        last = datetime(2026, 12, 11, 20, 46, 6, 0, tzinfo=jst)
        for _ in range(10):
            sim, state = self._make_sim(cur, task_ms=450.0)
            state["last_run"] = last
            res = sim.run(2500)
            self.assertTrue(res["ok"])
            self.assertEqual(res["boundary_wait_ms"], 0.0)
            last = cur.replace(microsecond=0)
            cur = cur + timedelta(milliseconds=connect.PMODE_POLL_INTERVAL_MS)


class TestStaticVerification(unittest.TestCase):
    """Static verification of PowerShell 5.1 rules and unchanged safety invariants."""

    def test_ps1_bom_no_reserved_input_and_safety_invariants(self):
        ps_path = CANDIDATE / "live/PModeTaskObservation.ps1"
        raw = ps_path.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), "UTF-8 BOM required")
        text = raw.decode("utf-8-sig")
        self.assertIsNone(re.search(r"\$input\b", text, re.IGNORECASE), "Reserved $input must not be used")
        # Safety invariants preserved
        self.assertIn("$mode.MethodId -eq 2", text)
        self.assertIn("$mode.Mode -ceq 'Performance' -and $mode.RawValue -eq 1", text)
        self.assertIn("($mode.Elevated -is [bool] -and $mode.Elevated)", text)
        self.assertIn("$mode.OpenResult -eq 0 -and $mode.ExecuteResult -eq 0 -and $mode.CloseResult -eq 0", text)
        self.assertIn("[DateTime]::Parse($after.last_run) -gt [DateTime]::Parse($pre.task.last_run)", text)
        self.assertIn("$after.state -eq 3 -and $after.instances -eq 0 -and $after.last_result -eq 0", text)

        # Confirm protected pins unchanged
        self.assertIn("b1084489b21c1925febd459e0dff2a2fee622182c7af699727f098d85db2d031", text)
        self.assertIn("7c960bebff3607b065c0ff08d4f0f0dbd801ac3b453089c76e7c619e257593b9", text)

    def test_only_intended_files_differ_from_rules_main(self):
        for rel in ("live/adapters.py", "live/Read-PpPModeObserver.ps1", "standard/Evox2.Common.psm1"):
            self.assertEqual((CANDIDATE / rel).read_bytes(), (RULES_LIVE.parent / rel).read_bytes(), rel)


if __name__ == "__main__":
    unittest.main(verbosity=2)
