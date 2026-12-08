"""Offline unit, integration, and fault-injection tests for HIP-5B-3B-R10B-R3A (Option A).

Note: All tests in this module are Linux offline tests (Python runtime tests, mock process
tests, static PowerShell checks, and an offline decision-model mirror of the PowerShell
P-MODE/host state machine). They do NOT replace Windows PowerShell 5.1 syntax parsing,
Task Scheduler COM, ACPI-WMI, PDH, or Win32 handle verification on EVO-X2 (R3B).
"""
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

WORK = Path(__file__).resolve().parents[1]
REPO = WORK.parents[1] / "rules-main"
CANDIDATE = WORK / "candidate-source"
BASELINE = REPO / "tools/evox2/experiments/hip-5/r10-qualification/candidate-source"
SUP_R1 = REPO / "tools/evox2/experiments/hip-5/supervisor-r1"

sys.path[:0] = [str(CANDIDATE / "live"), str(CANDIDATE / "r1"), str(SUP_R1)]

import adapters
import connect
import run_limits
import run_pp
import supervisor
import transport
from qualify_driver import BINDING, CURSORS, synthetic


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestSafetyInvariantsAndUnchangedContracts(unittest.TestCase):
    def test_supervisor_and_adapters_unchanged_from_r10b_r2(self):
        for rel in (
            "r1/supervisor.py",
            "r1/run_pp.py",
            "r1/events.py",
            "r1/run_limits.py",
            "live/adapters.py",
            "live/PpGpuPdh.cs",
            "live/Observe-PpPresence.ps1",
            "live/Invoke-PpConnection.ps1",
        ):
            with self.subTest(rel=rel):
                self.assertEqual(sha256_file(CANDIDATE / rel), sha256_file(BASELINE / rel))

    def test_safety_thresholds_preserved(self):
        self.assertEqual(adapters.GPU_SPAN, 1000)
        self.assertEqual(supervisor.GAPS["gpu"], 4500)
        self.assertEqual(supervisor.GAPS["ram"], 1000)
        self.assertEqual(supervisor.GAPS["events"], 4500)
        self.assertEqual(supervisor.RAM_FLOOR, 4 * supervisor.GIB)
        self.assertEqual(supervisor.START_FLOOR, 16 * supervisor.GIB)
        self.assertEqual(supervisor.RECOVERY, 30000)
        self.assertEqual(supervisor.RECOVERY_SPACING, 2500)
        self.assertEqual(transport.WRITE_AGE, 250)
        self.assertEqual(transport.MAX_REQUEST, 4096)
        self.assertEqual(run_limits.STREAM_LIMIT, 1024 * 1024)
        self.assertEqual(run_limits.GROWTH_LIMIT, 64 * 1024 * 1024)

    def test_cpu_gpu_memory_limit_cold_start_separation(self):
        # Cold PowerShell startup allows up to 128 MiB for 750 ms, then enforces 64 MiB growth
        now = [0]
        samples = iter([(10 * 1024**2, 10 * 1024**2, 100), (120 * 1024**2, 120 * 1024**2, 100),
                        (128 * 1024**2, 120 * 1024**2, 100)])
        guard = run_limits.MemoryLimit(lambda: next(samples), "gpu-host", startup_ms=750)
        guard.sample(lambda: now[0])
        now[0] = 300
        guard.sample(lambda: now[0])  # 120 MiB < 128 MiB cold limit -> OK
        now[0] = 600
        with self.assertRaisesRegex(ValueError, "cold-start memory limit"):
            guard.sample(lambda: now[0])  # 128 MiB >= 128 MiB cold limit -> FAIL


