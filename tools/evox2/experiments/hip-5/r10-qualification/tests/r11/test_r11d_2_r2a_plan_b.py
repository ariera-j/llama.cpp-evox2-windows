"""Offline verification suite for HIP-5B-3B-R11D-2-R2A (Plan B independent P-MODE observation).

Exercises real adapters.py, supervisor.py, connect.py, transport.py, and run_pp.py.
"""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

WORK = Path(__file__).resolve().parents[1]
CANDIDATE = WORK / "candidate-source"
R11C_FIXTURES = WORK / "r11c-extracted" / "tests" / "fixtures"

sys.path.insert(0, str(CANDIDATE / "live"))
sys.path.insert(0, str(CANDIDATE / "r1"))

import adapters
import connect
from external_lease import EXTERNAL_LEASE_SCHEMA, ExternalLeaseController, FileLeaseChannel
import run_pp as r1
from supervisor import GAPS, GIB, Gate, Identity, PHASES
from transport import Child, close_owned

REC_FIXTURE = json.loads((R11C_FIXTURES / "recovery.json").read_text(encoding="utf-8"))
CURSORS = REC_FIXTURE["cursors"]
BINDING = REC_FIXTURE["binding"]
IDENTITY = Identity(**REC_FIXTURE["identity"])
MEMORY = {
    "device_required": 2, "host_required": 1, "arena": 1,
    "device_runtime_reserve": 1, "pool_reserve": 1, "blas_reserve": 1,
}
HARDWARE = {
    "luid": [0, 0x0000d836],
    "bdf": "0000:c5:00.0",
    "probe_hip_path": r"C:\probe\amdhip64_7.dll",
}
GPU_BINDING = {
    "adapter": "luid_0x00000000_0x0000d836",
    "boot": "134412887985000000",
    "segment": "local",
    "pmode": "Performance",
}
TOKEN = "b1c2d3e4" * 8
GEN = "gen-r11d-2-r2a-0001"


def make_probe_raw():
    return {
        "qualification_ok": True,
        "dxgi": {
            "adapter_luid_high": 0,
            "adapter_luid_low": 0x0000d836,
            "local_after": {"hr": "0x00000000", "budget": 4 * GIB, "current_usage": 1 * GIB},
        },
        "d3d12": {"node_count": 1},
        "hip": {
            "rc_mem_info": 0, "rc_pci_bus_id": 0, "rc_get_device": 0,
            "active_device": 0, "device_count": 1,
            "gcn_arch_name": "gfx1151:sramecc-:xnack-",
            "pci_bus_id_norm": "0000:c5:00.0",
            "dll_path": r"C:\probe\amdhip64_7.dll",
            "mem_free": 3 * GIB, "mem_total": 4 * GIB,
        },
    }


def make_gpu_host_frame(capture, end, *, boot=None, dedicated=1024, shared=512):
    boot_val = GPU_BINDING["boot"] if boot is None else boot
    luid = GPU_BINDING["adapter"]
    return {
        "id": 2,
        "kind": "gpu_host",
        "capture": capture,
        "end": end,
        "boot": boot_val,
        "boot_end": boot_val,
        "boot_record": 73110,
        "boot_end_record": 73110,
        "segment": "local",
        "counters": [
            {"path": f"\\GPU Adapter Memory({luid}_phys_0)\\Dedicated Usage", "status": 0, "value": dedicated},
            {"path": f"\\GPU Adapter Memory({luid}_phys_0)\\Shared Usage", "status": 0, "value": shared},
        ],
    }


def make_pmode_raw_frame(capture, end, *, boot=None, mode="Performance", ok=True,
                         captured_at="2026-12-09T14:00:01.0000001+09:00",
                         state_before="2026-12-09T05:00:00.0000000Z",
                         state_after="2026-12-09T05:00:01.0000002Z",
                         task_state=3, task_instances=0, last_result=0, direct_skipped=True):
    boot_val = GPU_BINDING["boot"] if boot is None else boot
    return {
        "id": 2,
        "kind": "pmode_observation",
        "capture": capture,
        "end": end,
        "boot": boot_val,
        "boot_end": boot_val,
        "boot_record": 73110,
        "boot_end_record": 73110,
        "pmode": mode,
        "pmode_observation": {
            "ok": ok,
            "direct_skipped": direct_skipped,
            "capture_ok": True,
            "write_ok": True,
            "state_before": state_before,
            "state_after": state_after,
            "task_after": {"state": task_state, "instances": task_instances, "last_result": last_result},
            "mode": {
                "ProbeSucceeded": True,
                "Transport": "ScheduledTask",
                "MethodId": 2,
                "Elevated": True,
                "Mode": mode,
                "RawValue": 1 if mode == "Performance" else 0,
                "OpenResult": 0,
                "ExecuteResult": 0,
                "CloseResult": 0,
                "CapturedAt": captured_at,
            },
        },
    }


