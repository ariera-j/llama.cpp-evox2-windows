"""Offline acceptance and fault-injection tests for HIP-I1."""
import base64
import copy
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import run_hip_i_suite as suite


RUN_ID = "hip-i1-mock"
BOOT = "2026-11-28T02:39:40.0575102Z"


def first_hash(pins):
    return {name: (value if isinstance(value, str) else value[0]).lower() for name, value in pins.items()}


def make_audit(h):
    flags = [f"{name}:BOOL=ON" for name in suite.CACHE_ON] + [f"{name}:BOOL=OFF" for name in suite.CACHE_OFF]
    refs = {}
    catalogs = {}
    for group, spec in h["suites"].items():
        refs[group] = [
            f"PASS {case} reference SHA256 {digest}" if group == "hip2" else f"REFERENCE {case} SHA256 {digest}"
            for case, digest in spec["reference_sha256"].items()
        ]
        catalogs[group] = [f"{case} mock catalog row" for case in spec["order"]]
    return {
        "Head": h["source_commit"], "Clean": True, "Hip2Ancestor": True, "Branch": h["branch"],
        "RemoteRefs": {"main": h["main_sha"], h["branch"]: h["source_commit"], h["product_branch"]: h["product_sha"]},
        "SourceCommit": h["source_commit"], "BuildIdentity": "Verified", "RuntimeScope": "RuntimeDependenciesV1",
        "NormalSourceCommit": h["source_commit"], "NormalBuildIdentity": "Verified",
        "PMode": "Performance", "BootUtc": BOOT, "SysId": 100, "AppId": 200,
        "PhysAvailGiB": 25.0, "CommitGiB": 9.0, "CommitLimitGiB": 60.0, "DedicatedGiB": 0.42,
        "SharedGiB": 0.02, "ResidualCount": 0,
        "ProbeStart": {
            "Mem": {"PhysAvailGiB": 25.0, "CommitGiB": 9.0, "CommitLimGiB": 60.0},
            "Wddm": {"DedicatedGiB": 0.42, "SharedGiB": 0.02},
        },
        "Hashes": first_hash(h["test_build"]["artifacts_sha256"]),
        "NormalHashes": first_hash(suite.normal_build_pins(h)),
        "SourceHashes": first_hash(h["sources_sha256"]),
        "LibompSystem32": h["libomp_sha256"], "PythonExe": h["python_exe"], "PythonVersion": h["python_version"],
        "PythonSha256": h["python_sha256"], "PythonSysExecutable": h["python_exe"],
        "PythonPrefix": r"C:\Python314", "PythonBasePrefix": r"C:\Python314", "EnumeratedDevices": ["ROCm0: AMD Radeon(TM) 8060S"],
        "GpuEnv": dict.fromkeys(suite.GPU_ENV_VARS), "RuntimeDetails": copy.deepcopy(h["runtime_details"]),
        "NormalExports": [], "TestExports": sorted(h["test_build"]["hip_evox2_exports"]),
        "CMake": {
            "normal": {"Flags": flags, "Target": "gfx1151", "TestEnabled": False, "Harnesses": []},
            "test": {"Flags": flags, "Target": "gfx1151", "TestEnabled": True, "Harnesses": ["hip2a", "hip3a"]},
        },
        "Catalog": catalogs, "ReferenceOutput": refs,
    }


def case_output(case, h):
    group = suite.case_group(case)
    digest = h["suites"][group]["reference_sha256"].get(case)
    stdout = f"{case} MOCK\r\n"
    stdout += f"PASS {case} reference SHA256 {digest}\r\n" if digest else f"PASS {case} allocation-only\r\n"
    stderr = "ggml_cuda_init: found 1 ROCm devices\r\n"
    if group == "hip3":
        prefix = "FP3_ROUTE" if digest else "FP3_REJECT"
        fields = suite.EXPECTED_ROUTE[case]
        stderr += f"{prefix} {case} " + " ".join(f"{key}={value}" for key, value in fields.items()) + "\r\n"
    if case in suite.SCHED_EXPECTED:
        if case == suite.PLACEMENT_CASE:
            stderr += f"placement probe {case} hip_buft=0 hip_op=0 cpu_buft=1 cpu_op=1\r\n"
        else:
            stdout += "max relative error 0.000031 max condition 5.1\r\n"
        stderr += case + " " + " ".join(f"{k}={v}" for k, v in suite.SCHED_EXPECTED[case].items()) + "\r\n"
    return stdout, stderr