class TestTransportQpcDiagnostics(unittest.TestCase):
    def make_echo_child(self, logdir: Path, script: str, name="obs"):
        return transport.Child([sys.executable, "-B", "-c", script], logdir, name)

    def test_normal_response_records_qpc_diagnostics_and_jsonl(self):
        with tempfile.TemporaryDirectory() as d:
            logdir = Path(d)
            child = self.make_echo_child(
                logdir,
                'import sys,json; [print(json.dumps({"id": json.loads(l)["id"], "kind": "ok"}), flush=True) for l in sys.stdin]',
                name="gpu-host",
            )
            try:
                child.request("sample")
                deadline = run_pp.tick() + 1000
                res = None
                while res is None and run_pp.tick() < deadline:
                    res = child.response(run_pp.tick(), 1000)
                    time.sleep(0.005)
                self.assertIsNotNone(res)
                self.assertEqual(len(child.diagnostics), 1)
                entry = child.diagnostics[-1]
                self.assertEqual(entry["observer"], "gpu-host")
                self.assertEqual(entry["request_id"], 1)
                self.assertEqual(entry["op"], "sample")
                self.assertTrue(entry["ok"])
                self.assertEqual(entry["violations"], [])
                self.assertEqual(entry["timeout"], 1000)
                self.assertEqual(entry["write_age"], transport.WRITE_AGE)
                self.assertEqual(entry["received_minus_issued"], entry["received"] - entry["issued"])
                self.assertEqual(entry["now_minus_received"], entry["now"] - entry["received"])
                lines = (logdir / "gpu-host.qpc.jsonl").read_text(encoding="utf-8").splitlines()
                self.assertEqual(len(lines), 1)
                self.assertEqual(json.loads(lines[0]), entry)
            finally:
                self.assertTrue(transport.close_owned(child, 1)["released"])

    def test_unsolicited_response_records_issued_missing(self):
        with tempfile.TemporaryDirectory() as d:
            child = self.make_echo_child(Path(d), "import sys; sys.stdin.read()", name="gpu-host")
            try:
                now = run_pp.tick()
                child.received.put_nowait((now, b'{"id": 1}\n'))
                with patch.object(transport, "tick", return_value=now + 10):
                    with self.assertRaisesRegex(ValueError, "issued_missing"):
                        child.response(now + 10, 1000)
                entry = child.diagnostics[-1]
                self.assertFalse(entry["ok"])
                self.assertEqual(entry["violations"], ["issued_missing"])
                self.assertIsNone(entry["issued"])
                self.assertIsNone(entry["received_minus_issued"])
            finally:
                transport.close_owned(child, 1)

    def test_clock_regression_records_clock_regression(self):
        with tempfile.TemporaryDirectory() as d:
            child = self.make_echo_child(Path(d), "import sys; sys.stdin.read()", name="gpu-host")
            try:
                child.serial = 1
                child.pending = 5000
                child.pending_op = "sample"
                child.received.put_nowait((4999, b'{"id": 1}\n'))
                with patch.object(transport, "tick", return_value=5010):
                    with self.assertRaisesRegex(ValueError, "clock_regression"):
                        child.response(5010, 1000)
                entry = child.diagnostics[-1]
                self.assertFalse(entry["ok"])
                self.assertEqual(entry["violations"], ["clock_regression"])
                self.assertEqual(entry["received_minus_issued"], -1)
            finally:
                transport.close_owned(child, 1)

    def test_response_timeout_boundary_exact(self):
        with tempfile.TemporaryDirectory() as d:
            child = self.make_echo_child(Path(d), "import sys; sys.stdin.read()", name="gpu-host")
            try:
                # Boundary: received - issued == timeout - 1 (999 < 1000) -> PASS
                child.serial = 1
                child.pending = 1000
                child.pending_op = "sample"
                child.received.put_nowait((1999, b'{"id": 1}\n'))
                with patch.object(transport, "tick", return_value=2000):
                    frame, recv = child.response(2000, 1000)
                self.assertEqual((frame["id"], recv), (1, 1999))
                self.assertTrue(child.diagnostics[-1]["ok"])
                self.assertEqual(child.diagnostics[-1]["received_minus_issued"], 999)

                # Boundary: received - issued == timeout (1000 >= 1000) -> REJECT
                child.serial = 2
                child.pending = 3000
                child.pending_op = "sample"
                child.received.put_nowait((4000, b'{"id": 2}\n'))
                with patch.object(transport, "tick", return_value=4005):
                    with self.assertRaisesRegex(ValueError, "response_timeout"):
                        child.response(4005, 1000)
                entry = child.diagnostics[-1]
                self.assertFalse(entry["ok"])
                self.assertEqual(entry["violations"], ["response_timeout"])
                self.assertEqual(entry["received_minus_issued"], 1000)
                self.assertEqual(entry["now_minus_received"], 5)
            finally:
                transport.close_owned(child, 1)

    def test_write_age_boundary_exact(self):
        with tempfile.TemporaryDirectory() as d:
            child = self.make_echo_child(Path(d), "import sys; sys.stdin.read()", name="gpu-host")
            try:
                # Boundary: now - received == 249 < 250 -> PASS
                child.serial = 1
                child.pending = 1000
                child.pending_op = "sample"
                child.received.put_nowait((1500, b'{"id": 1}\n'))
                with patch.object(transport, "tick", return_value=1749):
                    frame, _ = child.response(1749, 1000)
                self.assertEqual(frame["id"], 1)
                self.assertTrue(child.diagnostics[-1]["ok"])
                self.assertEqual(child.diagnostics[-1]["now_minus_received"], 249)

                # Boundary: now - received == 250 >= 250 -> REJECT
                child.serial = 2
                child.pending = 2000
                child.pending_op = "sample"
                child.received.put_nowait((2500, b'{"id": 2}\n'))
                with patch.object(transport, "tick", return_value=2750):
                    with self.assertRaisesRegex(ValueError, "queue_delay"):
                        child.response(2750, 1000)
                entry = child.diagnostics[-1]
                self.assertFalse(entry["ok"])
                self.assertEqual(entry["violations"], ["queue_delay"])
                self.assertEqual(entry["now_minus_received"], 250)
            finally:
                transport.close_owned(child, 1)

    def test_simultaneous_timeout_and_queue_delay_both_recorded(self):
        with tempfile.TemporaryDirectory() as d:
            child = self.make_echo_child(Path(d), "import sys; sys.stdin.read()", name="gpu-host")
            try:
                child.serial = 1
                child.pending = 1000
                child.pending_op = "sample"
                child.received.put_nowait((2005, b'{"id": 1}\n'))
                with patch.object(transport, "tick", return_value=2300):
                    with self.assertRaisesRegex(ValueError, "response_timeout,queue_delay"):
                        child.response(2300, 1000)
                entry = child.diagnostics[-1]
                self.assertEqual(entry["violations"], ["response_timeout", "queue_delay"])
            finally:
                transport.close_owned(child, 1)

    def test_diagnostic_ring_buffer_and_disk_output_are_bounded(self):
        with tempfile.TemporaryDirectory() as d:
            logdir = Path(d)
            child = self.make_echo_child(logdir, "import sys; sys.stdin.read()", name="bounded")
            try:
                with patch.object(transport, "MAX_DIAGNOSTIC_BYTES", 1024):
                    for idx in range(transport.MAX_DIAGNOSTICS + 20):
                        child._record_diagnostic(
                            issued=idx, received=idx + 1, now=idx + 2, caller_now=idx + 2,
                            timeout=1000, violations=[], request_id=idx, op="sample",
                        )
                self.assertEqual(len(child.diagnostics), transport.MAX_DIAGNOSTICS)
                self.assertEqual(child.diagnostics_recorded, transport.MAX_DIAGNOSTICS + 20)
                self.assertEqual(child.diagnostics_dropped, 20)
                self.assertTrue(child.diagnostic_truncated)
                self.assertLessEqual((logdir / "bounded.qpc.jsonl").stat().st_size, 1024)
            finally:
                transport.close_owned(child, 1)