def obs_frames_plan_b(gate, context, now, *, include_pmode=True, pmode_val="Performance",
                      include_gpu=True, gpu_usage=0, ram_avail=32 * GIB):
    channels = {name: {"before": c, "after": c, "oldest": 1, "status": "ok", "count": 0, "records": []}
                for name, c in CURSORS.items()}
    frames = [
        {"kind": "ram", "available": ram_avail, "limit": 64 * GIB, "commit": 16 * GIB},
        {"kind": "events", "channels": channels},
    ]
    if include_gpu:
        frames.append({
            "kind": "gpu", "boot": BINDING["boot"], "adapter": BINDING["adapter"],
            "segment": BINDING["segment"], "budget": GIB, "usage": gpu_usage,
            "hip_free": GIB, "dedicated": 0, "shared": 0,
        })
    if include_pmode:
        frames.append({
            "kind": "pmode", "boot": BINDING["boot"], "pmode": pmode_val,
            "captured_at": f"2026-12-09T14:00:{(now // 1000) % 60:02d}.{(now % 1000):03d}0001+09:00",
            "state_write_utc": f"2026-12-09T05:00:{(now // 1000) % 60:02d}.{(now % 1000):03d}0002Z",
        })
    for frame in frames:
        r1.apply_frame(gate, dict(frame, capture=now), now, context)


def pres_frame(gate, context, now):
    r1.apply_frame(gate, {"kind": "presence", "capture": now, "competitors": [], "named_events": []}, now, context)


def renew_frame(run_id, seq, *, issued_tick=100):
    return {
        "schema": EXTERNAL_LEASE_SCHEMA, "kind": "renew", "run_id": run_id,
        "generation": GEN, "token": TOKEN, "seq": seq, "issued_tick": issued_tick,
    }


def make_r1_candidate_outcome(*, state="candidate_pass", candidate_state="pass",
                              mode=r1.INTERNAL_CENSUS_MODE, census_ok=True):
    return {
        "state": state, "candidate_state": candidate_state,
        "final_authority": "connector", "admission_lock_deferred": True,
        "reason": None, "process_released": True, "post_clean": True,
        "recovery_points": 3, "external_control_lost": False,
        "module_evidence_mode": mode, "audit_failure_class": None,
        "internal_census_verified": census_ok,
        "census_sha256": ("a" * 64) if census_ok else None,
    }


def recover_cli(root, run_id):
    buf = io.StringIO()
    with patch.object(sys, "argv", ["run_pp.py", "recover", str(root), run_id]), redirect_stdout(buf):
        rc = r1.main()
    return rc, json.loads(buf.getvalue())


