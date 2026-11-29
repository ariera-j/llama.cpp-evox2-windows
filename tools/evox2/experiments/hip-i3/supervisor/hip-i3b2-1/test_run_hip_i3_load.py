"""Local mocks. No test contacts EVO-X2, loads a model or calls a GPU API."""
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

from hip_i3_contract import (BASE, B1, BASE_RAW, FULL, GIB, MAIN, MODEL_RAW, PRODUCT, MODULES,
                            capacity, jsonl, parse, pinned, raw_manifest, sha, validate_approval, verify_raw, write_json)
from hip_i3_events import NamedEvents
from hip_i3_b1_interface import prepare_b1
from hip_i3_state import Watch
from hip_i3_monitor import SOURCES
from hip_i3_supervisor import HERE
from audit_hip_i3_load import audit_dummy, audit_dummy_fault, audit_environment, audit_ledger, audit_model, audit_success
from run_hip_i3_load import conduct, main, remote_command
from windows_dummy_fault_harness import capsule, transport_fault

B1_DIR = Path(os.environ.get("HIP_I3_B1_DIR", HERE.parent / "hip-i3b1")).resolve()
RUN = "0123456789abcdef0123456789abcdef"
PREFIX = "Local\\Evox2I3Load-" + RUN
APP_SHA = "0" * 64
DEADLINES = {"renew_ms": 40, "lease_ms": 350, "heartbeat_interval_ms": 30, "ready_ms": 300,
             "grace_ms": 120, "exit_confirm_ms": 250, "ram_gap_ms": 180, "monitor_gap_ms": 2800,
             "adlx_gap_ms": 2800}
LIMITS = {"schema": 1, "expected_effective_mode": "none", "hip_runtime_version": 10000000,
          "start_ram_bytes": 16 * GIB, "end_ram_bytes": 16 * GIB, "ram_floor_bytes": 4 * GIB,
          "commit_floor_bytes": 4 * GIB, "budget_floor_bytes": 4 * GIB, "gpu_physical_bound_bytes": FULL,
          "gpu_nonlocal_bound_bytes": FULL, "pinned_nonlocal_bound_bytes": FULL, "wall_ms": 3000,
          "heartbeat_ms": 700, "max_sample_ms": 100}
RAM = {"available": 32 * GIB, "commit": 16 * GIB, "limit": 128 * GIB}
ADLX = {"vram": 0, "utilization": 0, "temperature": 40, "power": 10, "clock_mhz": 300}
MONITOR = dict.fromkeys(("dedicated", "shared", "pid_dedicated", "pid_shared", "page_reads",
                         "disk_read", "disk_write", "pages_input", "page_faults"), 0)


def approval(scope="offline-mock"):
    return {"schema": 1, "scope": scope, "run_id": RUN, "runs": 1, "expires_utc": int(time.time()) + 600,
            "pins": {}, "limits": LIMITS.copy(), "deadlines": DEADLINES.copy()}


# Real subprocess fixture only. Lifecycle and ledger tests use virtual ticks above.
PROCESS_DEADLINES = DEADLINES | {"ready_ms": 5000, "lease_ms": 1600, "renew_ms": 100,
                                "heartbeat_interval_ms": 60, "grace_ms": 700, "exit_confirm_ms": 1600,
                                "ram_gap_ms": 1200, "monitor_gap_ms": 4500, "adlx_gap_ms": 4500}
PROCESS_LIMITS = LIMITS | {"heartbeat_ms": 6500, "wall_ms": 12000}
PROCESS_TIMEOUT = 20


def dummy_entered_running(raw):
    try:
        return b"dummy start" in (raw / "child.stdout.log").read_bytes().splitlines()
    except FileNotFoundError:
        return False