class TestConnectorWiringAndShutdownAudit(unittest.TestCase):
    def build_valid_windows_sources_env(self, root: Path, *, wall_ms=15000, task_limit=None):
        stage = root / "stage"
        live = stage / "live"
        std = stage / "standard"
        r1_dir = stage / "r1"
        probe_dir = root / "probe"
        runtime_dir = root / "runtime"
        for d in (live, std, r1_dir, probe_dir, runtime_dir):
            d.mkdir(parents=True)

        # Create dummy pinned files
        power = root / "powershell.exe"
        power.write_bytes(b"mock-ps")
        probe_exe = probe_dir / "probe.exe"
        probe_exe.write_bytes(b"mock-probe")

        # Load expected runtime DLLs from h3n-expected-runtime.tsv
        tsv = CANDIDATE / "r1/pp-a0/h3n-expected-runtime.tsv"
        dll_hashes = {}
        import csv
        with tsv.open(newline="", encoding="ascii") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                if row["category"] == "dll":
                    dll_hashes[row["relative_path"]] = row["sha256"]

        # Create dummy files for standard modules and live scripts
        source_pins = []
        for name in ("Evox2.Common.psm1", "Evox2.OsStartup.psm1", "Evox2.RuntimeDependencies.psm1"):
            p = std / name
            p.write_bytes(f"std-{name}".encode())
            source_pins.append({"path": str(p), "bytes": p.stat().st_size, "sha256": sha256_file(p)})
        for name in ("PpGpuPdh.cs", "PModeTaskObservation.ps1", "Read-PpGpuHost.ps1", "Observe-PpPresence.ps1"):
            p = live / name
            p.write_bytes(f"live-{name}".encode())
            source_pins.append({"path": str(p), "bytes": p.stat().st_size, "sha256": sha256_file(p)})
        for name in ("amdhip64_7.dll", "amd_comgr.dll", "rocm_kpack.dll"):
            p = probe_dir / name
            p.write_bytes(f"dll-{name}".encode())
            source_pins.append({"path": str(p), "bytes": p.stat().st_size, "sha256": sha256_file(p)})

        binding = dict(boot="134411167505000000", adapter="luid_0x00000000_0x0000d853",
                       segment="local", pmode="Performance")
        hardware = dict(luid=[0, 0xD853], bdf="0000:c5:00.0", probe_hip_path=str(probe_dir / "amdhip64_7.dll"))
        proof_path = root / "boot-qual.json"
        proof = dict(
            binding=binding, hardware=hardware,
            probe_sha256="e7fe46edec68437704e3ef1bc58ed8dec17d88bb1e243045130703420574ca49",
            wddm_physical_adapters=1, wddm_bdf="0000:c5:00.0", setupapi_bdf="0000:c5:00.0",
            hip_bdf="0000:c5:00.0", read_only_repeated_probe_approved=True,
        )
        proof_path.write_text(json.dumps(proof), encoding="utf-8")

        capsule = dict(
            run_id="r3a-test", wall_ms=wall_ms, binding=binding,
            executable=str(runtime_dir / "evox2-pp-a0.exe"),
            event_cursors=CURSORS,
        )
        if task_limit is None:
            task_limit = connect.required_pmode_task_limit(wall_ms)
        cfg = dict(
            powershell={"path": str(power), "bytes": power.stat().st_size, "sha256": sha256_file(power)},
            probe={"path": str(probe_exe), "bytes": probe_exe.stat().st_size,
                   "sha256": "e7fe46edec68437704e3ef1bc58ed8dec17d88bb1e243045130703420574ca49"},
            source_pins=source_pins,
            standard=str(std),
            hardware=hardware,
            required_modules=sorted(adapters.CORE),
            pmode_task_option_a_approved=True,
            pmode_task_limit=task_limit,
            event_names=[],
            boot_qualification={"path": str(proof_path), "bytes": proof_path.stat().st_size,
                                "sha256": sha256_file(proof_path)},
        )
        return stage, cfg, capsule, probe_dir

    def test_pmode_task_limit_bounds(self):
        self.assertEqual(connect.required_pmode_task_limit(15000), 42)
        self.assertEqual(connect.required_pmode_task_limit(30000), 53)
        self.assertEqual(connect.required_pmode_task_limit(60000), 74)
        self.assertLessEqual(connect.required_pmode_task_limit(60000), connect.MAX_PMODE_TASK_LIMIT)

    def test_windows_sources_wiring_and_pin_enforcement(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            stage, cfg, capsule, probe_dir = self.build_valid_windows_sources_env(root)
            log = root / "log"
            log.mkdir()

            # Patch pin_check for probe.exe / probe dlls whose real SHA-256 is on Windows
            orig_pin = run_pp.pin_check
            def fake_pin(path, size, digest):
                if path.parent == probe_dir:
                    return
                orig_pin(path, size, digest)

            with patch.object(connect, "STAGE", stage), \
                 patch.object(run_pp, "pin_check", side_effect=fake_pin), \
                 patch.object(connect, "csv") as mock_csv:
                # Make published DLL dict match our mock probe DLL hashes
                published_rows = [
                    {"category": "dll", "relative_path": p.name, "sha256": sha256_file(p)}
                    for p in probe_dir.glob("*.dll")
                ]
                mock_csv.DictReader.return_value = published_rows

                # 1. Valid wiring succeeds
                ws = connect.WindowsSources(cfg, capsule, log)
                self.assertEqual(ws.pmode_task_limit, 42)

                # 2. Missing Option A approval rejected (even if old direct_only flag is True)
                bad_cfg = {**cfg, "pmode_task_option_a_approved": False, "pmode_direct_only_approved": True}
                with self.assertRaisesRegex(ValueError, "Option A approval"):
                    connect.WindowsSources(bad_cfg, capsule, log)

                # 3. Insufficient PModeTaskLimit rejected
                low_cfg = {**cfg, "pmode_task_limit": 41}
                with self.assertRaisesRegex(ValueError, "PModeTaskLimit"):
                    connect.WindowsSources(low_cfg, capsule, log)

                # 4. Excess PModeTaskLimit (> 96) rejected
                high_cfg = {**cfg, "pmode_task_limit": 97}
                with self.assertRaisesRegex(ValueError, "PModeTaskLimit"):
                    connect.WindowsSources(high_cfg, capsule, log)

                # 5. Missing PModeTaskObservation.ps1 pin rejected
                no_helper = {**cfg, "source_pins": [r for r in cfg["source_pins"]
                                                    if not r["path"].endswith("PModeTaskObservation.ps1")]}
                with self.assertRaisesRegex(ValueError, "dependency pins incomplete"):
                    connect.WindowsSources(no_helper, capsule, log)

    def test_shutdown_audit_pass_fail_and_forced_stop_in_run_connection(self):
        mock_host_script = (
            "import json, sys\n"
            "mode = sys.argv[1]\n"
            "for line in sys.stdin:\n"
            "    req = json.loads(line)\n"
            "    if req['op'] == 'shutdown':\n"
            "        if mode == 'ok':\n"
            "            print(json.dumps({'id': req['id'], 'kind': 'closed', 'shutdown_audit': "
            "{'ok': True, 'matched_startup': True, 'boot': {'record': 72183, 'filetime': '134411167505000000'}}}), flush=True)\n"
            "            sys.exit(0)\n"
            "        elif mode == 'audit-fail':\n"
            "            print('shutdown audit mismatch', file=sys.stderr, flush=True)\n"
            "            sys.exit(1)\n"
            "        elif mode == 'boot-mismatch':\n"
            "            print(json.dumps({'id': req['id'], 'kind': 'closed', 'shutdown_audit': "
            "{'ok': True, 'matched_startup': True, 'boot': {'record': 72184, 'filetime': '999999999999999999'}}}), flush=True)\n"
            "            sys.exit(0)\n"
            "sys.exit(1)\n"
        )

        class MockGpuHostSources:
            def __init__(self, log, mode):
                self.log = log
                self.mode = mode
                self.due = {}
                self.children = []
                self.active = {}
                self.capsule = {"binding": {"boot": "134411167505000000"}}
                self.shutdown_audit_ok = False
                self.shutdown_audit_error = None
                self.shutdown_audit = None

            def start(self):
                argv = [sys.executable, "-B", "-c", mock_host_script, self.mode]
                child = transport.Child(argv, self.log, "gpu-host")
                self.children.append(child)
                self.active["gpu-host"] = child
                if self.mode == "crash-before-shutdown":
                    child.process.terminate()
                    child.process.wait(timeout=2)

            def poll(self, link, now):
                for frame in synthetic(now)[1:]:
                    role = frame["kind"]
                    if role in ("gpu", "events") and link.tail_after is not None and link.captures.get(role, 0) > link.tail_after:
                        continue
                    if now >= self.due.get(role, 0):
                        self.due[role] = now + (100 if role in ("ram", "presence") else 300)
                        yield frame

            def verify_finish(self):
                pass

            def schedule_presence(self, now):
                pass

            def close(self):
                return connect.WindowsSources.close(self)

            shutdown_gpu_host = connect.WindowsSources.shutdown_gpu_host

        for mode, expected_state in (
            ("ok", "pass"),
            ("audit-fail", "hold"),
            ("boot-mismatch", "hold"),
            ("crash-before-shutdown", "hold"),
        ):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as d:
                root = Path(d).resolve()
                run_id = f"r3a-{mode}"
                capsule = dict(run_id=run_id, event_cursors=CURSORS, wall_ms=9000)
                plan = {"plan": {"memory": dict(
                    device_required=supervisor.GIB, host_required=supervisor.GIB, arena=supervisor.GIB // 2,
                    device_runtime_reserve=128, pool_reserve=64, blas_reserve=256,
                )}}
                r1_stage = root / "r1_stage"
                shutil.copytree(CANDIDATE / "r1", r1_stage)
                shutil.copy2(SUP_R1 / "qualification_worker.py", r1_stage / "qualification_worker.py")
                cap = root / f"{run_id}.json"
                run_pp.exclusive_json(cap, dict(
                    capsule, qualification="harmless-cpu-v1",
                    worker_sha256=run_pp.digest(r1_stage / "qualification_worker.py"),
                    process_index=1, delay_ms=100, plan=plan, binding=BINDING,
                ))

                def launch(log, token):
                    return transport.Child(
                        [sys.executable, "-B", str(r1_stage / "run_pp.py"), "qualify", str(root),
                         str(cap), "--approval-sha256", run_pp.digest(cap), "--connection-token", token],
                        log, "r1", control=True,
                    )

                res = connect.run_connection(root, capsule, lambda log: MockGpuHostSources(log, mode), launch,
                                             qualification=True)
                self.assertEqual(res["state"], expected_state, res)
                gpu_row = [r for r in res["producers"] if r["name"] == "gpu-host"][0]
                if mode == "ok":
                    self.assertTrue(gpu_row["shutdown_audit_ok"])
                    self.assertTrue((root / f"{run_id}.connection/gpu-host-shutdown-audit.json").is_file())
                else:
                    self.assertFalse(gpu_row["shutdown_audit_ok"])

    def test_diagnostic_and_connector_use_same_gpu_host_script(self):
        for rel in ("live/connect.py", "diagnostic/single-probe.py", "diagnostic/host-task.py", "diagnostic/host-ready.py"):
            text = (CANDIDATE / rel).read_text(encoding="utf-8")
            with self.subTest(rel=rel):
                self.assertIn("Read-PpGpuHost.ps1", text)
                self.assertIn("-PModeTaskLimit", text)
                self.assertIn("startup_audit", text)
                self.assertIn("shutdown_audit", text)


class TestPowerShellStaticAndOfflineModel(unittest.TestCase):
    """Static verification of PS1/PSM1 files + offline behavioral model of Option A."""

    def test_ps1_bom_no_dollar_input_and_ps51_syntax_guards(self):
        dollar_input = re.compile(r"\$input(?![A-Za-z0-9_])", re.I)
        for p in sorted(CANDIDATE.rglob("*.ps*")):
            if p.suffix.lower() not in (".ps1", ".psm1"):
                continue
            raw = p.read_bytes()
            with self.subTest(file=str(p.relative_to(CANDIDATE))):
                self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), "Missing UTF-8 BOM")
                text = raw.decode("utf-8-sig")
                self.assertIsNone(dollar_input.search(text), "Found standalone $input")
                # Ensure no PowerShell 7-only pipeline/null-coalescing operators in modified files
                if p.name in ("PModeTaskObservation.ps1", "Read-PpGpuHost.ps1"):
                    self.assertNotIn("??", text)
                    self.assertNotIn("&&", text)
                    self.assertNotIn("||", text)
                    self.assertEqual(text.count("{"), text.count("}"), "Unbalanced braces")
                    self.assertEqual(text.count("("), text.count(")"), "Unbalanced parens")

    def test_required_option_a_symbols_present_in_ps_sources(self):
        obs = (CANDIDATE / "live/PModeTaskObservation.ps1").read_text(encoding="utf-8-sig")
        host = (CANDIDATE / "live/Read-PpGpuHost.ps1").read_text(encoding="utf-8-sig")
        common = (CANDIDATE / "standard/Evox2.Common.psm1").read_text(encoding="utf-8-sig")

        for sym in ("Get-PModeFixedAudit", "Invoke-PModeDirectInitialCheck", "Initialize-PModeHostAudit",
                    "Assert-PModeShutdownAudit", "Get-PModeDynamicPreCheck", "Read-PModeTaskObservation",
                    "-ScheduledTaskOnly", "direct_skipped"):
            self.assertIn(sym, obs)
        for sym in ("Initialize-PModeHostAudit", "Assert-PModeShutdownAudit", "shutdownAudited",
                    "GPU host closed on EOF without completed shutdown audit", "ValidateRange(1,96)"):
            self.assertIn(sym, host)
        for sym in ("[switch]$ScheduledTaskOnly", "DirectOnly and ScheduledTaskOnly cannot both be specified",
                    "direct_skipped"):
            self.assertIn(sym, common)

    def test_offline_pmode_option_a_state_machine_fault_matrix(self):
        """Mirror PModeTaskObservation.ps1 + Read-PpGpuHost.ps1 Option A rules across all Section 9 faults."""
        READER_PIN = "b1084489b21c1925febd459e0dff2a2fee622182c7af699727f098d85db2d031"
        LIB_PIN = "7c960bebff3607b065c0ff08d4f0f0dbd801ac3b453089c76e7c619e257593b9"

        @dataclass
        class MockEnv:
            task_path: str = r"\Evox2\PModeProbe"
            enabled: bool = True
            state: int = 3
            instances: int = 0
            last_run: int = 1000
            last_result: int = 0
            multiple_instances: int = 2
            triggers: int = 0
            action_path: str = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
            action_args: str = (
                '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File '
                '"C:\\Program Files\\Evox2\\PModeProbe\\pmode\\Read-Evox2PMode.ps1" '
                '-OutputPath "C:\\ProgramData\\Evox2\\PMode\\state.json"'
            )
            user_id: str = "ai"
            logon_type: int = 3
            run_level: int = 1
            caller_elevated: bool = False
            runner_ace: int = 0x1200A9
            reader_sha: str = READER_PIN
            lib_sha: str = LIB_PIN
            reparse: bool = False
            boot_record: int = 72183
            boot_ft: str = "134411167505000000"
            state_mtime: int = 1000
            direct_calls: int = 0
            task_calls: int = 0
            direct_result: dict = field(default_factory=lambda: {
                "ProbeSucceeded": False, "Transport": "Direct", "MethodId": 2,
                "Elevated": False, "OpenResult": 5,
            })
            next_task_result: dict = field(default_factory=lambda: {
                "ProbeSucceeded": True, "Transport": "ScheduledTask", "MethodId": 2,
                "Elevated": True, "Mode": "Performance", "RawValue": 1,
                "OpenResult": 0, "ExecuteResult": 0, "CloseResult": 0,
                "advance_mtime": True, "fresh_captured_at": True, "advance_last_run": True,
                "post_state": 3, "post_instances": 0, "post_last_result": 0, "timed_out": False,
            })

        class OfflineHostModel:
            def __init__(self, env: MockEnv, limit: int = 5):
                self.env = env
                self.limit = limit
                self.startup_audit = None
                self.samples = 0
                self.shutdown_audited = False
                self.last_pmode = None

            def fixed_audit(self):
                e = self.env
                if (e.task_path != r"\Evox2\PModeProbe" or not e.enabled or e.state != 3 or e.instances != 0 or
                        e.multiple_instances != 2 or e.triggers != 0 or e.user_id != "ai" or
                        e.logon_type != 3 or e.run_level != 1 or e.reparse or
                        e.action_path != r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe" or
                        "Read-Evox2PMode.ps1" not in e.action_args):
                    raise ValueError("task configuration or idle state differs")
                if e.caller_elevated:
                    raise ValueError("caller unexpectedly elevated")
                if e.reader_sha != READER_PIN or e.lib_sha != LIB_PIN:
                    raise ValueError("protected pin differs")
                if e.runner_ace != 0x1200A9:
                    raise ValueError("runner ACE differs")
                return dict(task_path=e.task_path, runner_ace=e.runner_ace, reader_sha=e.reader_sha,
                            lib_sha=e.lib_sha, boot_record=e.boot_record, boot_ft=e.boot_ft)

            def ready(self):
                fixed = self.fixed_audit()
                self.env.direct_calls += 1
                d = self.env.direct_result
                if not (d["ProbeSucceeded"] is False and d["Transport"] == "Direct" and d["MethodId"] == 2 and
                        d["Elevated"] is False and d["OpenResult"] == 5):
                    raise ValueError("unexpected initial direct ACPI-WMI result")
                self.startup_audit = fixed
                return {"kind": "ready", "startup_audit": fixed}

            def sample(self):
                if self.startup_audit is None:
                    raise ValueError("not initialized")
                if self.samples >= self.limit:
                    raise ValueError("PModeProbe attempt limit reached")
                self.samples += 1
                e = self.env
                if e.state != 3 or e.instances != 0 or e.reparse:
                    raise ValueError("task not Ready/idle before sample")
                before_mtime = e.state_mtime
                before_run = e.last_run
                # Steady-state MUST NOT call direct WMI
                e.task_calls += 1
                r = e.next_task_result
                if r["timed_out"]:
                    raise ValueError("task timed out")
                req_time = before_mtime + 10
                if r["advance_mtime"]:
                    e.state_mtime = req_time + 5
                captured_at = req_time + 2 if r["fresh_captured_at"] else before_mtime - 5
                if r["advance_last_run"]:
                    e.last_run = req_time + 5
                e.state = r["post_state"]
                e.instances = r["post_instances"]
                e.last_result = r["post_last_result"]
                ok = (
                    r["ProbeSucceeded"] and r["Transport"] == "ScheduledTask" and r["MethodId"] == 2 and
                    r["Elevated"] is True and r["Mode"] == "Performance" and r["RawValue"] == 1 and
                    r["OpenResult"] == 0 and r["ExecuteResult"] == 0 and r["CloseResult"] == 0 and
                    e.state_mtime > before_mtime and captured_at >= req_time and e.state_mtime >= captured_at and
                    e.state == 3 and e.instances == 0 and e.last_result == 0 and e.last_run > before_run
                )
                if not ok:
                    # Must NOT fall back to previous observation
                    raise ValueError("fresh Performance observation failed")
                self.last_pmode = r["Mode"]
                return {"kind": "gpu_host", "pmode": r["Mode"], "direct_skipped": True}

            def shutdown(self):
                if self.startup_audit is None:
                    raise ValueError("shutdown before ready")
                cur = self.fixed_audit()
                if cur != self.startup_audit:
                    raise ValueError("shutdown audit mismatch")
                self.shutdown_audited = True
                return {"kind": "closed", "shutdown_audit": {"ok": True, "matched_startup": True}}

            def eof(self):
                if not self.shutdown_audited:
                    raise ValueError("EOF without completed shutdown audit")

        # 1. Normal consecutive samples: direct WMI called ONCE, steady-state uses task only, clean shutdown
        env = MockEnv()
        host = OfflineHostModel(env, limit=3)
        host.ready()
        self.assertEqual(env.direct_calls, 1)
        for _ in range(3):
            f = host.sample()
            self.assertEqual(f["pmode"], "Performance")
            self.assertTrue(f["direct_skipped"])
        self.assertEqual(env.direct_calls, 1)
        self.assertEqual(env.task_calls, 3)
        # 4th sample hits attempt limit
        with self.assertRaisesRegex(ValueError, "attempt limit"):
            host.sample()
        self.assertTrue(host.shutdown()["shutdown_audit"]["ok"])
        host.eof()

        # 2. Fixed audit startup & shutdown faults
        for label, mut in (
            ("sha256_mismatch", lambda e: setattr(e, "reader_sha", "0" * 64)),
            ("dacl_mismatch", lambda e: setattr(e, "runner_ace", 0x1F01FF)),
            ("action_mismatch", lambda e: setattr(e, "action_args", "evil")),
            ("elevated_caller", lambda e: setattr(e, "caller_elevated", True)),
            ("reparse_point", lambda e: setattr(e, "reparse", True)),
            ("unexpected_direct_success", lambda e: e.direct_result.update(ProbeSucceeded=True, OpenResult=0)),
            ("unexpected_direct_err", lambda e: e.direct_result.update(OpenResult=2)),
        ):
            with self.subTest(startup_fault=label):
                e = MockEnv()
                mut(e)
                with self.assertRaises(ValueError):
                    OfflineHostModel(e).ready()

        # Shutdown boot mismatch & EOF without shutdown audit
        e = MockEnv()
        h = OfflineHostModel(e)
        h.ready()
        e.boot_record = 72184
        with self.assertRaisesRegex(ValueError, "shutdown audit mismatch"):
            h.shutdown()
        with self.assertRaisesRegex(ValueError, "EOF without completed shutdown audit"):
            h.eof()

        # 3. Per-observation dynamic faults (must reject and never fall back)
        dynamic_faults = [
            ("pre_running", lambda e: setattr(e, "state", 4)),
            ("pre_instance", lambda e: setattr(e, "instances", 1)),
            ("stale_state_json", lambda e: e.next_task_result.update(advance_mtime=False)),
            ("stale_captured_at", lambda e: e.next_task_result.update(fresh_captured_at=False)),
            ("unupdated_last_run", lambda e: e.next_task_result.update(advance_last_run=False)),
            ("non_performance", lambda e: e.next_task_result.update(Mode="Balanced", RawValue=0)),
            ("wrong_method_id", lambda e: e.next_task_result.update(MethodId=1)),
            ("not_elevated", lambda e: e.next_task_result.update(Elevated=False)),
            ("wrong_transport", lambda e: e.next_task_result.update(Transport="Direct")),
            ("ready_return_fail", lambda e: e.next_task_result.update(post_state=4)),
            ("nonzero_task_result", lambda e: e.next_task_result.update(post_last_result=1)),
            ("task_timeout", lambda e: e.next_task_result.update(timed_out=True)),
        ]
        for label, mut in dynamic_faults:
            with self.subTest(dynamic_fault=label):
                e = MockEnv()
                h = OfflineHostModel(e, limit=3)
                h.ready()
                self.assertEqual(h.sample()["pmode"], "Performance")
                mut(e)
                with self.assertRaises(ValueError):
                    h.sample()


if __name__ == "__main__":
    unittest.main(verbosity=2)