class PlanBOfflineTests(unittest.TestCase):
    def test_01_independent_gpu_and_pmode_normal_observation(self):
        probe = {"capture": 1000, "end": 1220, "raw": make_probe_raw()}
        host = make_gpu_host_frame(1005, 1009)
        gpu_frame = adapters.gpu(probe, host, GPU_BINDING, HARDWARE, 1230)
        self.assertEqual(gpu_frame["kind"], "gpu")
        self.assertNotIn("pmode", gpu_frame)
        self.assertEqual(gpu_frame["dedicated"], 1024)
        self.assertEqual(gpu_frame["shared"], 512)

        pm_raw = make_pmode_raw_frame(1000, 2080)
        pm_frame = adapters.pmode(pm_raw, GPU_BINDING, 2090)
        self.assertEqual(pm_frame["kind"], "pmode")
        self.assertEqual(pm_frame["capture"], 1000)
        self.assertEqual(pm_frame["pmode"], "Performance")

        # Multiple GPU frames can occur within one P-MODE freshness window without refreshing P-MODE.
        journal = []
        gate = Gate(MEMORY, BINDING, CURSORS, IDENTITY.ppid, 60000, lambda e, **f: journal.append((e, f)))
        ctx = {}
        obs_frames_plan_b(gate, ctx, 1000)
        pres_frame(gate, ctx, 1000)
        r1.apply_frame(gate, {"kind": "lease", "capture": 1000}, 1000, ctx)
        r1.apply_frame(gate, {"kind": "start"}, 1000, ctx)
        self.assertEqual(gate.state, "running")
        obs_frames_plan_b(gate, ctx, 2400, include_pmode=False)
        self.assertEqual(gate.last["gpu"], 2400)
        self.assertEqual(gate.last["pmode"], 1000)
        gate.tick(2400)
        self.assertIsNone(gate.stop_tick)

    def test_02_gpu_completes_within_1000ms_while_pmode_takes_1100ms(self):
        # Real Child subprocess pipes: gpu-host responds in ~5 ms while pmode sleeps 1100 ms.
        helper_code = (
            "import json, sys, time\n"
            "delay_ms = int(sys.argv[1])\n"
            "role = sys.argv[2]\n"
            "boot = sys.argv[3]\n"
            "for line in sys.stdin:\n"
            "    req = json.loads(line)\n"
            "    op = req['op']\n"
            "    now_ms = time.monotonic_ns() // 1_000_000\n"
            "    if op == 'ready':\n"
            "        out = {'id': req['id'], 'kind': 'ready', 'startup_audit': {'ok': True, 'boot': {'filetime': boot}}}\n"
            "    elif op == 'sample':\n"
            "        cap = time.monotonic_ns() // 1_000_000\n"
            "        if delay_ms > 0:\n"
            "            time.sleep(delay_ms / 1000.0)\n"
            "        end = time.monotonic_ns() // 1_000_000\n"
            "        if role == 'gpu-host':\n"
            "            out = {'id': req['id'], 'kind': 'gpu_host', 'capture': cap, 'end': end, 'boot': boot, 'boot_end': boot, 'segment': 'local', 'counters': []}\n"
            "        else:\n"
            "            out = {'id': req['id'], 'kind': 'pmode_observation', 'capture': cap, 'end': end, 'boot': boot, 'boot_end': boot, 'pmode': 'Performance'}\n"
            "    elif op == 'shutdown':\n"
            "        out = {'id': req['id'], 'kind': 'closed', 'shutdown_audit': {'ok': True, 'matched_startup': True, 'boot': {'filetime': boot}}}\n"
            "        sys.stdout.write(json.dumps(out) + '\\n'); sys.stdout.flush(); sys.exit(0)\n"
            "    sys.stdout.write(json.dumps(out) + '\\n'); sys.stdout.flush()\n"
        )
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "mock_observer.py"
            script.write_text(helper_code, encoding="utf-8")
            host = Child([sys.executable, "-u", str(script), "5", "gpu-host", BINDING["boot"]], root, "gpu-host")
            pm = Child([sys.executable, "-u", str(script), "1100", "pmode", BINDING["boot"]], root, "pmode")
            try:
                host.request("ready")
                pm.request("ready")
                for c in (host, pm):
                    while c.response(r1.tick(), 3000) is None:
                        time.sleep(0.01)
                t0 = r1.tick()
                host.request("sample")
                pm.request("sample")
                host_res = None
                pm_res = None
                while host_res is None or pm_res is None:
                    now = r1.tick()
                    if host_res is None:
                        host_res = host.response(now, 1000)
                    if pm_res is None:
                        pm_res = pm.response(now, connect.PMODE_RESPONSE_TIMEOUT_MS)
                    time.sleep(0.01)
                h_frame, h_recv = host_res
                p_frame, p_recv = pm_res
                self.assertLess(h_recv - t0, 1000)
                self.assertLessEqual(h_frame["end"] - h_frame["capture"], 1000)
                self.assertGreaterEqual(p_recv - t0, 1050)
                self.assertLess(p_recv - t0, connect.PMODE_RESPONSE_TIMEOUT_MS)
                host.request("shutdown")
                pm.request("shutdown")
                for c in (host, pm):
                    while c.response(r1.tick(), 2000, allow_exit=True) is None:
                        time.sleep(0.01)
            finally:
                h_rel = close_owned(host, 1)
                p_rel = close_owned(pm, 1)
            self.assertEqual(h_rel["exit"], 0)
            self.assertEqual(p_rel["exit"], 0)

    def test_03_gpu_safety_violation_stops_during_pmode_delay(self):
        journal = []
        gate = Gate(MEMORY, BINDING, CURSORS, IDENTITY.ppid, 60000, lambda e, **f: journal.append((e, f)))
        ctx = {}
        obs_frames_plan_b(gate, ctx, 1000)
        pres_frame(gate, ctx, 1000)
        r1.apply_frame(gate, {"kind": "lease", "capture": 1000}, 1000, ctx)
        r1.apply_frame(gate, {"kind": "start"}, 1000, ctx)
        gate.bind(IDENTITY, 1010)
        # While P-MODE is delayed (no new P-MODE frame since 1000), GPU exhausts budget at 2100.
        obs_frames_plan_b(gate, ctx, 2100, include_pmode=False, gpu_usage=GIB)
        self.assertEqual(gate.stop_tick, 2100)
        self.assertEqual(gate.stop_reason, "GPU budget exhausted")

        # Also check RAM 4 GiB floor violation while P-MODE is delayed.
        gate2 = Gate(MEMORY, BINDING, CURSORS, IDENTITY.ppid, 60000, lambda e, **f: None)
        ctx2 = {}
        obs_frames_plan_b(gate2, ctx2, 1000)
        pres_frame(gate2, ctx2, 1000)
        r1.apply_frame(gate2, {"kind": "lease", "capture": 1000}, 1000, ctx2)
        r1.apply_frame(gate2, {"kind": "start"}, 1000, ctx2)
        obs_frames_plan_b(gate2, ctx2, 2100, include_pmode=False, ram_avail=3 * GIB)
        self.assertEqual(gate2.stop_tick, 2100)
        self.assertEqual(gate2.stop_reason, "RAM floor")

    def test_04_pmode_timeout_or_staleness_stops_even_when_gpu_healthy(self):
        # 1) Supervisor freshness timeout at 4500 ms even while RAM/GPU/events keep updating.
        gate = Gate(MEMORY, BINDING, CURSORS, IDENTITY.ppid, 60000, lambda e, **f: None)
        ctx = {}
        obs_frames_plan_b(gate, ctx, 1000)
        pres_frame(gate, ctx, 1000)
        r1.apply_frame(gate, {"kind": "lease", "capture": 1000}, 1000, ctx)
        r1.apply_frame(gate, {"kind": "start"}, 1000, ctx)
        for t in (2000, 3000, 4000, 5000):
            r1.apply_frame(gate, {"kind": "lease", "capture": t}, t, ctx)
            obs_frames_plan_b(gate, ctx, t, include_pmode=False)
            gate.tick(t)
            self.assertIsNone(gate.stop_tick)
        obs_frames_plan_b(gate, ctx, 5500, include_pmode=False)
        gate.tick(5500)
        self.assertEqual(gate.stop_tick, 5500)
        self.assertEqual(gate.stop_reason, "missing or stale pmode")

        # 2) Transport response timeout at 2500 ms.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "hang.py"
            script.write_text("import sys, time\nfor _ in sys.stdin:\n    time.sleep(5)\n", encoding="utf-8")
            pm = Child([sys.executable, "-u", str(script)], root, "pmode")
            try:
                pm.request("sample")
                issued = pm.pending
                self.assertIsNone(pm.response(issued + 2499, connect.PMODE_RESPONSE_TIMEOUT_MS))
                with self.assertRaisesRegex(ValueError, "pmode: response timeout"):
                    pm.response(issued + 2500, connect.PMODE_RESPONSE_TIMEOUT_MS)
            finally:
                close_owned(pm, 0)

    def test_05_pmode_non_performance_triggers_irreversible_latch(self):
        # Adapter rejects non-Performance.
        bad_raw = make_pmode_raw_frame(1000, 1500, mode="Balanced")
        with self.assertRaisesRegex(ValueError, "P-MODE state mismatch"):
            adapters.pmode(bad_raw, GPU_BINDING, 1510)

        # Gate latches irreversibly on non-Performance during running, and later Performance CANNOT turn HOLD into PASS.
        gate = Gate(MEMORY, BINDING, CURSORS, IDENTITY.ppid, 60000, lambda e, **f: None)
        ctx = {}
        obs_frames_plan_b(gate, ctx, 1000)
        pres_frame(gate, ctx, 1000)
        r1.apply_frame(gate, {"kind": "lease", "capture": 1000}, 1000, ctx)
        r1.apply_frame(gate, {"kind": "start"}, 1000, ctx)
        gate.bind(IDENTITY, 1010)
        gate.start_marker(IDENTITY.pid, IDENTITY.filetime, 1020)
        for phase in (*PHASES, "complete"):
            gate.worker_phase(phase, 1030, 1030)
        obs_frames_plan_b(gate, ctx, 2000, pmode_val="Balanced")
        self.assertEqual(gate.stop_tick, 2000)
        self.assertIn("P-MODE not Performance", gate.stop_reason)
        self.assertEqual(gate.last["pmode"], 1000)  # Bad P-MODE did NOT extend last["pmode"].
        gate.released(2100, 0)
        for off in range(250, 9001, 250):
            t = 2100 + off
            gate.tick(t)
            if gate.state == "hold":
                break
            obs_frames_plan_b(gate, ctx, t, pmode_val="Performance")
            pres_frame(gate, ctx, t)
        self.assertEqual(gate.finalize(11100, True), "hold")
        self.assertIn("P-MODE not Performance", gate.stop_reason)

    def test_06_worker_launch_refused_without_initial_fresh_pmode(self):
        # Gate.admit refuses start without initial P-MODE.
        gate = Gate(MEMORY, BINDING, CURSORS, IDENTITY.ppid, 60000, lambda e, **f: None)
        ctx = {}
        obs_frames_plan_b(gate, ctx, 1000, include_pmode=False)
        pres_frame(gate, ctx, 1000)
        r1.apply_frame(gate, {"kind": "lease", "capture": 1000}, 1000, ctx)
        with self.assertRaisesRegex(ValueError, "preflight monitoring stale"):
            r1.apply_frame(gate, {"kind": "start"}, 1000, ctx)

        # Connection.ready() is False without initial P-MODE -> never issues lease/start.
        link = connect.Connection(CURSORS, modules_required=False, module_evidence_mode=r1.INTERNAL_CENSUS_MODE)
        channels = {n: {"before": c, "after": c, "oldest": 1, "status": "ok", "count": 0, "records": []}
                    for n, c in CURSORS.items()}
        link.observation({"kind": "ram", "capture": 1000}, 1000)
        link.observation({"kind": "gpu", "capture": 1000}, 1000)
        link.observation({"kind": "events", "capture": 1000, "channels": channels}, 1000)
        link.observation({"kind": "presence", "capture": 1000, "competitors": [], "named_events": []}, 1000)
        self.assertFalse(link.ready(1000))
        self.assertIsNone(link.next_action(1000))
        link.observation({"kind": "pmode", "capture": 1000}, 1000)
        self.assertTrue(link.ready(1000))
        self.assertEqual(link.next_action(1000)["kind"], "lease")
        self.assertEqual(link.next_action(1000)["kind"], "start")

    def test_07_rejects_stale_state_delayed_duplicate_and_wrong_boot(self):
        valid = make_pmode_raw_frame(1000, 2000)
        first = adapters.pmode(valid, GPU_BINDING, 2010)

        # Stale state.json (state_after <= state_before)
        stale_state = make_pmode_raw_frame(
            2400, 3400,
            state_before="2026-12-09T05:00:05.0000000Z",
            state_after="2026-12-09T05:00:05.0000000Z",
        )
        with self.assertRaisesRegex(ValueError, "state.json timestamp not fresh"):
            adapters.pmode(stale_state, GPU_BINDING, 3410)

        # Repeated state_after across consecutive calls
        dup_write = make_pmode_raw_frame(
            2400, 3400,
            captured_at="2026-12-09T14:00:01.0000001+09:00",
            state_before="2026-12-09T05:00:00.0000000Z",
            state_after=first["state_write_utc"],
        )
        with self.assertRaisesRegex(ValueError, "state.json repeated or regressed"):
            adapters.pmode(dup_write, GPU_BINDING, 3410, previous=first["capture"],
                           previous_state_write=first["state_write_utc"])

        # Repeated CapturedAt across consecutive calls
        dup_cap = make_pmode_raw_frame(
            2400, 3400,
            captured_at=first["captured_at"],
            state_before="2026-12-09T05:00:01.0000002Z",
            state_after="2026-12-09T05:00:02.0000002Z",
        )
        with self.assertRaisesRegex(ValueError, "CapturedAt repeated or regressed"):
            adapters.pmode(dup_cap, GPU_BINDING, 3410, previous=first["capture"],
                           previous_state_write=first["state_write_utc"],
                           previous_captured_at=first["captured_at"])

        # Delayed result (now - capture >= 4500)
        with self.assertRaisesRegex(ValueError, "invalid source bracket"):
            adapters.pmode(valid, GPU_BINDING, 5500)

        # Span exceeded (> 2500 ms)
        slow = make_pmode_raw_frame(1000, 3501)
        with self.assertRaisesRegex(ValueError, "span exceeded"):
            adapters.pmode(slow, GPU_BINDING, 3510)

        # Duplicate / regressed capture QPC
        with self.assertRaisesRegex(ValueError, "timestamp regression"):
            adapters.pmode(valid, GPU_BINDING, 2010, previous=1000)

        # Different boot
        wrong_boot = make_pmode_raw_frame(2400, 3400, boot="134499999999999999")
        with self.assertRaisesRegex(ValueError, "P-MODE boot mismatch"):
            adapters.pmode(wrong_boot, GPU_BINDING, 3410)

    def test_08_pmode_freshness_exact_boundary_4499_vs_4500(self):
        gate = Gate(MEMORY, BINDING, CURSORS, IDENTITY.ppid, 60000, lambda e, **f: None)
        ctx = {}
        obs_frames_plan_b(gate, ctx, 1000)
        pres_frame(gate, ctx, 1000)
        r1.apply_frame(gate, {"kind": "lease", "capture": 1000}, 1000, ctx)
        r1.apply_frame(gate, {"kind": "start"}, 1000, ctx)
        for t in (2000, 3000, 4000, 5000, 5499):
            r1.apply_frame(gate, {"kind": "lease", "capture": t}, t, ctx)
            obs_frames_plan_b(gate, ctx, t, include_pmode=False)
        # Exactly 4499 ms since capture=1000 -> still fresh!
        gate.tick(5499)
        self.assertIsNone(gate.stop_tick)
        # Exactly 4500 ms since capture=1000 -> stale! GPU update at 5499 did NOT extend P-MODE!
        gate.tick(5500)
        self.assertEqual(gate.stop_tick, 5500)
        self.assertEqual(gate.stop_reason, "missing or stale pmode")

    def test_09_independent_pmode_observer_exit_stops_connection(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "die.py"
            script.write_text("import sys; sys.exit(1)\n", encoding="utf-8")
            pm = Child([sys.executable, "-u", str(script)], root, "pmode")
            try:
                pm.process.wait(timeout=3)
                pm.reader.join(timeout=1)
                with self.assertRaisesRegex(ValueError, "pmode:"):
                    pm.healthy()
            finally:
                close_owned(pm, 1)

    def test_10_overlapping_pmode_task_launch_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "idle.py"
            script.write_text("import sys, time\nfor _ in sys.stdin:\n    time.sleep(2)\n", encoding="utf-8")
            pm = Child([sys.executable, "-u", str(script)], root, "pmode")
            try:
                pm.request("sample")
                # Second overlapping request MUST be rejected while first is pending.
                with self.assertRaisesRegex(ValueError, "unexpected response"):
                    pm.request("sample")
            finally:
                close_owned(pm, 0)
        # Static verification that PModeTaskObservation.ps1 rejects non-Ready / running instances before launch.
        ps_text = (CANDIDATE / "live" / "PModeTaskObservation.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("$before.state -ne 3 -or $before.instances -ne 0", ps_text)
        self.assertIn("MultipleInstances -ne 2", ps_text)

    def test_11_recovery_pmode_missing_or_non_performance_holds(self):
        # Case A: P-MODE goes stale during recovery -> HOLD, post_clean=False.
        gate = Gate(MEMORY, BINDING, CURSORS, IDENTITY.ppid, 60000, lambda e, **f: None)
        ctx = {}
        obs_frames_plan_b(gate, ctx, 1000)
        pres_frame(gate, ctx, 1000)
        r1.apply_frame(gate, {"kind": "lease", "capture": 1000}, 1000, ctx)
        r1.apply_frame(gate, {"kind": "start"}, 1000, ctx)
        gate.bind(IDENTITY, 1010)
        gate.start_marker(IDENTITY.pid, IDENTITY.filetime, 1020)
        for phase in (*PHASES, "complete"):
            gate.worker_phase(phase, 1030, 1030)
        gate.released(1100, 0)
        for off in range(250, 6000, 250):
            t = 1100 + off
            gate.tick(t)
            if gate.state == "hold":
                break
            obs_frames_plan_b(gate, ctx, t, include_pmode=False)
            pres_frame(gate, ctx, t)
        self.assertEqual(gate.state, "hold")
        self.assertEqual(gate.stop_reason, "missing or stale pmode")
        self.assertEqual(gate.recovered, 0)
        self.assertFalse(gate.post_clean)

        # Case B: P-MODE becomes Balanced during recovery -> HOLD.
        gate2 = Gate(MEMORY, BINDING, CURSORS, IDENTITY.ppid, 60000, lambda e, **f: None)
        ctx2 = {}
        obs_frames_plan_b(gate2, ctx2, 1000)
        pres_frame(gate2, ctx2, 1000)
        r1.apply_frame(gate2, {"kind": "lease", "capture": 1000}, 1000, ctx2)
        r1.apply_frame(gate2, {"kind": "start"}, 1000, ctx2)
        gate2.bind(IDENTITY, 1010)
        gate2.start_marker(IDENTITY.pid, IDENTITY.filetime, 1020)
        for phase in (*PHASES, "complete"):
            gate2.worker_phase(phase, 1030, 1030)
        gate2.released(1100, 0)
        obs_frames_plan_b(gate2, ctx2, 1500, pmode_val="Balanced")
        self.assertEqual(gate2.state, "hold")
        self.assertIn("P-MODE not Performance", gate2.stop_reason)

        # Case C: Connection.next_action requires fresh P-MODE after tail_after before sending finish.
        link = connect.Connection(CURSORS, modules_required=False, module_evidence_mode=r1.INTERNAL_CENSUS_MODE)
        channels = {n: {"before": c, "after": c, "oldest": 1, "status": "ok", "count": 0, "records": []}
                    for n, c in CURSORS.items()}
        for kind in ("ram", "gpu", "pmode"):
            link.observation({"kind": kind, "capture": 1000}, 1000)
        link.observation({"kind": "events", "capture": 1000, "channels": channels}, 1000)
        link.observation({"kind": "presence", "capture": 1000, "competitors": [], "named_events": []}, 1000)
        self.assertEqual(link.next_action(1000)["kind"], "lease")
        self.assertEqual(link.next_action(1000)["kind"], "start")
        link.status({"event": "worker_exit", "tick": 1100})
        link.status({"event": "recovery", "tick": 2000, "streak": 3})
        # Update ram, gpu, events, presence past tail_after=2000, but NOT pmode -> must NOT finish!
        link.observation({"kind": "ram", "capture": 2100}, 2100)
        link.observation({"kind": "gpu", "capture": 2100}, 2100)
        link.observation({"kind": "events", "capture": 2100, "channels": channels}, 2100)
        link.observation({"kind": "presence", "capture": 2200, "competitors": [], "named_events": []}, 2200)
        self.assertEqual(link.next_action(2200)["kind"], "lease")
        self.assertIsNone(link.next_action(2200))
        # Now deliver fresh P-MODE after tail_after=2000, followed by fresh presence -> finish!
        link.observation({"kind": "pmode", "capture": 2300}, 2350)
        link.observation({"kind": "presence", "capture": 2400, "competitors": [], "named_events": []}, 2400)
        self.assertEqual(link.next_action(2400)["kind"], "finish")

    def test_12_pmode_shutdown_audit_failure_holds_and_preserves_both_locks(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = "r11d2r2a-pmode-audit-fail"
            lease_dir = root / f"{run_id}.lease-control"
            lease_dir.mkdir()
            ctrl = ExternalLeaseController(run_id, GEN, TOKEN, expiry_ms=5000, created_tick=0)
            ctrl.renew(renew_frame(run_id, 1, issued_tick=100), 100)
            chan = FileLeaseChannel(lease_dir, ctrl)
            cap = {"run_id": run_id, "wall_ms": 60000, "event_cursors": CURSORS,
                   "module_evidence_mode": r1.INTERNAL_CENSUS_MODE}
            doc = make_r1_candidate_outcome()
            link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
            sources = SimpleNamespace(
                start=lambda: None,
                close=lambda: [
                    {"name": "gpu-host", "released": True, "exit": 0, "shutdown_audit_ok": True},
                    {"name": "pmode", "released": True, "exit": 0, "shutdown_audit_ok": False,
                     "shutdown_audit_error": "PModeProbe shutdown audit mismatch: protected_pin"},
                ],
            )
            def start_sup(_log, token):
                with patch.object(r1.os, "getppid", return_value=os.getpid()):
                    d = r1.reserve(root, run_id, token)
                r1.exclusive_json(d / "outcome.json", doc)
                return SimpleNamespace(close_input=lambda: None, join=lambda _t: 0,
                                       stdout_error=None, stderr=SimpleNamespace(error=None))
            with patch.object(connect, "drive", return_value=(link, None)), \
                 patch.object(r1, "tick", return_value=200):
                res = connect.run_connection(root, cap, lambda _log: sources, start_sup, external_lease=chan)
            self.assertEqual(res["state"], "hold")
            self.assertIn("shutdown audit unconfirmed", res["reason"])
            self.assertTrue((root / r1.ADMISSION_LOCK).exists())
            self.assertTrue((root / r1.CONNECTION_LOCK).exists())
            rc, rec = recover_cli(root, run_id)
            self.assertEqual(rc, 0)
            self.assertEqual(rec["state"], "hold")

    def test_13_external_ssh_disconnect_independent_stop_and_recovery_with_pmode(self):
        # Plan B equivalent of R11D-1-R1 test_20: external_stop stops worker, preserves recovery with independent pmode.
        journal = []
        gate = Gate(MEMORY, BINDING, CURSORS, IDENTITY.ppid, 60000, lambda e, **f: journal.append((e, f)))
        ctx = {}
        obs_frames_plan_b(gate, ctx, 1000)
        pres_frame(gate, ctx, 1000)
        r1.apply_frame(gate, {"kind": "lease", "capture": 1000}, 1000, ctx)
        r1.apply_frame(gate, {"kind": "start"}, 1000, ctx)
        gate.bind(IDENTITY, 1010)
        gate.start_marker(IDENTITY.pid, IDENTITY.filetime, 1020)
        r1.apply_frame(gate, {"kind": "external_stop", "reason": "external control lease expired", "capture": 1200}, 1200, ctx)
        self.assertEqual(gate.stop_tick, 1200)
        self.assertEqual(gate.external_stop_tick, 1200)
        gate.released(1300, 1)
        self.assertEqual(gate.state, "post")
        for off in range(250, 8001, 250):
            t = 1300 + off
            gate.tick(t, connected=True)
            obs_frames_plan_b(gate, ctx, t)
            pres_frame(gate, ctx, t)
        self.assertGreaterEqual(gate.recovered, 3)
        gate.close_recovery(9300)
        self.assertTrue(gate.post_clean)
        self.assertEqual(gate.state, "hold")
        self.assertEqual(gate.finalize(9300, False), "hold")

        # True internal EOF during post still holds.
        gate2 = Gate(MEMORY, BINDING, CURSORS, IDENTITY.ppid, 60000, lambda e, **f: None)
        ctx2 = {}
        obs_frames_plan_b(gate2, ctx2, 1000)
        pres_frame(gate2, ctx2, 1000)
        r1.apply_frame(gate2, {"kind": "lease", "capture": 1000}, 1000, ctx2)
        r1.apply_frame(gate2, {"kind": "start"}, 1000, ctx2)
        gate2.bind(IDENTITY, 1010)
        gate2.released(1300, 1)
        gate2.tick(1400, connected=False)
        self.assertEqual(gate2.state, "hold")
        self.assertEqual(gate2.stop_reason, "control disconnected")

    def test_14_both_locks_released_only_when_gpu_host_and_pmode_audits_pass(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = "r11d2r2a-pass"
            lease_dir = root / f"{run_id}.lease-control"
            lease_dir.mkdir()
            ctrl = ExternalLeaseController(run_id, GEN, TOKEN, expiry_ms=5000, created_tick=0)
            ctrl.renew(renew_frame(run_id, 1, issued_tick=100), 100)
            chan = FileLeaseChannel(lease_dir, ctrl)
            cap = {"run_id": run_id, "wall_ms": 60000, "event_cursors": CURSORS,
                   "module_evidence_mode": r1.INTERNAL_CENSUS_MODE}
            doc = make_r1_candidate_outcome()
            link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
            sources = SimpleNamespace(
                start=lambda: None,
                close=lambda: [
                    {"name": "gpu-host", "released": True, "exit": 0, "shutdown_audit_ok": True},
                    {"name": "pmode", "released": True, "exit": 0, "shutdown_audit_ok": True},
                    {"name": "presence", "released": True, "exit": 0},
                ],
            )
            def start_sup(_log, token):
                with patch.object(r1.os, "getppid", return_value=os.getpid()):
                    d = r1.reserve(root, run_id, token)
                r1.exclusive_json(d / "outcome.json", doc)
                return SimpleNamespace(close_input=lambda: None, join=lambda _t: 0,
                                       stdout_error=None, stderr=SimpleNamespace(error=None))
            with patch.object(connect, "drive", return_value=(link, None)), \
                 patch.object(r1, "tick", return_value=200):
                res = connect.run_connection(root, cap, lambda _log: sources, start_sup, external_lease=chan)
            self.assertEqual(res["state"], "pass")
            self.assertFalse((root / r1.ADMISSION_LOCK).exists())
            self.assertFalse((root / r1.CONNECTION_LOCK).exists())
            rc, rec = recover_cli(root, run_id)
            self.assertEqual(rc, 0)
            self.assertEqual(rec["state"], "pass")

    def test_15_internal_dll_census_missing_still_holds_under_plan_b(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "worker"
            work.mkdir()
            cap = {
                "run_id": "r11d2r2a-census-miss",
                "process_index": 1,
                "executable": r"C:\llama-build\automation\d53r11c\runtime\evox2-pp-a0.exe",
                "module_evidence_mode": r1.INTERNAL_CENSUS_MODE,
            }
            owned = SimpleNamespace(identity=IDENTITY)
            passed, detail = r1.audit_worker_detailed(cap, work, owned, None, phase_qpc={"validate": 1, "backend_teardown": 2})
            self.assertFalse(passed)
            self.assertEqual(detail["failure_class"], "evidence_fail")
            self.assertIn("missing internal module-census.json", detail["error"])

    def test_16_option_b_approval_gate_and_powershell_static_contracts(self):
        # Verify WindowsSources rejects config that only has Option A approval.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_ps = root / "powershell.exe"
            fake_ps.write_bytes(b"x")
            cfg = {
                "powershell": {"path": str(fake_ps)},
                "hardware": HARDWARE,
                "pmode_task_option_a_approved": True,
                "pmode_task_limit": 40,
            }
            cap = {"binding": GPU_BINDING, "wall_ms": 15000}
            with self.assertRaisesRegex(ValueError, "Option B approval missing"):
                connect.WindowsSources(cfg, cap, root)

        # Verify UTF-8 BOM, no $input, and Plan B separation in PS1 files.
        for name in ("PModeTaskObservation.ps1", "Read-PpPModeObserver.ps1", "Read-PpGpuHost.ps1"):
            p = CANDIDATE / "live" / name
            raw = p.read_bytes()
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), f"Missing UTF-8 BOM: {name}")
            text = raw.decode("utf-8-sig")
            self.assertNotIn("$input", text.lower(), f"$input found in {name}")
        gpu_host_text = (CANDIDATE / "live" / "Read-PpGpuHost.ps1").read_text(encoding="utf-8-sig")
        self.assertNotIn("Read-PModeTaskObservation", gpu_host_text)
        self.assertNotIn("Schedule.Service", gpu_host_text)
        pmode_obs_text = (CANDIDATE / "live" / "Read-PpPModeObserver.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("Initialize-PModeHostAudit", pmode_obs_text)
        self.assertIn("Read-PModeTaskObservation -TaskTimeoutMs $TaskTimeoutMs", pmode_obs_text)
        self.assertIn("Assert-PModeShutdownAudit", pmode_obs_text)
        self.assertEqual(GAPS["pmode"], 4500)
        self.assertEqual(GAPS["gpu"], 4500)
        self.assertEqual(adapters.GPU_SPAN, 1000)
        self.assertEqual(adapters.PMODE_SPAN, 2500)


if __name__ == "__main__":
    unittest.main()