def make_report(case, audit, h, index):
    start = f"2026-11-29T07:57:{index:02d}.0317234Z"
    end = f"2026-11-29T07:57:{index:02d}.3317234Z"
    window = {
        "Mem": {"PhysAvailGiB": 25, "CommitGiB": 9.0, "CommitLimGiB": 60},
        "Wddm": {"DedicatedGiB": 0.42, "SharedGiB": 0.02},
        "PMode": "Performance", "BootUtc": BOOT, "SysId": audit["SysId"] + index - 1, "AppId": audit["AppId"],
    }
    post = copy.deepcopy(window)
    post.update(SysId=post["SysId"] + 1, CommitDeltaGiB=0, DedicatedDeltaGiB=0, ResidualCount=0, SysErrors=[], AppErrors=[])
    stdout, stderr = case_output(case, h)
    return {
        "CaseId": case, "Pid": 4000 + index, "ProcessStartUtc": start,
        "StartUtc": start, "EndUtc": end, "ElapsedSeconds": 0.3,
        "TimedOut": False, "Unconfirmed": False, "ExitCode": 0, "MonitorError": None,
        "Command": suite.expected_command(case, h), "GpuEnv": copy.deepcopy(audit["GpuEnv"]),
        "PythonExe": h["python_exe"], "PythonSha256": h["python_sha256"],
        "Pre": window, "Post": post,
        "DuringSamples": [], "DuringSampleErrors": [], "DuringPeakNote": "unmeasured (no in-process sample)",
        "Stdout": stdout, "Stderr": stderr, "LogStem": suite.expected_log_stem(RUN_ID, case, h),
    }


def raw_files(report):
    state = {key: report[key] for key in (
        "CaseId", "Pid", "ProcessStartUtc", "LogStem", "TimedOut", "Unconfirmed", "ExitCode", "ElapsedSeconds",
        "MonitorError", "Command",
    )}
    state.update(StartedUtc=report["StartUtc"], EndedUtc=report["EndUtc"], Status="Completed")
    return {
        "stdout.log": report["Stdout"].encode(),
        "stderr.log": report["Stderr"].encode(),
        "report.json": json.dumps(report).encode(),
        "state.json": json.dumps(state).encode(),
    }


class MockTransport:
    def __init__(self):
        self.handoff = suite.load_handoff()
        self.audit = make_audit(self.handoff)
        self.cases = []
        self.downloads = []
        self.case_fault = None
        self.log_fault = None
        self.log_files = {}

    def ssh(self, script, remote, timeout):
        if "AUDIT_JSON=" in script:
            if re.search(r"\bgpu\s+--case\b", script):
                raise AssertionError("GPU command in pre-audit")
            return suite.CommandResult(0, "AUDIT_JSON=" + json.dumps(self.audit), "")
        case = re.search(r"\$caseId = '([^']+)'", script)[1]
        self.cases.append(case)
        report = make_report(case, self.audit, self.handoff, len(self.cases))
        if self.case_fault:
            result = self.case_fault(case, report)
            if result is not None:
                return result
        self.log_files = raw_files(report)
        if self.log_fault:
            self.log_fault("before_hash", case, self.log_files)
        report["RemoteLogHashes"] = {name: suite.sha256(raw) for name, raw in self.log_files.items()}
        return suite.CommandResult(0, "REPORT_JSON=" + json.dumps(report), "")

    def scp(self, glob, dest, timeout):
        case = self.cases[-1]
        self.downloads.append(case)
        prefix = glob.rsplit("/", 1)[-1].removesuffix(".*")
        logs = self.log_files.copy()
        if self.log_fault:
            result = self.log_fault("after_hash", case, logs)
            if result is not None:
                return result
        for name, raw in logs.items():
            (dest / f"{prefix}.{name}").write_bytes(raw)
        return suite.CommandResult(0, "", "")


