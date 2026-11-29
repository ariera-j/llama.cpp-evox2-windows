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
from unittest.mock import patch

from hip_i3_contract import (BASE, B1, BASE_RAW, FULL, GIB, MAIN, MODEL_RAW, PRODUCT, MODULES,
                            capacity, parse, pinned, raw_manifest, sha, validate_approval, verify_raw, write_json)
from hip_i3_events import NamedEvents
from hip_i3_b1_interface import prepare_b1
from hip_i3_state import Watch
from hip_i3_monitor import SOURCES
from hip_i3_supervisor import HERE
from audit_hip_i3_load import audit_dummy, audit_environment, audit_ledger, audit_model, audit_success
from run_hip_i3_load import conduct, main, remote_command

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
        self.a = approval()
        self.approval_path = self.base / "fixture-approval.json"
        write_json(self.approval_path, self.a)
        self.digest = sha(self.approval_path)
        self.raw = self.base / RUN

    def command(self, behavior):
        return [sys.executable, "-I", "-B", str(HERE / "hip_i3_supervisor.py"), "--mode", "offline-mock",
                "--run-id", RUN, "--out-root", str(self.base), "--approval", str(self.approval_path),
                "--approval-sha", self.digest, "--behavior", behavior]

    def run_fixture(self, behavior="normal", answer=lambda _: True):
        return conduct(self.command(behavior), RUN, 7, self.base / "supervisor.stderr", True, answer)

    def test_real_dummy_and_raw(self):
        code, manifest = self.run_fixture()
        self.assertEqual(code, 0)
        result = audit_dummy(self.raw, self.a, self.digest, manifest)
        self.assertEqual(result["status"], "MOCK_PASS", result)
        (self.raw / "child.stdout.log").write_bytes(b"changed")
        self.assertIn("SHA-256", audit_dummy(self.raw, self.a, self.digest, manifest)["reason"])

    def test_raw_missing_and_corrupt(self):
        _, manifest = self.run_fixture()
        path = self.raw / "driver.jsonl"
        path.write_bytes(path.read_bytes() + b'{"incomplete":')
        corrupt = raw_manifest(self.raw, set(manifest))
        self.assertIn("incomplete", audit_dummy(self.raw, self.a, self.digest, corrupt)["reason"])
        path.unlink()
        self.assertIn("missing raw artifact", audit_dummy(self.raw, self.a, self.digest, manifest)["reason"])

    def test_exit_code_disagreement(self):
        _, manifest = self.run_fixture()
        path = self.raw / "driver.jsonl"
        path.write_bytes(path.read_bytes().replace(b'"exit_code": 0', b'"exit_code": 5'))
        self.assertIn("driver_end differs", audit_dummy(self.raw, self.a, self.digest,
                                                        raw_manifest(self.raw, set(manifest)))["reason"])

    def test_event_collision(self):
        first = NamedEvents(PREFIX, self.base, create=True)
        self.addCleanup(first.close)
        with self.assertRaises(FileExistsError):
            NamedEvents(PREFIX, self.base, create=True)
        self.assertFalse(first.signaled("start"))

    def test_no_first_lease(self):
        code, manifest = self.run_fixture(answer=lambda _: False)
        self.assertEqual(code, 1)
        self.assertNotIn("driver.jsonl", manifest)
        self.assertIn("upstream lease expired", (self.raw / "supervisor.jsonl").read_text())

    def test_cooperative_on_lease_expiration(self):
        answers = iter((True, False))
        code, manifest = self.run_fixture("cooperative", lambda _: next(answers, False))
        self.assertEqual(code, 1)
        self.assertEqual(audit_dummy(self.raw, self.a, self.digest, manifest)["status"], "FAIL")
        ledger = (self.raw / "supervisor.jsonl").read_text()
        self.assertIn("upstream lease expired", ledger)
        self.assertNotIn('"kind": "terminate"', ledger)
        self.assertIn('"from_phase": "stopping"', ledger)

    def test_hung_child_grace_escalation(self):
        answers = iter((True, False))
        code, _ = self.run_fixture("hang", lambda _: next(answers, False))
        self.assertEqual(code, 1)
        ledger = (self.raw / "supervisor.jsonl").read_text()
        self.assertLess(ledger.index('"kind": "stop"'), ledger.index('"kind": "terminate"'))
        self.assertIn('"from_phase": "confirming"', ledger)

    def test_controller_pipe_disconnect(self):
        from hip_i3_supervisor import send
        with subprocess.Popen(self.command("cooperative"), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as process:
            for raw in process.stdout:
                frame = parse(raw)
                if frame["kind"] == "challenge":
                    send(process.stdin, {"kind": "renew", "nonce": frame["nonce"]})
                if frame.get("state") == "running":
                    break
            process.stdin.close()
            process.stdout.read()
            self.assertEqual(process.wait(timeout=5), 1)
        ledger = (self.raw / "supervisor.jsonl").read_text()
        self.assertIn("upstream disconnected", ledger)
        self.assertIn('"from_phase": "stopping"', ledger)

    def test_controller_process_death(self):
        helper = """
import json, subprocess, sys, time
with open(sys.argv[1], "wb") as output:
    p = subprocess.Popen(sys.argv[2:], stdin=subprocess.PIPE, stdout=output, stderr=output)
    while True:
        with open(sys.argv[1], "rb") as source:
            for row in source:
                frame = json.loads(row)
                if frame.get("kind") == "challenge":
                    p.stdin.write((json.dumps({"kind": "renew", "nonce": frame["nonce"]}) + "\\n").encode())
                    p.stdin.flush()
                    print("renewed", flush=True)
                    time.sleep(60)
        time.sleep(0.01)
"""
        # Kill the controller only, leaving the child-side supervisor alive with a closed stdin.
        path = self.base / "transport.log"
        parent = subprocess.Popen([sys.executable, "-c", helper, str(path), *self.command("cooperative")],
                                  stdout=subprocess.PIPE)
        try:
            import select
            self.assertTrue(select.select([parent.stdout], [], [], 4)[0])
            self.assertEqual(parent.stdout.readline(), b"renewed\n")
            parent.kill()
            parent.wait(timeout=2)
        finally:
            if parent.poll() is None:
                parent.kill()
                parent.wait(timeout=2)
            parent.stdout.close()
        ledger = self.raw / "supervisor.jsonl"
        until = time.monotonic() + 5
        while not ledger.exists() and time.monotonic() < until:
            time.sleep(0.02)
        self.assertIn("upstream disconnected", ledger.read_text())

    def test_no_second_run_same_id(self):
        self.run_fixture()
        from run_hip_i3_load import conduct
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