def write_lines(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


class Contract(unittest.TestCase):
    def test_setting_valid(self):
        validate_approval(approval(), "offline-mock", RUN)

    def test_bool_is_not_uint(self):
        a = approval()
        a["limits"]["wall_ms"] = True
        with self.assertRaises(ValueError):
            validate_approval(a, "offline-mock", RUN)

    def test_invalid_numbers(self):
        for bad in (-1, FULL + 1, 1.5):
            with self.subTest(bad=bad):
                a = approval()
                a["limits"]["gpu_physical_bound_bytes"] = bad
                with self.assertRaises(ValueError):
                    validate_approval(a, "offline-mock", RUN)

    def test_duplicate_and_nonfinite(self):
        for data in (b'{"outer":{"a":1,"a":2}}', b'{"a":NaN}', b'{"a":Infinity}'):
            with self.subTest(data=data), self.assertRaises(ValueError):
                parse(data)

    def test_limits_cannot_be_relaxed(self):
        a = approval()
        a["limits"]["ram_floor_bytes"] -= 1
        with self.assertRaises(ValueError):
            validate_approval(a, "offline-mock", RUN)

    def test_deadline_order(self):
        a = approval()
        a["deadlines"]["renew_ms"] = a["deadlines"]["lease_ms"]
        with self.assertRaises(ValueError):
            validate_approval(a, "offline-mock", RUN)

    def test_hash_mismatch(self):
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            pinned(Path(__file__), APP_SHA)

    def test_approval_wrong_scope(self):
        with self.assertRaisesRegex(ValueError, "scope"):
            validate_approval(approval(), "non-model", RUN)

    def test_full_charge_hold(self):
        self.assertFalse(capacity(LIMITS, int(24.97 * GIB), 50 * GIB))
        self.assertTrue(capacity(LIMITS, 128 * GIB, 50 * GIB))

    def test_remote_pre_audit_is_isolated(self):
        cmd = remote_command("pre-audit", RUN, APP_SHA, "C:/tools/python.exe", "a" * 64)
        self.assertIn("-File", cmd)
        self.assertEqual(cmd[cmd.index("-Mode") + 1], "pre-audit")
        self.assertNotIn("-EncodedCommand", cmd)
        self.assertNotIn("model", cmd)
        with patch("run_hip_i3_load.conduct") as launch:
            self.assertEqual(main(["model"]), 3)
            launch.assert_not_called()

    def test_remote_command_rejects_injection(self):
        with self.assertRaises(ValueError):
            remote_command("pre-audit", RUN, APP_SHA, "C:/tools/python.exe&whoami", APP_SHA)

    def test_fault_capsule_separates_scope_case_and_hash(self):
        record = {"schema": 1, "scope": "windows-dummy-fault", "scenario": "lease-hang",
                  "approval": approval("non-model")}

        def check(contents, digest=None):
            data = json.dumps(contents).encode()
            return capsule(data, digest or hashlib.sha256(data).hexdigest(), RUN)

        self.assertEqual(check(record), record)
        for invalid in (record | {"scope": "non-model"}, record | {"scenario": "model"},
                        record | {"approval": approval("offline-mock")}):
            with self.subTest(invalid=invalid["scope"]), self.assertRaises(ValueError):
                check(invalid)
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            check(record, APP_SHA)

    def test_fault_transport_disconnect_targets_local_handle_after_start(self):
        process = MagicMock()
        process.__enter__.return_value = process
        process.poll.return_value = 1

        def conversation(proc, run, timeout, live, *, answer, on_status):
            on_status("ready")
            self.assertTrue(answer({}))
            proc.kill.assert_not_called()
            on_status("running")
            self.assertTrue(answer({}))
            proc.kill.assert_not_called()
            on_status("child_active")
            answer({})
            self.fail("deliberate disconnect did not end the transport")

        with tempfile.TemporaryDirectory() as temp, patch("subprocess.Popen", return_value=process), \
                patch("run_hip_i3_load.dialogue", side_effect=conversation):
            with self.assertRaisesRegex(ConnectionAbortedError, "local SSH disconnect"):
                transport_fault(["mock-ssh"], RUN, 5, Path(temp) / "transport.stderr", "disconnect-cooperative")
        process.kill.assert_called_once_with()

    def test_collection_bad_name(self):
        with self.assertRaises(ValueError):
            verify_raw(None, {"../fixture": {"sha256": APP_SHA, "bytes": 0}}, set())


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.rows, self.signals = [], []
        self.watch = Watch(approval(), lambda tick, kind, **fields: self.rows.append((tick, kind, fields)))
        self.watch.boot_deadline = 350

    def prepare(self):
        self.watch.renew(100, 400)
        for name, values in (("ram", RAM), ("monitor", MONITOR), ("adlx", ADLX)):
            self.watch.sample(100, name, 99, values)

    def activate(self):
        self.prepare()
        self.watch.launch(110, [4321, 99])
        self.watch.ready(120, [4321, 99], [4321, 99], self.signals.append)

    def test_normal(self):
        self.activate()
        self.watch.heartbeat(151, self.signals.append)
        self.watch.exit(200, 0, [4321, 99])
        self.assertEqual(self.signals, ["heartbeat", "start", "heartbeat"])
        self.assertEqual(self.watch.ended, "running")

    def test_start_without_lease(self):
        with self.assertRaisesRegex(ValueError, "launch gate"):
            self.watch.launch(100, [4321, 99])
        self.assertEqual(self.signals, [])

    def test_living_monitor_without_sample(self):
        self.watch.renew(100, 400)
        with self.assertRaisesRegex(ValueError, "launch gate"):
            self.watch.launch(110, [4321, 99])

    def test_waiting_lease_expiration(self):
        self.assertEqual(self.watch.violation(350), "upstream lease expired")

    def test_expired_in_ready(self):
        self.prepare()
        self.watch.launch(110, [4321, 99])
        self.assertEqual(self.watch.violation(400), "upstream lease expired")
        self.watch.stop(400, self.watch.violation(400), self.signals.append)
        self.assertEqual(self.signals, ["stop"])

    def test_delayed_lease_cannot_revive(self):
        self.activate()
        with self.assertRaisesRegex(ValueError, "expired"):
            self.watch.renew(400, 500)
        self.watch.stop(400, "upstream lease expired", self.signals.append)
        self.watch.renew(401, 500)
        self.assertEqual(self.watch.lease, 400)
        with self.assertRaisesRegex(ValueError, "forbidden"):
            self.watch.heartbeat(401, self.signals.append)

    def test_child_pid_mismatch(self):
        self.prepare()
        self.watch.launch(110, [4321, 99])
        with self.assertRaisesRegex(ValueError, "identity"):
            self.watch.ready(120, [4444, 99], [4321, 99], self.signals.append)

    def test_child_starttime_and_reuse(self):
        self.prepare()
        self.watch.launch(110, [4321, 99])
        with self.assertRaisesRegex(ValueError, "identity"):
            self.watch.ready(120, [4321, 98], [4321, 100], self.signals.append)
        self.watch.stop(120, "identity", self.signals.append)
        with self.assertRaisesRegex(ValueError, "kill identity"):
            self.watch.escalate(240, [4321, 100], lambda: self.fail("terminated reused PID"))

    def test_monitor_stale_or_future(self):
        self.activate()
        self.assertEqual(self.watch.violation(279), "monitor missing or stale")
        for bad_tick in (98, 101, 299):
            with self.assertRaises(ValueError):
                self.watch.sample(102, "ram", bad_tick, RAM | {"available": None} if bad_tick == 101 else RAM)

    def test_fresh_sample_cannot_revive_expired_monitor(self):
        self.activate()
        with self.assertRaisesRegex(ValueError, "after an existing deadline expired"):
            self.watch.sample(279, "ram", 279, RAM)
        self.assertEqual(self.watch.violation(279), "monitor missing or stale")

    def test_monitor_process_exit(self):
        self.activate()
        self.assertEqual(self.watch.violation(130, monitor_alive=False), "monitor missing or stale")

    def test_memory_floor(self):
        self.activate()
        with self.assertRaisesRegex(ValueError, "floor"):
            self.watch.sample(140, "ram", 138, RAM | {"available": GIB})

    def test_wall_before_signal(self):
        self.activate()
        self.watch.lease = 3600
        self.watch.samples = dict.fromkeys(self.watch.gaps, 3105)
        self.watch.beat = 3090
        self.assertEqual(self.watch.violation(3110), "wall timeout")
        with self.assertRaisesRegex(ValueError, "forbidden"):
            self.watch.heartbeat(3110, self.signals.append)

    def test_downstream_expiry(self):
        self.activate()
        self.watch.lease = 990
        self.watch.samples = dict.fromkeys(self.watch.gaps, 810)
        self.assertEqual(self.watch.violation(820), "downstream heartbeat expired")

    def test_grace_and_confirmation(self):
        self.activate()
        self.watch.stop(150, "dummy", self.signals.append)
        with self.assertRaisesRegex(ValueError, "window"):
            self.watch.escalate(269, [4321, 99], lambda: self.fail("premature termination"))
        self.watch.escalate(270, [4321, 99], lambda: self.signals.append("kill"))
        self.watch.exit(300, 125, [4321, 99])
        self.assertEqual(self.signals[-2:], ["stop", "kill"])

    def test_cooperative_stop(self):
        self.activate()
        self.watch.stop(150, "dummy", self.signals.append)
        self.watch.exit(160, 2, [4321, 99])
        self.assertEqual(self.signals[-1], "stop")
        self.assertEqual(self.watch.ended, "stopping")


@unittest.skipUnless(sys.platform == "linux", "portable subprocess fixture requires Linux /proc")
class SubprocessMock(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.a = approval() | {"deadlines": PROCESS_DEADLINES, "limits": PROCESS_LIMITS}
        self.approval_path = self.base / "fixture-approval.json"
        write_json(self.approval_path, self.a)
        self.digest = sha(self.approval_path)
        self.raw = self.base / RUN

    def command(self, behavior, sources=HERE):
        return [sys.executable, "-I", "-B", str(sources / "hip_i3_supervisor.py"), "--mode", "offline-mock",
                "--run-id", RUN, "--out-root", str(self.base), "--approval", str(self.approval_path),
                "--approval-sha", self.digest, "--behavior", behavior]

    def diagnostics(self):
        files = [self.base / "supervisor.stderr", self.raw / "supervisor.jsonl", self.raw / "driver.jsonl",
                 self.raw / "child.stdout.log", self.raw / "child.stderr.log"]
        return "\n".join(f"{path.name}: {path.read_text(errors='replace')[-4000:]}"
                         for path in files if path.is_file())

    def run_fixture(self, behavior="normal", answer=lambda _: True, *, on_status=lambda _: None, sources=HERE):
        try:
            return conduct(self.command(behavior, sources), RUN, PROCESS_TIMEOUT, self.base / "supervisor.stderr",
                           True, answer, on_status=on_status)
        except (OSError, ValueError, subprocess.SubprocessError) as failure:
            failure.add_note(self.diagnostics())
            raise

    def clean_run(self, sources=HERE):
        code, manifest = self.run_fixture(sources=sources)
        self.assertEqual(code, 0, self.diagnostics())
        self.assertEqual(parse((self.base / (RUN + ".raw-manifest.json")).read_bytes()), manifest, self.diagnostics())
        result = audit_dummy(self.raw, self.a, self.digest, manifest)
        self.assertEqual(result["status"], "MOCK_PASS", (result, self.diagnostics()))
        self.assertEqual(result["monitor_source"], "synthetic")
        self.assertEqual(result["verified_scope"], "dummy_supervision")
        return manifest, result

    def test_real_dummy_and_raw(self):
        manifest, _ = self.clean_run()
        (self.raw / "child.stdout.log").write_bytes(b"changed")
        self.assertIn("SHA-256", audit_dummy(self.raw, self.a, self.digest, manifest)["reason"])

    def test_slow_child_start(self):
        import shutil
        sources = self.base / "sources"
        sources.mkdir()
        for name in ("hip_i3_supervisor", "hip_i3_contract", "hip_i3_events", "hip_i3_state", "dummy_child"):
            shutil.copyfile(HERE / f"{name}.py", sources / f"{name}.py")
        child = sources / "dummy_child.py"
        body = child.read_text()
        child.write_text(body.replace("def main(directory, prefix, behavior):",
                                      "def main(directory, prefix, behavior):\n    time.sleep(1.1)"))
        _, result = self.clean_run(sources)
        evidence = result["evidence"]
        self.assertGreaterEqual(evidence["start_ms"] - evidence["spawn_ms"], 1100, self.diagnostics())

    def test_raw_missing_and_corrupt(self):
        manifest, _ = self.clean_run()
        path = self.raw / "driver.jsonl"
        path.write_bytes(path.read_bytes() + b'{"incomplete":')
        corrupt = raw_manifest(self.raw, set(manifest))
        self.assertIn("incomplete", audit_dummy(self.raw, self.a, self.digest, corrupt)["reason"])
        path.unlink()
        self.assertIn("missing raw artifact", audit_dummy(self.raw, self.a, self.digest, manifest)["reason"])

    def test_exit_code_disagreement(self):
        manifest, _ = self.clean_run()
        path = self.raw / "driver.jsonl"
        path.write_bytes(path.read_bytes().replace(b'"exit_code": 0', b'"exit_code": 5'))
        self.assertIn("driver_end differs", audit_dummy(self.raw, self.a, self.digest,
                                                        raw_manifest(self.raw, set(manifest)))["reason"])

    def test_synthetic_source_required(self):
        manifest, _ = self.clean_run()
        path = self.raw / "supervisor.jsonl"
        rows = jsonl(path)
        rows[0].pop("monitor_source")
        write_lines(path, rows)
        report = audit_dummy(self.raw, self.a, self.digest, raw_manifest(self.raw, set(manifest)))
        self.assertEqual(report["status"], "FAIL")
        self.assertIn("declare synthetic", report["reason"])

    def test_event_collision(self):
        first = NamedEvents(PREFIX, self.base, create=True)
        self.addCleanup(first.close)
        with self.assertRaises(FileExistsError):
            NamedEvents(PREFIX, self.base, create=True)
        self.assertFalse(first.signaled("start"))

    def test_no_first_lease(self):
        code, manifest = self.run_fixture(answer=lambda _: False)
        self.assertEqual(code, 1, self.diagnostics())
        self.assertNotIn("driver.jsonl", manifest)
        rows = jsonl(self.raw / "supervisor.jsonl")
        self.assertFalse(any(row["kind"] in ("spawn", "ready", "start") for row in rows), self.diagnostics())
        self.assertEqual([row["reason"] for row in rows if row["kind"] == "stop"],
                         ["upstream lease expired"], self.diagnostics())

    def check_stopped(self, stop_reason, *, forced=False):
        rows = jsonl(self.raw / "supervisor.jsonl")
        details = self.diagnostics()
        self.assertTrue(dummy_entered_running(self.raw), details)
        try:
            evidence = audit_ledger(rows, self.a, self.digest)
        except (ValueError, KeyError) as failure:
            self.fail(f"invalid stop ledger: {failure}\n{details}")
        self.assertIsNotNone(evidence["start_ms"], details)
        self.assertEqual(evidence["faults"], [], details)
        self.assertEqual((evidence["stop"] or {}).get("reason"), stop_reason, details)
        self.assertLessEqual(evidence["start_ms"], evidence["stop"]["ticks_ms"], details)
        self.assertEqual(evidence["actual_exit"], -9 if forced else 2, details)
        self.assertEqual(rows[-1]["from_phase"], "confirming" if forced else "stopping", details)
        self.assertEqual(evidence["terminate"] is not None, forced, details)
        if not forced:
            self.assertLess(evidence["exit_ms"], evidence["stop"]["grace_deadline_ms"], details)

    def run_fault(self, scenario, behavior):
        try:
            triggered, code, manifest = transport_fault(self.command(behavior), RUN, PROCESS_TIMEOUT,
                                                         self.base / "supervisor.stderr", scenario)
        except (OSError, ValueError, subprocess.SubprocessError) as failure:
            failure.add_note(self.diagnostics())
            raise
        self.assertTrue(triggered, self.diagnostics())
        self.assertEqual(code, 1, self.diagnostics())
        self.assertEqual(parse((self.base / (RUN + ".raw-manifest.json")).read_bytes()), manifest)
        report = audit_dummy_fault(self.raw, self.a, self.digest, manifest, scenario)
        self.assertEqual(report["status"], "DUMMY_FAULT_PASS", (report, self.diagnostics()))
        return manifest

    def test_cooperative_on_lease_expiration(self):
        manifest = self.run_fault("lease-cooperative", "cooperative")
        self.assertEqual(audit_dummy(self.raw, self.a, self.digest, manifest)["status"], "FAIL")
        wrong = audit_dummy_fault(self.raw, self.a, self.digest, manifest, "eof-cooperative")
        self.assertEqual(wrong["status"], "FAIL")
        self.assertIn("wrong stop reason", wrong["reason"])

    def test_hung_child_grace_escalation(self):
        self.run_fault("lease-hang", "hang")

    def test_controller_pipe_disconnect(self):
        self.run_fault("eof-cooperative", "cooperative")

    def test_controller_process_death(self):
        helper = """
import pathlib, subprocess, sys, time
from run_hip_i3_load import dialogue
raw = pathlib.Path(sys.argv[1])
run_id = sys.argv[2]
states = []
with open(sys.argv[3], "wb") as errors:
    p = subprocess.Popen(sys.argv[4:], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors)

    def answer(frame):
        if "child_active" in states and (raw / "child.stdout.log").read_bytes().splitlines() == [b"dummy start"]:
            print("running", flush=True)
            time.sleep(60)
        return True

    dialogue(p, run_id, 20, True, answer=answer, on_status=states.append)
"""
        # The orphaned supervisor observes EOF; success requires the independently written terminal ledger.
        parent = subprocess.Popen([sys.executable, "-B", "-c", helper, str(self.raw), RUN,
                                   str(self.base / "supervisor.stderr"), *self.command("cooperative")],
                                  stdout=subprocess.PIPE, cwd=HERE)
        try:
            import select
            self.assertTrue(select.select([parent.stdout], [], [], PROCESS_TIMEOUT)[0], self.diagnostics())
            self.assertEqual(parent.stdout.readline(), b"running\n", self.diagnostics())
        finally:
            if parent.poll() is None:
                parent.kill()
                parent.wait(timeout=3)
            parent.stdout.close()
        sidecar = self.base / (RUN + ".raw-manifest.json")
        until = time.monotonic() + 6
        manifest = None
        while time.monotonic() < until:
            if sidecar.exists():
                data = sidecar.read_bytes()
                if data.endswith(b"\n"):
                    manifest = parse(data)
                    break
            time.sleep(0.02)
        self.assertIsNotNone(manifest, self.diagnostics())
        verify_raw(self.raw, manifest, BASE_RAW)
        self.check_stopped("upstream disconnected")

    def test_no_second_run_same_id(self):
        self.clean_run()
        with self.assertRaisesRegex(ValueError, "terminal record missing"):
            conduct(self.command("normal"), RUN, 5, self.base / "second.stderr", True)

    def test_hash_rejection_before_launch(self):
        self.approval_path.write_bytes(self.approval_path.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "terminal record missing"):
            self.run_fixture()
        self.assertFalse(self.raw.exists())


class ModelReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not B1_DIR.is_dir():
            raise unittest.SkipTest("B1-1 fixed bundle not present; set HIP_I3_B1_DIR")
        for name, digest in B1.items():
            pinned(B1_DIR / name, digest)
        pinned(B1_DIR / "tests/test_hip_i3b1.py",
               next(line.split()[0] for line in (HERE / "B1-VERIFICATION.txt").read_text().splitlines()
                    if line.endswith("  tests/test_hip_i3b1.py")))
        pinned(B1_DIR / "make_reference.py",
               next(line.split()[0] for line in (HERE / "B1-VERIFICATION.txt").read_text().splitlines()
                    if line.endswith("  make_reference.py")))
        sys.path.insert(0, str(B1_DIR))
        try:
            spec = importlib.util.spec_from_file_location("i3b1_fixture", B1_DIR / "tests/test_hip_i3b1.py")
            cls.fixture = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cls.fixture)
        finally:
            sys.path.pop(0)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.raw = self.base / "raw"
        self.raw.mkdir()
        self.a = approval("model")
        self.a["limits"] = {k: v for k, v in self.fixture.LIMITS.items() if not k.startswith("supervisor_")}
        self.a["expected_pmode"] = "Performance"
        self.a["model"] = {"path": self.fixture.MODEL, "size": 93_484_237_760,
                           "mtime_filetime_100ns": 134000000000100000, "change_control": "synthetic fixture"}
        self.a["load_mode"] = "none"
        self.a["source"] = {"main": MAIN, "base": BASE, "product": PRODUCT, "sdk": "10.0.0", "arch": "gfx1151",
                            "device": "ROCm0", "build": "a" * 40, "patch": B1["hip-i3b1.patch"],
                            "driver": B1["driver/model-load-diag.cpp"], "audit": B1["audit.py"],
                            "reference": B1["reference/fast-reference.json"]}
        self.a["bound_evidence"] = dict.fromkeys(("gpu_physical_bound_bytes", "gpu_nonlocal_bound_bytes",
                                                 "pinned_nonlocal_bound_bytes", "stop_latency"), APP_SHA)
        modules = {self.fixture.MODULE_DIR + "/" + name: APP_SHA for name in MODULES}
        self.a["pins"] = modules | {"C:/diagnostic/fast-reference.json": B1["reference/fast-reference.json"]}
        self.a["pins"].update({"C:/diagnostic/" + name: APP_SHA for name in
                               ("evox2-model-load-diag.exe", "evox2-build.json", "monitor-llamaprocess.ps1",
                                "monitor-evox2ramdetail.ps1", "evox2-adlx-gpu-monitor.exe", "evox2.memory.psm1")})
        self.own = [self.fixture.LIMITS["supervisor_pid"], self.fixture.LIMITS["supervisor_start_100ns"]]
        self.child = [999, self.fixture.UTC]
        self.rows = self.fixture.fixture_events()
        for row in self.rows:
            row["ticks_ms"] += 5000
            if row["kind"] == "sample":
                row["sample_start_ticks_ms"] += 5000
        self.snapshots = self.make_environment()
        for name in MODEL_RAW:
            if not (self.raw / name).exists():
                (self.raw / name).write_bytes(b"fixture\n" if name not in BASE_RAW else b"")
        config = self.raw / "driver-config.json"
        config.write_text(json.dumps(self.fixture.LIMITS), encoding="utf-8")
        write_json(self.raw / "provenance.json.actual", {"pins": self.a["pins"], "source": self.a["source"],
                                                          "model": self.a["model"], "approval_sha256": APP_SHA,
                                                          "loaded_modules": modules})
        (self.raw / "provenance.json.actual").replace(self.raw / "provenance.json")
        (self.raw / "child.stdout.log").write_bytes(b"")
        (self.raw / "child.stderr.log").write_bytes(b"")

    def make_environment(self):
        pre = {"pmode": "Performance", "boot_filetime": 100, "uptime_ms": 200,
               "ram": 24 * GIB, "commit": 16 * GIB, "commit_limit": 128 * GIB,
               "dedicated": 0, "shared": 0, "budget_slack": 6 * GIB, "conflicts": [],
               "cursors": {"system": 1, "application": 1}}
        post = pre | {"uptime_ms": 6000, "residual": [], "ram_recovery_bytes": 0, "post_span_ms": 5300}
        write_json(self.raw / "pre-audit.json", pre)
        write_json(self.raw / "post-audit.json", post)
        for channel in ("system", "application"):
            write_lines(self.raw / f"event-{channel}.jsonl",
                        [{"status": "ok", "start_cursor": 1, "end_cursor": 1, "count": 0}])
        return pre, post

    def model_ledger(self, last):
        def row(tick, kind, **fields):
            rows.append(dict(seq=len(rows)+1, ticks_ms=tick, kind=kind, **fields))

        rows = []
        origin = 5000
        row(origin, "supervisor", supervisor=self.own, first_lease_deadline_ms=origin + 350, prefix=PREFIX,
            scope="model", run_id=RUN, approval_sha256=APP_SHA)
        row(origin + 1, "config", sha256=sha(self.raw / "driver-config.json"))
        for n, t in enumerate(range(origin + 2, last, 50)):
            nonce = f"{n:032x}"
            row(t, "challenge", nonce=nonce, deadline_ms=t+350)
            row(t+1, "lease", deadline_ms=t+350)
            for name, values in (("ram", RAM), ("monitor", MONITOR), ("adlx", ADLX)):
                if n == 0 and name == "monitor":
                    continue
                row(t+2, "sample", source=name, capture_ms=t+2, values=values)
            if n == 0:
                row(origin + 7, "spawn", child=self.child, wall_deadline_ms=origin + 900007,
                    ready_deadline_ms=origin + 307)
                row(origin + 30, "sample", source="monitor", capture_ms=origin + 30, values=MONITOR)
                row(origin + 40, "ready", child=self.child)
                row(origin + 41, "heartbeat")
                row(origin + 41, "start")
            elif t+3 < last:
                row(t+3, "heartbeat")
        row(max(last, rows[-1]["ticks_ms"]), "exit", child=self.child, code=0, from_phase="running")
        return rows

    def monitor_csv(self, ledger):
        marks = []
        started = next(item["ticks_ms"] for item in ledger if item["kind"] == "spawn")
        ended = ledger[-1]["ticks_ms"]
        epoch = datetime(1601, 1, 1, tzinfo=timezone.utc)
        creation = epoch + timedelta(microseconds=self.child[1] // 10)
        creation_iso = creation.isoformat(timespec="microseconds").replace("+00:00", "0Z")
        for name, (filename, columns) in SOURCES.items():
            source = [item["capture_ms"] for item in ledger
                      if item["kind"] == "sample" and item["source"] == name]
            if name != "monitor":
                source = list(range(started - 3100, source[0], 100)) + source + list(range(ended, ended + 5150, 100))
            extra = {"ram": ("Phase", "NativeStatus", "ProcessStatus", "TargetPID", "TargetStartUtc", "WorkingSetBytes",
                             "PrivateBytes", "VirtualBytes"),
                     "monitor": ("TargetPID", "TargetProcessStart", "GpuProcessCountersAvailable", "PerfMonPidGpuStatus"),
                     "adlx": ("adlx_result",)}[name]
            with (self.raw / filename).open("wb") as data:
                data.write((",".join(columns + extra) + "\n").encode())
                for index, t in enumerate(source, 1):
                    if name == "ram":
                        phase = "Pre" if t < started else "Post" if t >= ended else "Running"
                        values = [RAM["available"], RAM["commit"], RAM["limit"], 0, phase,
                                  "Complete", "Complete" if phase == "Running" else "NotApplicable", 999, creation_iso, 1, 1, 1]
                    elif name == "monitor":
                        values = [0] * len(columns) + [999, creation_iso, "True", "Complete"]
                    else:
                        values = [t, 0, 300, 40, 10, 0, 0]
                    line = (",".join(map(str, values)) + "\n").encode()
                    data.write(line)
                    marks.append({"source": name, "index": index, "capture_ms": t,
                                  "row_sha256": hashlib.sha256(line).hexdigest()})
            if name == "ram":
                (self.raw / "ram-monitor.json").write_text(json.dumps(
                    {"RunId": RUN, "TargetId": 999, "TargetStartUtc": creation_iso, "StopReason": "PostWindowComplete",
                     "Error": None, "AttachError": None, "NativeFailures": 0, "ProcessFailures": 0,
                     "TotalSamples": len(source)}), encoding="utf-8")
        write_lines(self.raw / "monitor-evidence.jsonl",
                    [mark | {"seq": i} for i, mark in enumerate(marks, 1)])

    def replay(self, mutate=None):
        write_lines(self.raw / "driver.jsonl", self.rows)
        ledger = self.model_ledger(self.rows[-2]["ticks_ms"]+40)
        write_lines(self.raw / "supervisor.jsonl", ledger)
        self.monitor_csv(ledger)
        if mutate:
            mutate()
        return audit_model(self.raw, self.a, APP_SHA, raw_manifest(self.raw, MODEL_RAW), B1_DIR,
                           self.base / "b1-placement.json")

    def make_b1_command(self):
        return prepare_b1(self.a, APP_SHA, sha(self.raw / "driver-config.json"), self.own,
                          24 * GIB, 10 * GIB, "C:/diagnostic/evox2-model-load-diag.exe",
                          f"C:/logs/{RUN}/driver.jsonl", f"C:/logs/{RUN}/driver-config.json",
                          "C:/diagnostic/fast-reference.json")

    def test_b1_argv_and_config_contract(self):
        command = self.make_b1_command()
        self.assertEqual(command["config"], self.fixture.LIMITS)
        executable, model, output, config, ref, mode, prefix = command["argv"]
        self.assertTrue(executable.endswith("evox2-model-load-diag.exe"))
        self.assertEqual(model, "C:\\models\\FAST.gguf")
        self.assertTrue(output.endswith(RUN + "\\driver.jsonl"))
        self.assertTrue(config.endswith(RUN + "\\driver-config.json"))
        self.assertTrue(ref.endswith("fast-reference.json"))
        self.assertEqual((mode, prefix), ("none", PREFIX))

    def test_b1_command_rejects_full_charge(self):
        self.a["limits"]["gpu_physical_bound_bytes"] = FULL
        self.a["bound_evidence"]["gpu_physical_bound_bytes"] = None
        with self.assertRaisesRegex(ValueError, "capacity HOLD"):
            self.make_b1_command()

    def test_b1_placement_pass_b2_wall_fail(self):
        self.rows[-1]["ticks_ms"] = self.rows[0]["ticks_ms"] + 1_124_580
        self.rows[-1]["utc_filetime_100ns"] = self.rows[0]["utc_filetime_100ns"] + 1_124_580 * 10_000
        report = self.replay()
        self.assertEqual(report["placement"], "PLACEMENT_PASS", report)
        self.assertEqual(report["driver_elapsed_ms"], 1_124_580)
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["reason"], "driver monotonic wall timeout")

    def test_external_wall_is_independent(self):
        evidence = dict(start_ms=30, actual_exit=0, stop=None, terminate=None, faults=[], exit_ms=900008,
                        wall_deadline_ms=900007, elapsed_ms=900001)
        with self.assertRaisesRegex(ValueError, "supervisor wall timeout"):
            audit_success(evidence, self.rows, self.fixture.LIMITS)

    def test_gpu_os_event(self):
        pre, post = self.snapshots
        post["cursors"]["system"] = 2
        (self.raw / "post-audit.json").write_text(json.dumps(post))
        write_lines(self.raw / "event-system.jsonl", [{"status": "ok", "start_cursor": 1, "end_cursor": 2, "count": 1},
                                                      {"record_id": 2, "classification": "nonmajor", "level": 2,
                                                       "provider": "Microsoft-Windows-WHEA-Logger", "event_id": 18}])
        with self.assertRaisesRegex(ValueError, "major GPU/OS"):
            audit_environment(self.raw, self.a)

    def test_resource_recovery_rejected(self):
        _, post = self.snapshots
        post["ram"] = 17 * GIB
        (self.raw / "post-audit.json").write_text(json.dumps(post))
        with self.assertRaisesRegex(ValueError, "resource recovery"):
            audit_environment(self.raw, self.a)

    def test_unsubstantiated_bound(self):
        self.a["bound_evidence"]["pinned_nonlocal_bound_bytes"] = None
        with self.assertRaisesRegex(ValueError, "unsubstantiated"):
            validate_approval(self.a, "model", RUN)

    def test_even_full_synthetic_evidence_stays_hold(self):
        report = self.replay()
        self.assertEqual(report["placement"], "PLACEMENT_PASS", report)
        self.assertEqual(report["status"], "HOLD", report)

    def test_model_replay_rejects_monitor_row_disagreement(self):
        def mutate():
            csv_path = self.raw / "resources.csv"
            csv_path.write_bytes(csv_path.read_bytes().replace(b"999,", b"777,", 1))
        report = self.replay(mutate)
        self.assertEqual(report["placement"], "PLACEMENT_PASS", report)
        self.assertEqual(report["status"], "FAIL")
        self.assertIn("monitor raw-row hash", report["reason"])

    def test_independent_replay_rejects_invalid_adlx(self):
        for values in ({"temperature": -999, "utilization": 999}, ADLX | {"utilization": 101},
                       ADLX | {"temperature": -999}, ADLX | {"power": float("nan")},
                       ADLX | {"clock_mhz": float("inf")}, ADLX | {"vram": True}, ADLX | {"extra": 0}):
            with self.subTest(values=values):
                ledger = self.model_ledger(5300)
                target = next(row for row in ledger if row.get("source") == "adlx")
                target["values"] = values
                with self.assertRaises(ValueError):
                    audit_ledger(ledger, self.a, APP_SHA)

    def test_independent_replay_rejects_missing_monitor_values(self):
        for source, key in (("monitor", "disk_read"), ("ram", "limit")):
            with self.subTest(source=source):
                ledger = self.model_ledger(5300)
                target = next(row for row in ledger if row.get("source") == source)
                target["values"] = {key2: val for key2, val in target["values"].items() if key2 != key}
                with self.assertRaisesRegex(ValueError, f"invalid {source} monitor keys"):
                    audit_ledger(ledger, self.a, APP_SHA)

    def test_independent_replay_rejects_future_capture_tick(self):
        ledger = self.model_ledger(5300)
        target = next(row for row in ledger if row.get("source") == "adlx")
        target["capture_ms"] += 1
        with self.assertRaisesRegex(ValueError, "monitor capture tick"):
            audit_ledger(ledger, self.a, APP_SHA)

    def test_independent_replay_rejects_monitor_revival(self):
        self.a["deadlines"]["ram_gap_ms"] = 150
        ledger = self.model_ledger(5300)
        ledger = [row for row in ledger if not
                  (row.get("source") == "ram" and row["ticks_ms"] in (5104, 5154))]
        for seq, row in enumerate(ledger, 1):
            row["seq"] = seq
        # The replacement is fresh at receipt, but the previous sample is exactly 150 ms old.
        with self.assertRaisesRegex(ValueError, "after an existing deadline expired"):
            audit_ledger(ledger, self.a, APP_SHA)

    def test_independent_replay_rejects_late_lease(self):
        ledger = self.model_ledger(5300)
        ledger[3]["ticks_ms"] = 5352
        with self.assertRaisesRegex(ValueError, "late or unissued"):
            audit_ledger(ledger, self.a, APP_SHA)


@unittest.skipUnless(os.name == "nt" and os.getenv("HIP_I3_WINDOWS_EVENT_TEST") == "1",
                     "requires separately approved Windows native non-model test")
class WindowsNative(unittest.TestCase):
    def test_native_manual_auto_and_collision(self):
        sid = os.environ["HIP_I3_WINDOWS_TEST_SID"]
        prefix = "Local\\Evox2I3Load-" + secrets.token_hex(16)
        with tempfile.TemporaryDirectory() as t:
            owner = NamedEvents(prefix, Path(t), create=True, sid=sid)
            self.addCleanup(owner.close)
            consumer = NamedEvents(prefix, Path(t))
            self.addCleanup(consumer.close)
            for name in ("start", "stop", "heartbeat"):
                self.assertFalse(consumer.signaled(name))
                owner.signal(name)
                self.assertTrue(consumer.signaled(name))
                self.assertEqual(consumer.signaled(name), name != "heartbeat")
            with self.assertRaisesRegex(ValueError, "collision"):
                NamedEvents(prefix, Path(t), create=True, sid=sid)


if __name__ == "__main__":
    unittest.main()