class SupervisorTests(unittest.TestCase):
    def run_mock(self, transport, *, pre=False):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            suite.subprocess, "run", side_effect=AssertionError("mock must never spawn processes")
        ):
            root = Path(tmp)
            result = suite.run_suite(root, pre, 96, ssh_runner=transport.ssh, scp_runner=transport.scp, run_id=RUN_ID)
            run = root / RUN_ID
            for name in ("conditions.json", "summary-progress.json", "summary-final.json", suite.HANDOFF_PATH.name):
                self.assertTrue((run / name).is_file(), name)
            self.assertEqual(json.loads((run / "summary-final.json").read_bytes()), result)
            for row in (run / "SHA256SUMS").read_text().splitlines():
                digest, path = row.split("  ", 1)
                self.assertEqual(digest, suite.sha256((run / path).read_bytes()))
            return result

    def test_full_23_case_order_counts_and_92_files(self):
        t = MockTransport()
        result = self.run_mock(t)
        self.assertEqual(result["overall_status"], "PASS", result["stop_reason"])
        self.assertEqual(t.cases, suite.CASES)
        self.assertEqual(t.downloads, suite.CASES)
        self.assertEqual(result["counts"], {"hip2": 14, "hip3": 9, "numerical": 19, "non_numerical": 4})
        self.assertEqual(result["raw_logs_verified"], 92)
        self.assertEqual(result["reports_revalidated"], 23)
        self.assertEqual((result["ssh_calls"], result["scp_calls"]), (24, 23))
        self.assertTrue(all(row["live_status"] == row["recovered_status"] == row["status"] == "PASS"
                            for row in result["cases"]))
        self.assertTrue(all(row["during_samples_count"] == 0 and row["during_peak_note"].startswith("unmeasured") for row in result["cases"]))

    def test_pre_audit_only_zero_case_or_log_transfers(self):
        t = MockTransport()
        result = self.run_mock(t, pre=True)
        self.assertEqual(result["overall_status"], "PRE_AUDIT_PASS")
        self.assertEqual(result["cases"], [])
        self.assertEqual(result["reports_revalidated"], 0)
        self.assertEqual((result["ssh_calls"], result["scp_calls"]), (1, 0))

    def test_audit_catalog_empty_partial_duplicate_swapped_and_foreign(self):
        for group, order in (("hip2", suite.HIP2_CASES), ("hip3", suite.HIP3_CASES)):
            for invalid in ([], order[:-1], [order[0], *order[:-1]], order[::-1], [*order[:-1], "foreign"]):
                with self.subTest(group=group, invalid=invalid):
                    t = MockTransport()
                    t.audit["Catalog"][group] = [f"{case} mock row" for case in invalid]
                    self.assertEqual(self.run_mock(t)["overall_status"], "STOP")
                    self.assertEqual(t.cases, [])

    def test_mismatched_sha_dll_fixture_and_reference_terminate_audit(self):
        def modify(t, kind):
            if kind in {"Head", "SourceCommit", "RuntimeScope", "PythonSha256", "PythonVersion"}:
                t.audit[kind] = "wrong"
            elif kind == "main":
                t.audit["RemoteRefs"]["main"] = "0" * 40
            elif kind in {"branch", "product"}:
                key = t.handoff["branch" if kind == "branch" else "product_branch"]
                t.audit["RemoteRefs"][key] = "0" * 40
            elif kind in {"HIP-2 reference", "HIP-3 reference"}:
                group = "hip2" if kind == "HIP-2 reference" else "hip3"
                t.audit["ReferenceOutput"][group][0] = "REFERENCE fabricated"
            elif kind == "fixture":
                t.audit["SourceHashes"]["tools/evox2/hip2a/fixtures.py"] = "0" * 64
            elif kind == "runtime data":
                t.audit["RuntimeDetails"]["RuntimeDependenciesDataTrees"][0]["Sha256"] = "0" * 64
            else:
                expected = {"normal": t.handoff["normal_build"]["ggml_hip_dll_sha256"],
                            "old": t.handoff["retired_hip_dll_sha256"]}
                t.audit["Hashes"]["ggml-hip.dll"] = expected.get(kind, "0" * 64)
        for kind in ("Head", "SourceCommit", "RuntimeScope", "PythonSha256", "PythonVersion", "main", "branch",
                     "product", "HIP-2 reference", "HIP-3 reference", "fixture", "runtime data", "normal", "old", "DLL"):
            with self.subTest(kind=kind):
                t = MockTransport()
                modify(t, kind)
                self.assertEqual(self.run_mock(t)["overall_status"], "STOP")
                self.assertEqual(t.cases, [])

    def test_export_build_swaps_and_missing_harness(self):
        for field in ("NormalExports", "TestExports", "CMake", "EnumeratedDevices"):
            with self.subTest(field=field):
                t = MockTransport()
                t.audit[field] = ["test export", "extra test export"]
                self.assertEqual(self.run_mock(t)["overall_status"], "STOP")
                self.assertEqual(t.cases, [])

    def test_false_pass_foreign_duplicate_reference_and_fallback(self):
        for case in ("1", "3", suite.PLACEMENT_CASE, "N-FP3-META"):
            h = suite.load_handoff()
            stdout, stderr = case_output(case, h)
            pass_line = stdout.splitlines()[1]
            for extra in (pass_line, "PASS foreign allocation-only", "REFERENCE " + case, "CPU fallback"):
                with self.subTest(case=case, extra=extra), self.assertRaises(ValueError):
                    suite.validate_case_output(case, stdout + extra + "\n", stderr, h)
            with self.assertRaises(ValueError):
                suite.validate_case_output(case, stdout, stderr + pass_line, h)

    def test_route_conflicts_spans_pitch_sgemm_and_non_compute_counters(self):
        h = suite.load_handoff()
        for case, old, new in (
            ("S-ID-PIN-COPY", "observed_span=4104", "observed_span=4105"),
            ("S-ID-PIN-COPY", "observed_pitch=2048", "observed_pitch=8"),
            ("S-HC-CPU", "split_copy=1", "split_copy=0"),
            ("S-HC-PIN-COPY", "sgemms=1", "sgemms=2"),
            (suite.PLACEMENT_CASE, "compute=0", "compute=1"),
            ("N-FP3-META", "kernels=0", "kernels=1"),
            ("N-FP3-BUF", "ops=0", "ops=1"),
            ("S-FP3-PIN-REJECT", "compute=0", "compute=1"),
            ("4-V", "index_offset=12", "index_offset=0"),
            ("3-X", "index_span=512", "index_span=12"),
        ):
            with self.subTest(case=case, field=old), self.assertRaises(ValueError):
                stdout, stderr = case_output(case, h)
                self.assertIn(old, stderr)
                suite.validate_case_output(case, stdout, stderr.replace(old, new), h)
        for case in ("1", "3", "S-HC-CPU"):
            stdout, stderr = case_output(case, h)
            for extra in ("FP3_ROUTE wrong", "S-HC-PIN-COPY backend=CPU"):
                with self.subTest(case=case, extra=extra), self.assertRaises(ValueError):
                    suite.validate_case_output(case, stdout, stderr + extra, h)

    def test_stop_mid_hip2_and_hip3_and_partial_counts(self):
        for failed in ("5", "4"):
            t = MockTransport()
            def fault(case, report):
                if case == failed:
                    report["Stdout"] += "PASS foreign allocation-only\n"
            t.case_fault = fault
            result = self.run_mock(t)
            end = suite.CASES.index(failed)
            self.assertEqual(t.cases, suite.CASES[:end + 1])
            self.assertEqual(result["overall_status"], "STOP")
            self.assertEqual(sum(result["counts"][key] for key in ("hip2", "hip3")), end)
            self.assertEqual(result["raw_logs_verified"], 4 * (end + 1))
            self.assertEqual(result["reports_revalidated"], end)

    def test_ssh_disconnect_controller_timeout_child_timeout_and_events(self):
        for kind in ("disconnect", "ssh_timeout", "case_timeout", "event", "unreadable", "cursor", "boot", "p-mode", "residual"):
            with self.subTest(kind=kind):
                t = MockTransport()
                def fault(case, report):
                    if kind == "disconnect":
                        return suite.CommandResult(255, "", "connection closed")
                    if kind == "ssh_timeout":
                        raise subprocess.TimeoutExpired("ssh", suite.SSH_TIMEOUT_SEC)
                    if kind == "case_timeout":
                        report.update(TimedOut=True, ElapsedSeconds=60)
                    elif kind == "event":
                        report["Post"]["SysErrors"] = [{"Id": 4101}]
                    elif kind == "unreadable":
                        report.update(Post=None, MonitorError="Get-WinEvent access denied")
                    elif kind == "cursor":
                        report["Pre"]["SysId"] -= 1
                    elif kind == "boot":
                        report["Post"]["BootUtc"] = "changed"
                    elif kind == "p-mode":
                        report["Post"]["PMode"] = "Quiet"
                    elif kind == "residual":
                        report["Post"]["ResidualCount"] = 1
                t.case_fault = fault
                result = self.run_mock(t)
                self.assertEqual(result["overall_status"], "STOP")
                self.assertEqual(t.cases, ["1"])
                if kind in ("disconnect", "ssh_timeout"):
                    self.assertEqual(t.downloads, [])

    def test_memory_recovery_and_commit_wddm_bounds(self):
        for kind in ("physical", "commit", "dedicated", "downward"):
            with self.subTest(kind=kind):
                t = MockTransport()
                def fault(case, report):
                    post = report["Post"]
                    if kind == "physical":
                        post["Mem"]["PhysAvailGiB"] = 15.999
                    elif kind == "commit":
                        post["Mem"]["CommitGiB"] += 4.001
                        post["CommitDeltaGiB"] = 4.001
                    elif kind == "dedicated":
                        post["Wddm"]["DedicatedGiB"] += 4.001
                        post["DedicatedDeltaGiB"] = 4.001
                    else:
                        post["Mem"]["CommitGiB"] -= 4.001
                        post["CommitDeltaGiB"] = -4.001
                t.case_fault = fault
                self.assertEqual(self.run_mock(t)["overall_status"], "STOP")
                self.assertEqual(t.cases, ["1"])

    def test_in_process_memory_critical_boundaries_and_healthy_sample(self):
        for phys, commit, expected in ((0, 60, "FAIL"), (1, 9, "FAIL"), (24, 59, "FAIL"), (1.01, 58.99, "PASS")):
            with self.subTest(phys=phys, commit=commit):
                t = MockTransport()
                def sample(case, report):
                    report["ElapsedSeconds"] = 2.1
                    report["DuringSamples"] = [{
                        "ElapsedSec": 2, "PhysAvailGiB": phys, "CommitGiB": commit, "CommitLimitGiB": 60,
                        "ProcWsMiB": 10, "ProcPrivMiB": 8,
                    }]
                    report["DuringPeakNote"] = "sampled at approximately 2s intervals"
                t.case_fault = sample
                result = self.run_mock(t)
                self.assertEqual(result["cases"][0]["status"], expected, result["stop_reason"])
                if expected == "FAIL":
                    self.assertEqual(t.cases, ["1"])
                    self.assertIn("In-process resource exhaustion", result["stop_reason"])
                else:
                    self.assertEqual(result["overall_status"], "PASS", result["stop_reason"])

    def test_audit_probe_recovery_gates(self):
        for key, bad in (("DedicatedGiB", 4.421), ("CommitGiB", 13.001), ("PhysAvailGiB", 15.9), ("CommitGiB", 60)):
            with self.subTest(key=key, bad=bad):
                t = MockTransport()
                t.audit[key] = bad
                result = self.run_mock(t, pre=True)
                self.assertEqual(result["overall_status"], "STOP")
                self.assertEqual(t.cases, [])
                self.assertEqual(t.downloads, [])

    def test_gpu_backend_error_in_both_streams_without_rejecting_normal_output(self):
        h = suite.load_handoff()
        for case in suite.CASES:
            stdout, stderr = case_output(case, h)
            suite.validate_case_output(case, stdout, stderr, h)
            for error in ("HIP error: invalid device", "ROCm failure", "out of memory", "GGML_ASSERT"):
                with self.subTest(case=case, error=error):
                    for out, err in ((stdout + error + "\n", stderr), (stdout, stderr + error + "\n")):
                        with self.assertRaisesRegex(ValueError, "Backend error diagnostic"):
                            suite.validate_case_output(case, out, err, h)

    def test_new_gpu_env_overrides_and_exact_drift(self):
        invalid = {key: ("1", "0", "") for key in suite.GPU_ENV_UNSET}
        invalid.update({key: ("1", "-1", "1junk", "false") for key in suite.GPU_ENV_ZERO_OR_UNSET})
        for key, vals in invalid.items():
            for value in vals:
                with self.subTest(key=key, value=value):
                    t = MockTransport()
                    t.audit["GpuEnv"][key] = value
                    result = self.run_mock(t)
                    self.assertEqual(result["overall_status"], "STOP")
                    self.assertIn(key, result["stop_reason"])
                    self.assertEqual(t.cases, [])
        for key in suite.GPU_ENV_ZERO_OR_UNSET:
            for before, during in ((None, "0"), ("0", None)):
                with self.subTest(key=key, before=before):
                    t = MockTransport()
                    t.audit["GpuEnv"][key] = before
                    suite.validate_gpu_env_dict(t.audit["GpuEnv"])
                    def drift(case, report):
                        if case == "1-NC":
                            report["GpuEnv"][key] = during
                    t.case_fault = drift
                    result = self.run_mock(t)
                    self.assertEqual(t.cases, ["1", "1-NC"])
                    self.assertEqual(result["counts"]["hip2"], 1)
                    self.assertIn("GPU environment changed since pre-audit", result["stop_reason"])

    def test_utc_timestamp_formats_and_wall_clock_order(self):
        cases = (
            ("StartUtc", "invalid"), ("ProcessStartUtc", "2026-02-30T00:00:00Z"),
            ("EndUtc", "2026-11-29T07:57:01.3317234"), ("EndUtc", "2026-11-29T07:57:01.3317234+09:00"),
            ("StartUtc", "2026-11-29T07:57:01.0317235Z"), ("EndUtc", "2026-11-29T07:57:01.0317233Z"),
        )
        for field, value in cases:
            with self.subTest(field=field, value=value):
                t = MockTransport()
                def invalid(case, report):
                    report[field] = value
                t.case_fault = invalid
                self.assertEqual(self.run_mock(t)["overall_status"], "STOP")
                self.assertEqual(t.cases, ["1"])
        t = MockTransport()
        rep = make_report("1", t.audit, t.handoff, 1)
        rep.update(EndUtc="2026-11-29T07:57:01.0317235+00:00", ElapsedSeconds=2.1)
        result = suite.evaluate_report_dict("1", rep, t.audit, RUN_ID, (100, 200), t.handoff)
        self.assertEqual(result["status"], "PASS", result["reason"])

    def test_duplicate_pid_and_canonical_process_start_never_finalize_pass(self):
        t = MockTransport()
        def duplicate(case, report):
            if case == "1-NC":
                report.update(Pid=4001, StartUtc="2026-11-29T07:57:01Z",
                              ProcessStartUtc="2026-11-29T07:57:01.0317234+00:00")
        t.case_fault = duplicate
        result = self.run_mock(t)
        self.assertEqual(t.cases, ["1", "1-NC"])
        self.assertEqual([c["status"] for c in result["cases"]], ["PASS", "FAIL"])
        self.assertEqual(result["counts"]["hip2"], 1)
        self.assertIn("Duplicate process identity", result["stop_reason"])

    def test_log_missing_duplicate_corrupt_transport_and_rejudge(self):
        for kind in ("missing", "duplicate", "corrupt", "scp_failed", "rejudge", "state_disagrees"):
            with self.subTest(kind=kind):
                t = MockTransport()
                def fault(phase, case, logs):
                    if kind == "rejudge" and phase == "before_hash":
                        rep = json.loads(logs["report.json"])
                        rep["Stdout"] += "PASS foreign allocation-only\n"
                        logs.update(raw_files(rep))
                    if kind == "state_disagrees" and phase == "before_hash":
                        state = json.loads(logs["state.json"])
                        state["Pid"] += 1
                        logs["state.json"] = json.dumps(state).encode()
                    if phase == "after_hash":
                        if kind == "missing":
                            del logs["state.json"]
                        elif kind == "duplicate":
                            logs["report-copy.json"] = logs["report.json"]
                        elif kind == "corrupt":
                            logs["stderr.log"] += b"changed"
                        elif kind == "scp_failed":
                            return suite.CommandResult(1, "", "lost SCP")
                t.log_fault = fault
                result = self.run_mock(t)
                self.assertEqual(result["overall_status"], "STOP", result["stop_reason"])
                self.assertEqual(t.cases, ["1"])
                self.assertEqual(result["reports_revalidated"], 0)
                self.assertEqual(result["cases"][0]["live_status"], "PASS")
                self.assertEqual(result["cases"][0]["status"], "UNCONFIRMED")
                if kind == "rejudge":
                    self.assertIn("(FAIL)", result["stop_reason"])

    def test_progress_summary_keeps_case_unconfirmed_during_scp(self):
        t = MockTransport()
        original_scp = t.scp
        observed = []
        def inspect_progress(remote, dest, timeout):
            progress = json.loads((dest.parents[2] / "summary-progress.json").read_bytes())
            case = progress["cases"][-1]
            observed.append((case["live_status"], case["status"]))
            return original_scp(remote, dest, timeout)
        t.scp = inspect_progress
        result = self.run_mock(t)
        self.assertEqual(result["overall_status"], "PASS", result["stop_reason"])
        self.assertEqual(observed, [("PASS", "UNCONFIRMED")] * 23)

    def test_duplicate_transport_marker_duplicate_json_and_run_id(self):
        for text in ('REPORT_JSON={}\nREPORT_JSON={}', 'REPORT_JSON={"a": 1,"a": 2}', 'REPORT_JSON={"bad":NaN}'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                suite.parse_marker(text, "REPORT_JSON=")
        for value in ("../escape", "hip-i1-';exit", "hip-i1-A"):
            with self.assertRaises(ValueError):
                suite.validate_run_id(value)

    def test_pinned_handoff_and_refuses_output_collision(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fake.json"
            path.write_bytes(suite.HANDOFF_PATH.read_bytes() + b" ")
            with patch.object(suite, "HANDOFF_PATH", path), self.assertRaisesRegex(ValueError, "SHA-256"):
                suite.load_handoff()
            t = MockTransport()
            (Path(tmp) / RUN_ID).mkdir()
            with self.assertRaises(FileExistsError):
                suite.run_suite(Path(tmp), True, 96, ssh_runner=t.ssh, scp_runner=t.scp, run_id=RUN_ID)
            with self.assertRaisesRegex(ValueError, "96 GB"):
                suite.run_suite(Path(tmp), True, 64, ssh_runner=t.ssh, scp_runner=t.scp, run_id=RUN_ID)

    def test_existing_fixed_artifacts_if_evidence_supplied(self):
        evidence = os.environ.get("HIP_I1_HISTORICAL_EVIDENCE")
        if not evidence:
            h = suite.load_handoff()
            self.assertEqual(len(h["historical_pins_sha256"]), 5)
            self.assertTrue(all(re.fullmatch(r"[0-9a-f]{64}", v) for v in h["historical_pins_sha256"].values()))
            return
        h = suite.load_handoff()
        for file, digest in h["historical_pins_sha256"].items():
            self.assertEqual(suite.sha256((Path(evidence) / file).read_bytes()), digest, file)

    def test_powershell_generation_quoting_windows_paths_and_exit_checks(self):
        h = suite.load_handoff()
        audit = make_audit(h)
        pre = suite.build_pre_audit_ps(h)
        cases = [suite.build_case_ps(case, RUN_ID, (100, 200), audit, h) for case in suite.CASES]
        self.assertNotIn("gpu --case", pre)
        for case, script in zip(suite.CASES, cases):
            self.assertNotRegex(script, r"(?i)\$\{?input\b")
            self.assertIn(f"$caseId = '{case}'", script)
            self.assertIn(suite.fixture_args(case, h), script)
            self.assertIn("$exitCode = $proc.ExitCode", script)
            self.assertIn("[IO.FileMode]::CreateNew", script)
            self.assertIn("BaseStream.CopyToAsync", script)
            self.assertNotIn("build-h2e4", script)
        self.assertIn("if ($LASTEXITCODE -ne 0)", pre)
        self.assertNotIn("test-backend-ops.exe') --", pre)
        self.assertEqual(suite.ps_quote("a'$b"), "'a''$b'")
        bootstrap = base64.b64decode(suite._PS_STDIN_BOOTSTRAP).decode("utf-16le")
        self.assertIn("[Console]::In.ReadLine()", bootstrap)
        self.assertIn("exit 1", bootstrap)
        self.assertNotIn("-i", suite.SSH_OPTIONS)
        pwsh = os.environ.get("HIP_I1_PWSH")
        if not pwsh:
            return
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index, script in enumerate([pre, *cases, bootstrap]):
                (root / f"{index:02}.ps1").write_text(script, encoding="utf-8-sig")
            parser = r"""
$errorsFound = @()
Get-ChildItem -Filter *.ps1 | ForEach-Object {
    $tokens = $null
    $errors = $null
    $null = [System.Management.Automation.Language.Parser]::ParseFile($_.FullName, [ref]$tokens, [ref]$errors)
    $errorsFound += @($errors | ForEach-Object { "$($_.Extent.File):$($_.Extent.StartLineNumber) $($_.Message)" })
}
if ($errorsFound.Count) { $errorsFound | Write-Output; exit 1 }
"""
            result = subprocess.run([pwsh, "-NoProfile", "-NonInteractive", "-Command", parser],
                                    cwd=root, capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            for script, expected in (("Write-Output 'marker $literal'", 0), ("throw 'simulated failure'", 1)):
                encoded = base64.b64encode(script.encode()) + b"\n"
                result = subprocess.run([pwsh, "-NoProfile", "-NonInteractive", "-EncodedCommand", suite._PS_STDIN_BOOTSTRAP],
                                        input=encoded, capture_output=True, timeout=20)
                self.assertEqual(result.returncode, expected, result.stderr)
                if expected == 0:
                    self.assertEqual(result.stdout.strip(), b"marker $literal")

    def test_generated_case_with_local_dummy_child(self):
        pwsh = os.environ.get("HIP_I1_PWSH")
        if not pwsh:
            self.skipTest("set HIP_I1_PWSH to exercise the process wrapper")
        h = suite.load_handoff()
        audit = make_audit(h)
        with tempfile.TemporaryDirectory(prefix="hip i1 ") as tmp:
            root = Path(tmp)
            child = root / "dummy child.py"
            child.write_text(
                "import sys, time\n"
                "if sys.argv[1] == 'exhausted':\n"
                "    sys.stdout.buffer.write(b'before stop\\r\\n')\n"
                "    sys.stdout.buffer.flush()\n"
                "if sys.argv[1] in ('timeout', 'exhausted'):\n"
                "    time.sleep(5)\n"
                "if sys.argv[1] == 'sampled':\n"
                "    time.sleep(2.2)\n"
                "sys.stdout.buffer.write(b'mock stdout\\r\\n')\n"
                "sys.stderr.buffer.write(b'mock stderr\\r\\n')\n"
                "raise SystemExit(0 if sys.argv[1] == 'sampled' else int(sys.argv[1]))\n",
                encoding="utf-8",
            )
            for mode, timeout in (("0", 2), ("7", 2), ("timeout", 0.25), ("exhausted", 4), ("sampled", 4), ("env-drift", 2)):
                with self.subTest(mode=mode):
                    stem = str(root / ("run-" + mode))
                    common = (
                        f"$bin={suite.ps_quote(str(root))}\n"
                        f"$py={suite.ps_quote(sys.executable)}\n"
                        "$pyHash='dummy'\n"
                        "$env:SystemRoot='/tmp'\n"
                        "$utf8=[Text.UTF8Encoding]::new($false,$true)\n"
                        "$gpuEnv=@{}\n"
                        "function Get-CompetingProcesses {}\n"
                        "function Get-Evox2PModeMetadata { return @{ProbeSucceeded=$true;Mode='Performance'} }\n"
                    )
                    if mode == "env-drift":
                        common += "$gpuEnv['GGML_CUDA_REGISTER_HOST']='0'\n"
                    memory = (
                        "$script:snapshots=0\n"
                        "function Get-MemSnapshot {\n"
                        "    $script:snapshots++\n"
                        "    if ($script:snapshots -eq 2) { return @{PhysAvailGiB=0;CommitGiB=60;CommitLimGiB=60} }\n"
                        "    return @{PhysAvailGiB=25;CommitGiB=9;CommitLimGiB=60}\n"
                        "}\n"
                    ) if mode == "exhausted" else (
                        "function Get-MemSnapshot { return @{PhysAvailGiB=25;CommitGiB=9;CommitLimGiB=60} }\n"
                    )
                    host = memory + (
                        "function Get-WddmSnapshot { return @{DedicatedGiB=0.42;SharedGiB=0.02} }\n"
                        f"function Get-BootUtc {{ return '{BOOT}' }}\n"
                        "function Get-EventAudit($channel, $after) { return @{Cursor=$after;Errors=@()} }\n"
                    )
                    with (
                        patch.object(suite, "build_common_ps", return_value=common),
                        patch.object(suite, "HOST_SNAPSHOT_PS", host),
                        patch.object(suite, "expected_log_stem", return_value=stem),
                        patch.object(suite, "fixture_args", return_value=f'"{child}" {mode}'),
                        patch.object(suite, "CASE_TIMEOUT_SEC", timeout),
                    ):
                        script = suite.build_case_ps("1", RUN_ID, (100, 200), audit, h)
                    result = subprocess.run(
                        [pwsh, "-NoProfile", "-NonInteractive", "-EncodedCommand", suite._PS_STDIN_BOOTSTRAP],
                        input=base64.b64encode(script.encode()) + b"\n", capture_output=True, timeout=10,
                    )
                    if mode == "env-drift":
                        self.assertEqual(result.returncode, 1, result.stderr)
                        self.assertIn(b"GPU environment changed: GGML_CUDA_REGISTER_HOST", result.stderr)
                        self.assertFalse(list(root.glob("run-env-drift.*")))
                        continue
                    self.assertEqual(result.returncode, 0, result.stderr)
                    report = suite.parse_marker(result.stdout.decode(), "REPORT_JSON=")
                    self.assertEqual(report["TimedOut"], mode == "timeout")
                    expected_exit = {"0": 0, "7": 7, "sampled": 0, "timeout": None, "exhausted": None}
                    self.assertEqual(report["ExitCode"], expected_exit[mode])
                    self.assertEqual(report["Unconfirmed"], mode == "exhausted", report["MonitorError"])
                    self.assertEqual(report["Post"]["ResidualCount"], 0)
                    if mode in ("exhausted", "sampled"):
                        self.assertEqual(report["DuringSamples"][0]["CommitLimitGiB"], 60)
                    if mode == "exhausted":
                        self.assertIn("In-process resource exhaustion", report["MonitorError"])
                        self.assertLess(report["ElapsedSeconds"], timeout)
                        self.assertEqual(len(report["DuringSampleErrors"]), 1)
                        self.assertEqual(Path(stem + ".stdout.log").read_bytes(), b"before stop\r\n")
                    for suffix in suite.LOG_SUFFIXES:
                        data = Path(stem + "." + suffix).read_bytes()
                        self.assertEqual(suite.sha256(data), report["RemoteLogHashes"][suffix])
                    if expected_exit[mode] is not None:
                        self.assertEqual(Path(stem + ".stdout.log").read_bytes(), b"mock stdout\r\n")
                        self.assertEqual(Path(stem + ".stderr.log").read_bytes(), b"mock stderr\r\n")

    def test_generated_gpu_environment_guard_keeps_audited_values(self):
        pwsh = os.environ.get("HIP_I1_PWSH")
        if not pwsh:
            self.skipTest("set HIP_I1_PWSH to exercise the environment guard")
        host_env = {key: value for key, value in os.environ.items() if key not in suite.GPU_ENV_VARS}
        script = suite._ps_gpu_env_check_snippet() + "Write-Output ($gpuEnv | ConvertTo-Json -Compress)"
        payload = base64.b64encode(script.encode()) + b"\n"
        for name, value, expected in (
            ("HIP_LAUNCH_BLOCKING", r"C:\ROCm\7.2\bin", 1),
            ("HIP_LAUNCH_BLOCKING", "1", 1),
            ("AMD_SERIALIZE_COPY", "3", 1),
            ("GGML_BACKEND_PATH", r"C:\old-build\ggml-hip.dll", 1),
            ("GGML_CUDA_REGISTER_HOST", "0", 0),
            ("GGML_CUDA_DISABLE_FUSION", "1junk", 1),
        ):
            with self.subTest(name=name, value=value):
                result = subprocess.run(
                    [pwsh, "-NoProfile", "-NonInteractive", "-EncodedCommand", suite._PS_STDIN_BOOTSTRAP],
                    env={**host_env, name: value}, input=payload, capture_output=True, timeout=10,
                )
                self.assertEqual(result.returncode, expected, result.stderr)
                if expected == 0:
                    self.assertEqual(json.loads(result.stdout)[name], value)
                else:
                    self.assertIn(name.encode(), result.stderr)


if __name__ == "__main__":
    unittest.main()
