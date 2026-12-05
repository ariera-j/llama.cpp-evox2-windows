from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch

from audit_hip_i3_c3 import audit_limited_driver
from hip_i3_b1_interface import audit_limited_gpu_probe, audit_ro_gpu_qual_probe
from hip_i3_c3_contract import ADLX, BINDING, LIMITED, LIMITED_DEADLINES, LIMITED_EXE, LIMITED_LIMITS, LIMITED_SETTINGS, capsule
from hip_i3_contract import GIB, parse
from hip_i3_live_adapter import pdh
from hip_i3_state import MONITOR_KEYS
from hip_i3_supervisor import Run, handshake, limited_ready
from test_hip_i3_c3 import CHILD, HARDWARE, ID, RAM, approval, live_clock, wddm_row
import test_hip_i3_c3

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"


class LimitedTests(TestCase):
    def setUp(self):
        self.lines = (EVIDENCE / "limited-probe.jsonl").read_bytes().splitlines(keepends=True)
        self.rows = list(map(parse, self.lines))
        self.binding = (EVIDENCE / "adapter-binding.json").read_bytes()
        bound = parse(self.binding)
        self.approval = approval(LIMITED, offline=False) | {
            "scope": "limited-gpu-probe", "limits": LIMITED_LIMITS, "deadlines": LIMITED_DEADLINES,
            "hardware": {k: bound[k] for k in ("gpu_index", "gpu_name", "adapter_luid", "pci_instance", "adlx_sha256")}
            | {"binding_sha256": LIMITED_SETTINGS["gpu_binding"]["binding_sha256"]},
        }
        self.approval["pins"].update(LIMITED_SETTINGS["pins"])
        self.approval["pins"][str(ADLX)] = bound["adlx_sha256"]
        self.approval["pins"][str(BINDING)] = self.approval["hardware"]["binding_sha256"]
        self.boot = bound["boot_filetime"]

    def bare_run(self):
        run = object.__new__(Run)
        run.approval = self.approval
        run.binding_bytes = self.binding
        run.pre_audit = {"boot_filetime": self.boot}
        run.gate = test_hip_i3_c3.GateTests().live_ready(LIMITED)[0]
        return run

    def test_capability_and_argv_are_fixed(self):
        capsule(self.approval, LIMITED, ID)
        argv = self.bare_run().limited_argv()
        self.assertEqual(argv[:5], [str(LIMITED_EXE), "67108864", "5000", "30000", "5000"])
        self.assertEqual(argv[-1], "Local\\Evox2I3Load-" + ID)
        for change in ({"scope": "c3-non-model"}, {"runs": 2}, {"fault": "ram-update-stall"},
                       {"pins": self.approval["pins"] | {str(LIMITED_EXE): "0" * 64}},
                       {"limits": LIMITED_LIMITS | {"gpu_physical_bound_bytes": 0}}):
            with self.subTest(change=list(change)), self.assertRaises(ValueError):
                capsule(self.approval | change, LIMITED, ID)

    def test_argv_rejects_wrong_boot_binding_and_full_charge_failure(self):
        run = self.bare_run()
        run.pre_audit["boot_filetime"] += 1
        with self.assertRaisesRegex(ValueError, "StartTime"):
            run.limited_argv()
        run = self.bare_run()
        run.binding_bytes += b" "
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            run.limited_argv()
        run = self.bare_run()
        run.gate.ram = RAM | {"available": 4 * GIB}
        with self.assertRaisesRegex(ValueError, "full-charge"):
            run.limited_argv()

    def test_ready_record_cannot_substitute_pid_filetime_or_tick(self):
        ready = self.rows[0]
        child = [ready["pid"], ready["creation_filetime"]]
        tick = ready["ticks_ms"]
        self.assertEqual(limited_ready(self.lines[0], child, tick, tick), child)
        for change in ({"pid": ready["pid"] + 1}, {"creation_filetime": child[1] + 1},
                       {"ticks_ms": tick + 1}, {"alloc_bytes": 1}, {"schema": True}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                limited_ready(json.dumps(ready | change), child, tick, tick)

    def test_file_handshake_waits_for_complete_record_or_cancellation(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "child.stdout.log"
            path.write_bytes(self.lines[0])
            self.assertEqual(handshake(path, Event(), 1), (self.lines[0],))
            path.write_bytes(self.lines[0].rstrip())
            cancel = Event()
            cancel.set()
            self.assertIsNone(handshake(path, cancel, 1))
            path.write_bytes(b"x" * 32769)
            with self.assertRaisesRegex(ValueError, "oversized"):
                handshake(path, Event(), 1)

    def test_pending_pid_is_bounded_and_other_monitors_are_mandatory(self):
        fixture = test_hip_i3_c3.GateTests()
        gate, _ = fixture.live_ready(LIMITED)
        signals = []
        gate.permit(5003, CHILD, CHILD, signals.append)
        self.assertEqual(signals, ["heartbeat", "start"])
        gate.lease = 10001
        gate.beat = 9000
        gate.samples = dict.fromkeys(gate.running_required - {"pid"}, 9400)
        self.assertIsNone(gate.violation(9502))
        self.assertEqual(gate.violation(9503), "PID GPU qualification deadline")
        gate, _ = fixture.live_ready(LIMITED)
        del gate.samples["pid_ram"]
        with self.assertRaisesRegex(ValueError, "all profile"):
            gate.permit(5003, CHILD, CHILD, signals.append)

    def test_allocation_admission_and_pid_staleness(self):
        fixture = test_hip_i3_c3.GateTests()
        gate, _ = fixture.live_ready(LIMITED)
        gate.permit(5003, CHILD, CHILD, lambda _: None)
        gate.alloc_tick = 5101
        values = dict.fromkeys(MONITOR_KEYS["monitor"], 10)
        with self.assertRaisesRegex(ValueError, "predates allocation"):
            fixture.feed(gate, 5100, "pid", values, target=CHILD)
        fixture.feed(gate, 5102, "pid", values, target=CHILD)
        gate.lease = 10001
        gate.beat = 9000
        gate.samples.update(dict.fromkeys(gate.running_required - {"pid"}, 9400))
        self.assertEqual(gate.violation(9602), "monitor missing or stale: pid")

    def test_running_ram_and_commit_floor_reject(self):
        for values in (RAM | {"available": 4 * GIB - 1}, RAM | {"commit": RAM["limit"] - 4 * GIB + 1}):
            fixture = test_hip_i3_c3.GateTests()
            gate, _ = fixture.live_ready(LIMITED)
            gate.permit(5003, CHILD, CHILD, lambda _: None)
            with self.assertRaisesRegex(ValueError, "RAM or commit floor"):
                fixture.feed(gate, 5250, "ram", values, phase="Running", target=CHILD)

    def test_exact_pdh_identity_and_status(self):
        template = wddm_row(True)
        zero = json.loads(template["C3CounterEvidence"])
        valid = deepcopy(zero)
        valid[-2]["value"] = "67108864"
        samples, *_ = pdh(template | {"C3CounterEvidence": json.dumps(valid)}, "pid", HARDWARE, CHILD, live_clock(), limited=True)
        self.assertEqual(samples["pid_dedicated"], 67108864)
        for rows, changes in (
            (zero, {}), (valid[:-1], {}), (valid + valid[-2:-1], {}),
            (valid[:-2] + [valid[-2] | {"status": 2}, valid[-1]], {}),
            (valid[:-2] + [valid[-2] | {"path": valid[-2]["path"].replace("_phys_0", "_phys_1")}, valid[-1]], {}),
            (valid, {"TargetProcessStart": "2026-11-30T00:00:00.0000001Z"}),
            (valid, {"TargetPID": str(CHILD[0] + 1)}), (valid, {"PerfMonPidGpuStatus": "Unavailable"}),
        ):
            with self.subTest(changes=changes, count=len(rows)), self.assertRaises(ValueError):
                pdh(template | {"C3CounterEvidence": json.dumps(rows)} | changes,
                    "pid", HARDWARE, CHILD, live_clock(), limited=True)

    def test_replay_prior_qualification_and_allocation_only(self):
        ready = self.rows[0]
        result = audit_limited_gpu_probe(self.rows, expected_pid=ready["pid"],
            expected_creation_ft=ready["creation_filetime"], expected_bdf="0000:c5:00.0",
            alloc_bytes=67108864, exit_code=0)
        self.assertEqual((result["status"], result["pid_gpu_status"]), ("LIMITED_GPU_PROBE_PASS", "unverified"))
        ro = parse((EVIDENCE / "ro_gpu_qual_probe_r2.stdout.json").read_bytes())
        result = audit_ro_gpu_qual_probe(ro, exit_code=0, expected_bdf="0000:c5:00.0",
                                        expected_luid_high=0, expected_luid_low=55400)
        self.assertEqual(result["hip_runtime_version"], 71526333)

    def test_limited_replay_requires_held_capture_and_exact_argv(self):
        ready, alloc, final = self.rows[0], self.rows[4], self.rows[-1]
        start = ready["ticks_ms"]
        tick = alloc["ticks_ms"]
        beats = list(range(start, final["ticks_ms"], 250))
        pid_sample = {"capture_ms": tick + 200, "capture_hi_ms": tick + 220}
        probes = self.bare_run().limited_argv()
        run = {"child": [ready["pid"], ready["creation_filetime"]],
               "start_ms": start, "ready_ms": start, "spawn_ms": start - 1, "actual_exit": 0,
               "exit_ms": final["ticks_ms"] + 1, "wall_deadline_ms": start + 30000,
               "lease_deadline_ms": final["ticks_ms"] + 200, "beats": beats, "renewals": [start + 100],
               "process_requests": {"child": {"argv": probes}, "pid": {"ticks_ms": tick + 5}},
               "refs": {("pid", 1): pid_sample}}
        with TemporaryDirectory() as output:
            folder = Path(output)
            (folder / "child.stdout.log").write_bytes(b"".join(self.lines))
            (folder / "child.stderr.log").touch()
            (folder / "adapter-binding.json").write_bytes(self.binding)
            with patch("audit_hip_i3_c3.audit_windows", return_value=({"boot_filetime": self.boot}, None)):
                self.assertEqual(audit_limited_driver(folder, self.approval, run), 6)
                bad_refs = [{}, {("pid", 1): pid_sample | {"capture_hi_ms": run["exit_ms"]}}]
                for refs in bad_refs:
                    with self.assertRaisesRegex(ValueError, "allocation window"):
                        audit_limited_driver(folder, self.approval, run | {"refs": refs})
                run["process_requests"]["child"]["argv"] = probes + ["extra"]
                with self.assertRaisesRegex(ValueError, "argv"):
                    audit_limited_driver(folder, self.approval, run)
