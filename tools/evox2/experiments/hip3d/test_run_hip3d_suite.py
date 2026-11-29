#!/usr/bin/env python3
"""Offline mock unit tests for review/hip3d/run_hip3d_suite.py (no SSH/SCP/GPU)."""

import hashlib
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

import run_hip3d_suite as suite


def make_gpu_env(**overrides) -> dict:
    env = {k: None for k in suite.GPU_ENV_VARS}
    env.update(overrides)
    return env


def make_audit_json(**overrides) -> dict:
    base = {
        "Head": suite.PINNED["source_commit"],
        "RemoteMain": suite.PINNED["main_sha"],
        "RemoteBranch": suite.PINNED["source_commit"],
        "RemoteProduct": suite.PINNED["product_sha"],
        "Clean": True,
        "Hashes": dict(suite.EXPECTED_ARTIFACTS_SHA256),
        "FixturesPySha256": suite.PINNED["fixtures_py_sha256"],
        "CasesIncSha256": suite.PINNED["cases_inc_sha256"],
        "LibompSystem32": "4a20c1e5c115c29771a12324513eb109badac72180f79481527ad79d996ffb33",
        "PythonExe": suite.PINNED["python_exe"],
        "PythonSha256": "1" * 64,
        "PythonVersion": "Python 3.14.0",
        "PythonSysExecutable": suite.PINNED["python_exe"],
        "PythonBasePrefix": r"C:\Python314",
        "PythonPrefix": r"C:\Python314",
        "GpuEnv": make_gpu_env(),
        "EnumeratedDevices": ["ROCm0: AMD Radeon(TM) 8060S Graphics (110456 MiB, 110301 MiB free)"],
        "RuntimeDetails": {
            "RuntimePolicy": {"Verification": "DllAndRuntimeDataHashesVerified"},
            "RuntimeDataTrees": [{"Name": "rocblas", "Digest": "3a6de928"}],
            "RuntimeDependenciesExternal": [{"Name": "libomp140.x86_64.dll", "Sha256": "4a20c1e5"}],
            "RuntimeDependenciesDataTrees": [{"Name": "rocblas", "Digest": "3a6de928"}],
        },
        "PMode": "Performance",
        "BootUtc": "2026-11-28T02:39:40.0575102Z",
        "SysId": 70275,
        "AppId": 45136,
        "PhysAvailGiB": 25.5,
        "CommitGiB": 8.9,
        "CommitLimitGiB": 127.6,
        "DedicatedGiB": 0.42,
        "SharedGiB": 0.06,
    }
    base.update(overrides)
    return base


def make_route_stderr(case_id: str) -> str:
    e = suite.EXPECTED_ROUTE[case_id]
    prefix = "FP3_ROUTE" if case_id in suite.NUMERICAL_CASES else "FP3_REJECT"
    return f"{prefix} {case_id} " + " ".join(f"{k}={v}" for k, v in e.items()) + "\n"


def make_case_report(case_id: str, run_id: str = "hip3d-test-run", **overrides) -> dict:
    stderr = make_route_stderr(case_id)
    if case_id in suite.NUMERICAL_CASES:
        stdout = f"{case_id} DIRECT ...\nPASS {case_id} reference SHA256 {suite.EXPECTED_REF_SHA256[case_id]}\n"
    else:
        stdout = f"{case_id} NEGATIVE ...\nPASS {case_id} allocation-only\n"

    rep = {
        "CaseId": case_id,
        "Pid": 2345,
        "ProcessStartUtc": "2026-11-29T06:00:00Z",
        "StartUtc": "2026-11-29T06:00:00Z",
        "EndUtc": "2026-11-29T06:00:00.3Z",
        "ElapsedSeconds": 0.3,
        "TimedOut": False,
        "Unconfirmed": False,
        "ExitCode": 0,
        "MonitorError": None,
        "Command": f"{suite.PINNED['python_exe']} -I -B tools\\evox2\\hip3a\\fixtures.py gpu --case {case_id}",
        "GpuEnv": make_gpu_env(),
        "PythonExe": suite.PINNED["python_exe"],
        "PythonSha256": "1" * 64,
        "Pre": {
            "Mem": {"PhysAvailGiB": 25.5, "CommitGiB": 8.9, "CommitLimGiB": 127.6},
            "Wddm": {"DedicatedGiB": 0.42, "SharedGiB": 0.06},
            "PMode": "Performance",
            "BootUtc": "2026-11-28T02:39:40.0575102Z",
            "SysId": 70275,
            "AppId": 45136,
        },
        "DuringSamples": [],
        "DuringSampleErrors": [],
        "DuringPeakNote": "unmeasured (duration < 2s)",
        "Post": {
            "Mem": {"PhysAvailGiB": 25.4, "CommitGiB": 8.95, "CommitLimGiB": 127.6},
            "Wddm": {"DedicatedGiB": 0.42, "SharedGiB": 0.06},
            "PMode": "Performance",
            "BootUtc": "2026-11-28T02:39:40.0575102Z",
            "SysId": 70275,
            "AppId": 45136,
            "CommitDeltaGiB": 0.05,
            "DedicatedDeltaGiB": 0.0,
            "ResidualCount": 0,
            "SysErrors": [],
            "AppErrors": [],
        },
        "Stdout": stdout,
        "Stderr": stderr,
        "LogStem": suite.expected_log_stem(run_id, case_id),
    }
    for k, v in overrides.items():
        if k == "Post" and isinstance(v, dict):
            rep["Post"].update(v)
        elif k == "Pre" and isinstance(v, dict):
            rep["Pre"].update(v)
        else:
            rep[k] = v

    state_obj = {
        "CaseId": case_id,
        "Status": "Completed" if rep["ExitCode"] == 0 and not rep["TimedOut"] and not rep["Unconfirmed"] else "Failed",
        "Pid": rep["Pid"],
        "ProcessStartUtc": rep["ProcessStartUtc"],
        "ExitCode": rep["ExitCode"],
        "TimedOut": rep["TimedOut"],
        "Unconfirmed": rep["Unconfirmed"],
        "LogStem": rep["LogStem"],
    }
    if "RemoteLogHashes" not in overrides:
        rep_bytes = json.dumps(rep).encode("utf-8")
        st_bytes = json.dumps(state_obj).encode("utf-8")
        rep["RemoteLogHashes"] = {
            "stdout.log": hashlib.sha256(rep["Stdout"].encode("utf-8")).hexdigest(),
            "stderr.log": hashlib.sha256(rep["Stderr"].encode("utf-8")).hexdigest(),
            "report.json": hashlib.sha256(rep_bytes).hexdigest(),
            "state.json": hashlib.sha256(st_bytes).hexdigest(),
        }
    return rep


def make_default_mock_runners(run_id: str = "hip3d-test-run", report_overrides=None):
    report_overrides = report_overrides or {}
    calls = []
    files_by_case = {}

    def mock_ssh(ps_script: str, remote_cmd: str, timeout: int) -> suite.CommandResult:
        if "AUDIT_JSON=" in ps_script:
            calls.append("AUDIT")
            return suite.CommandResult(0, "AUDIT_JSON=" + json.dumps(make_audit_json()), "")
        cid = re.search(r"\$caseId = '([^']+)'", ps_script).group(1)
        calls.append(cid)
        rep = make_case_report(cid, run_id=run_id, **report_overrides.get(cid, {}))
        rep_clean = {k: v for k, v in rep.items() if k != "RemoteLogHashes"}
        state_obj = {
            "CaseId": cid,
            "Status": "Completed",
            "Pid": rep["Pid"],
            "ProcessStartUtc": rep["ProcessStartUtc"],
            "ExitCode": rep["ExitCode"],
            "TimedOut": rep["TimedOut"],
            "Unconfirmed": rep["Unconfirmed"],
            "LogStem": rep["LogStem"],
        }
        files_by_case[cid] = {
            "stdout.log": rep["Stdout"].encode("utf-8"),
            "stderr.log": rep["Stderr"].encode("utf-8"),
            "report.json": json.dumps(rep_clean).encode("utf-8"),
            "state.json": json.dumps(state_obj).encode("utf-8"),
        }
        rep["RemoteLogHashes"] = {
            ext: hashlib.sha256(data).hexdigest()
            for ext, data in files_by_case[cid].items()
        }
        return suite.CommandResult(0, "REPORT_JSON=" + json.dumps(rep), "")

    def mock_scp(remote_glob: str, local_dir: Path, timeout: int) -> suite.CommandResult:
        local_dir.mkdir(parents=True, exist_ok=True)
        for cid, ext_map in files_by_case.items():
            prefix = f"{run_id}-{suite.safe_case_name(cid)}"
            for ext, data in ext_map.items():
                (local_dir / f"{prefix}.{ext}").write_bytes(data)
        return suite.CommandResult(0, "", "")

    return calls, files_by_case, mock_ssh, mock_scp


class RunHip3dSuiteTests(unittest.TestCase):
    def test_01_all_9_cases_pass_and_collect_36_logs(self) -> None:
        calls, _, mock_ssh, mock_scp = make_default_mock_runners("hip3d-test-run")
        with tempfile.TemporaryDirectory() as td:
            res = suite.run_suite(Path(td), run_id="hip3d-test-run", ssh_runner=mock_ssh, scp_runner=mock_scp)
            self.assertEqual(res["overall_status"], "PASS")
            self.assertTrue(res["gpu_cases_passed"])
            self.assertEqual(res["numerical_passed"], 6)
            self.assertEqual(res["non_numerical_passed"], 3)
            self.assertEqual(calls, ["AUDIT", *suite.CASES])
            self.assertEqual(res["collected_logs"]["collected_count"], 36)
            self.assertTrue(res["collected_logs"]["remote_hash_verified"])
            self.assertTrue(res["collected_logs"]["re_evaluation_passed"])
            sums = (Path(td) / "hip3d-test-run-logs" / "SHA256SUMS").read_text(encoding="utf-8")
            self.assertEqual(len(sums.strip().splitlines()), 36)

    def test_02_pre_audit_only_separated_from_suite_pass(self) -> None:
        calls, _, mock_ssh, mock_scp = make_default_mock_runners("hip3d-pre")
        with tempfile.TemporaryDirectory() as td:
            res = suite.run_suite(Path(td), run_id="hip3d-pre", ssh_runner=mock_ssh, scp_runner=mock_scp, pre_audit_only=True)
            self.assertEqual(res["overall_status"], "PRE_AUDIT_PASS")
            self.assertNotEqual(res["overall_status"], "PASS")
            self.assertFalse(res["gpu_cases_passed"])
            self.assertEqual(res["numerical_passed"], 0)
            self.assertEqual(res["non_numerical_passed"], 0)
            self.assertEqual(calls, ["AUDIT"])
            self.assertTrue(all(c["status"] == "NOT RUN" for c in res["cases"]))

    def test_03_catalog_rejections_empty_partial_dup_order_unknown(self) -> None:
        bad_catalogs = [
            [],
            suite.CASES[:5],
            suite.CASES + ["3"],
            ["3-X", "3"] + suite.CASES[2:],
            suite.CASES[:-1] + ["UNKNOWN"],
        ]
        with tempfile.TemporaryDirectory() as td:
            for i, cat in enumerate(bad_catalogs):
                with self.subTest(i=i), self.assertRaises(ValueError):
                    suite.run_suite(Path(td), cases=cat, run_id=f"hip3d-cat-{i}", ssh_runner=lambda *a: self.fail("SSH called"))

    def test_04_log_collection_failure_blocks_overall_pass(self) -> None:
        _, _, mock_ssh, _ = make_default_mock_runners("hip3d-nolog")
        with tempfile.TemporaryDirectory() as td:
            res = suite.run_suite(
                Path(td),
                run_id="hip3d-nolog",
                ssh_runner=mock_ssh,
                scp_runner=lambda *a: suite.CommandResult(1, "", "scp failed"),
            )
            self.assertEqual(res["overall_status"], "FAIL")
            self.assertIn("log collection", res["stop_reason"])

    def test_05_pin_incomplete_and_normal_dll_mixup_and_hash_mismatch(self) -> None:
        with patch.dict(suite.PINNED, source_commit=""), tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError, "pins are incomplete"):
                suite.run_suite(Path(td), ssh_runner=lambda *a: self.fail("SSH called"))

        bad_hashes = dict(suite.EXPECTED_ARTIFACTS_SHA256)
        bad_hashes["ggml-hip.dll"] = suite.PINNED["normal_hip_dll_sha256"]
        with self.assertRaisesRegex(ValueError, "normal build"):
            suite.validate_pre_audit_json(make_audit_json(Hashes=bad_hashes))

        bad_hashes2 = dict(suite.EXPECTED_ARTIFACTS_SHA256)
        bad_hashes2["ggml-base.dll"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "ggml-base.dll"):
            suite.validate_pre_audit_json(make_audit_json(Hashes=bad_hashes2))

        with self.assertRaisesRegex(ValueError, "fixtures.py"):
            suite.validate_pre_audit_json(make_audit_json(FixturesPySha256="0" * 64))
        with self.assertRaisesRegex(ValueError, "cases.inc"):
            suite.validate_pre_audit_json(make_audit_json(CasesIncSha256="0" * 64))

    def test_06_pass_line_missing_duplicate_contradictory_and_reference_format(self) -> None:
        base = make_audit_json()
        for bad_stdout in [
            "",
            f"PASS 3 reference SHA256 {'0'*64}\n",
            f"REFERENCE 3 SHA256 {suite.EXPECTED_REF_SHA256['3']}\n",
            f"PASS 3 reference SHA256 {suite.EXPECTED_REF_SHA256['3']}\nPASS 3 reference SHA256 {suite.EXPECTED_REF_SHA256['3']}\n",
            f"PASS 3 reference SHA256 {suite.EXPECTED_REF_SHA256['3']}\nPASS 4 reference SHA256 {suite.EXPECTED_REF_SHA256['4']}\n",
        ]:
            rep = make_case_report("3", Stdout=bad_stdout)
            res = suite.evaluate_report_dict("3", rep, base, run_id="hip3d-test-run")
            self.assertEqual(res["status"], "FAIL")

        rep_neg = make_case_report("N-FP3-META", Stdout=f"PASS N-FP3-META allocation-only\nPASS N-FP3-META reference SHA256 {'0'*64}\n")
        self.assertEqual(suite.evaluate_report_dict("N-FP3-META", rep_neg, base, run_id="hip3d-test-run")["status"], "FAIL")

    def test_07_route_and_reject_markers_missing_dup_contradictory_and_fields(self) -> None:
        base = make_audit_json()
        for cid in suite.NUMERICAL_CASES:
            good_err = make_route_stderr(cid)
            for bad_err in ["", good_err + good_err, good_err + "FP3_REJECT 3 kind=metadata\n"]:
                res = suite.evaluate_report_dict(cid, make_case_report(cid, Stderr=bad_err), base, run_id="hip3d-test-run")
                self.assertEqual(res["status"], "FAIL")

        for cid, exp in suite.EXPECTED_ROUTE.items():
            good_err = make_route_stderr(cid)
            for k, v in exp.items():
                bad_val = "WRONG" if isinstance(v, str) else v + 1
                bad_err = good_err.replace(f"{k}={v}", f"{k}={bad_val}")
                with self.subTest(cid=cid, key=k):
                    res = suite.evaluate_report_dict(cid, make_case_report(cid, Stderr=bad_err), base, run_id="hip3d-test-run")
                    self.assertEqual(res["status"], "FAIL")

        res_neg = suite.evaluate_report_dict(
            "S-FP3-PIN-REJECT",
            make_case_report("S-FP3-PIN-REJECT", Stderr=make_route_stderr("S-FP3-PIN-REJECT") + make_route_stderr("3")),
            base,
            run_id="hip3d-test-run",
        )
        self.assertEqual(res_neg["status"], "FAIL")

    def test_08_unintended_cpu_fallback_rejected_vs_intended_allocation_only(self) -> None:
        base = make_audit_json()
        rep_fb = make_case_report("4", Stdout=f"fallback to CPU\nPASS 4 reference SHA256 {suite.EXPECTED_REF_SHA256['4']}\n")
        self.assertEqual(suite.evaluate_report_dict("4", rep_fb, base, run_id="hip3d-test-run")["status"], "FAIL")

        rep_pin = make_case_report("S-FP3-PIN-REJECT")
        res_pin = suite.evaluate_report_dict("S-FP3-PIN-REJECT", rep_pin, base, run_id="hip3d-test-run")
        self.assertEqual(res_pin["status"], "PASS")
        self.assertEqual(res_pin["kind"], "non_numerical")

    def test_09_exit_code_timeout_ssh_exception_and_safety_gates(self) -> None:
        base = make_audit_json()
        bad_reports = [
            make_case_report("3", ExitCode=1),
            make_case_report("3", ExitCode=None),
            make_case_report("3", TimedOut=True, ElapsedSeconds=60.1),
            make_case_report("3", Unconfirmed=True),
            make_case_report("3", Post={"Mem": {"PhysAvailGiB": 15.9, "CommitGiB": 8.95, "CommitLimGiB": 127.6}}),
            make_case_report("3", Post={"Mem": {"PhysAvailGiB": 25.0, "CommitGiB": 13.5, "CommitLimGiB": 127.6}, "CommitDeltaGiB": 4.6}),
            make_case_report("3", Post={"Wddm": {"DedicatedGiB": 4.5, "SharedGiB": 0.06}, "DedicatedDeltaGiB": 4.08}),
            make_case_report("3", Post={"SysErrors": [{"Id": 141}]}),
            make_case_report("3", Post={"PMode": "Balanced"}),
            make_case_report("3", Post={"ResidualCount": 1}),
        ]
        for i, rep in enumerate(bad_reports):
            with self.subTest(i=i):
                self.assertEqual(suite.evaluate_report_dict("3", rep, base, run_id="hip3d-test-run")["status"], "FAIL")

        calls = []

        def failing_ssh(ps_script: str, remote_cmd: str, timeout: int) -> suite.CommandResult:
            if "AUDIT_JSON=" in ps_script:
                calls.append("AUDIT")
                return suite.CommandResult(0, "AUDIT_JSON=" + json.dumps(base), "")
            cid = re.search(r"\$caseId = '([^']+)'", ps_script).group(1)
            calls.append(cid)
            if cid == "3-X":
                raise TimeoutError("SSH connection dropped")
            return suite.CommandResult(0, "REPORT_JSON=" + json.dumps(make_case_report(cid, run_id="hip3d-stop")), "")

        with tempfile.TemporaryDirectory() as td:
            res = suite.run_suite(Path(td), run_id="hip3d-stop", ssh_runner=failing_ssh)
            self.assertEqual(res["overall_status"], "FAIL")
            self.assertEqual(calls, ["AUDIT", "3", "3-X"])
            self.assertEqual(res["cases"][0]["status"], "PASS")
            self.assertEqual(res["cases"][1]["status"], "FAIL")
            self.assertTrue(all(c["status"] == "NOT RUN" for c in res["cases"][2:]))

    def test_10_collected_log_missing_extra_hash_mismatch_and_reeval_fail(self) -> None:
        base = make_audit_json()
        _, files, mock_ssh, _ = make_default_mock_runners("hip3d-miss")

        def scp_missing(remote_glob: str, local_dir: Path, timeout: int) -> suite.CommandResult:
            local_dir.mkdir(parents=True, exist_ok=True)
            for cid, ext_map in files.items():
                prefix = f"hip3d-miss-{suite.safe_case_name(cid)}"
                for ext, data in ext_map.items():
                    if cid == "4" and ext == "state.json":
                        continue
                    (local_dir / f"{prefix}.{ext}").write_bytes(data)
            return suite.CommandResult(0, "", "")

        with tempfile.TemporaryDirectory() as td:
            res = suite.run_suite(Path(td), run_id="hip3d-miss", ssh_runner=mock_ssh, scp_runner=scp_missing)
            self.assertEqual(res["overall_status"], "FAIL")
            self.assertIn("Missing collected log file", res["stop_reason"])

        _, files2, mock_ssh2, _ = make_default_mock_runners("hip3d-extra")

        def scp_extra(remote_glob: str, local_dir: Path, timeout: int) -> suite.CommandResult:
            local_dir.mkdir(parents=True, exist_ok=True)
            for cid, ext_map in files2.items():
                prefix = f"hip3d-extra-{suite.safe_case_name(cid)}"
                for ext, data in ext_map.items():
                    (local_dir / f"{prefix}.{ext}").write_bytes(data)
            (local_dir / "unexpected.txt").write_text("extra", encoding="utf-8")
            return suite.CommandResult(0, "", "")

        with tempfile.TemporaryDirectory() as td:
            res = suite.run_suite(Path(td), run_id="hip3d-extra", ssh_runner=mock_ssh2, scp_runner=scp_extra)
            self.assertEqual(res["overall_status"], "FAIL")
            self.assertIn("Unexpected file set", res["stop_reason"])

        _, files3, mock_ssh3, _ = make_default_mock_runners("hip3d-tamper")

        def scp_tamper(remote_glob: str, local_dir: Path, timeout: int) -> suite.CommandResult:
            local_dir.mkdir(parents=True, exist_ok=True)
            for cid, ext_map in files3.items():
                prefix = f"hip3d-tamper-{suite.safe_case_name(cid)}"
                for ext, data in ext_map.items():
                    if cid == "3" and ext == "stdout.log":
                        data = data + b" "
                    (local_dir / f"{prefix}.{ext}").write_bytes(data)
            return suite.CommandResult(0, "", "")

        with tempfile.TemporaryDirectory() as td:
            res = suite.run_suite(Path(td), run_id="hip3d-tamper", ssh_runner=mock_ssh3, scp_runner=scp_tamper)
            self.assertEqual(res["overall_status"], "FAIL")
            self.assertIn("Remote vs collected SHA-256 mismatch", res["stop_reason"])

        rep_bad = make_case_report("3", run_id="hip3d-reeval")
        rep_bad_clean = {k: v for k, v in rep_bad.items() if k != "RemoteLogHashes"}
        rep_bad_clean["Post"]["ResidualCount"] = 1
        bad_bytes = json.dumps(rep_bad_clean).encode("utf-8")
        case_rec = {
            "case_id": "3", "status": "PASS", "pid": rep_bad["Pid"],
            "process_start_utc": rep_bad["ProcessStartUtc"],
            "remote_log_hashes": {
                "stdout.log": hashlib.sha256(rep_bad["Stdout"].encode("utf-8")).hexdigest(),
                "stderr.log": hashlib.sha256(rep_bad["Stderr"].encode("utf-8")).hexdigest(),
                "report.json": hashlib.sha256(bad_bytes).hexdigest(),
                "state.json": hashlib.sha256(json.dumps({
                    "CaseId": "3", "Status": "Completed", "Pid": rep_bad["Pid"],
                    "ProcessStartUtc": rep_bad["ProcessStartUtc"], "ExitCode": 0,
                    "TimedOut": False, "Unconfirmed": False, "LogStem": rep_bad["LogStem"],
                }).encode("utf-8")).hexdigest(),
            },
        }

        def scp_reeval(remote_glob: str, local_dir: Path, timeout: int) -> suite.CommandResult:
            local_dir.mkdir(parents=True, exist_ok=True)
            prefix = "hip3d-reeval-3"
            (local_dir / f"{prefix}.stdout.log").write_bytes(rep_bad["Stdout"].encode("utf-8"))
            (local_dir / f"{prefix}.stderr.log").write_bytes(rep_bad["Stderr"].encode("utf-8"))
            (local_dir / f"{prefix}.report.json").write_bytes(bad_bytes)
            (local_dir / f"{prefix}.state.json").write_bytes(json.dumps({
                "CaseId": "3", "Status": "Completed", "Pid": rep_bad["Pid"],
                "ProcessStartUtc": rep_bad["ProcessStartUtc"], "ExitCode": 0,
                "TimedOut": False, "Unconfirmed": False, "LogStem": rep_bad["LogStem"],
            }).encode("utf-8"))
            return suite.CommandResult(0, "", "")

        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(RuntimeError, "re-evaluation failed"):
                suite.collect_logs("hip3d-reeval", Path(td) / "logs", ["3"], [case_rec], base, scp_runner=scp_reeval)

    def test_11_ps_transport_and_no_reserved_input_var(self) -> None:
        remote_cmd = suite.build_remote_ssh_command()
        self.assertLess(len(remote_cmd), 600)
        scripts = [
            suite.build_pre_audit_ps(),
            suite.build_case_ps("3", "hip3d-run1", 70275, 45136, make_audit_json()),
        ]
        for sc in scripts:
            self.assertIsNone(re.search(r"(?i)\$input\b", sc))

    def test_12_ps_hash_verification_precedes_exe_dll_usage_and_python_pinned(self) -> None:
        ps = suite.build_pre_audit_ps()
        hash_check_pos = ps.index("foreach ($k in $expectedHashes.Keys)")
        for target_call in (
            "Test-Evox2RuntimeArtifacts",
            "dumpbin.exe /nologo /exports",
            "llama-cli.exe') --list-devices",
            "fixtures.py reference --codec",
        ):
            self.assertLess(hash_check_pos, ps.index(target_call))

        self.assertIn(r"C:\Python314\python.exe", ps)
        self.assertNotIn("TheRock\\build\\.venv", ps)
        self.assertNotIn("Get-Command python.exe", ps)

    def test_13_gpu_env_and_device_visibility_rejections(self) -> None:
        base = make_audit_json()
        bad_envs = [
            {"GGML_CUDA_ENABLE_UNIFIED_MEMORY": "1"},
            {"GGML_CUDA_ENABLE_UNIFIED_MEMORY": "ON"},
            {"GGML_CUDA_NO_PINNED": "1"},
            {"GGML_CUDA_NO_PINNED": "TRUE"},
            {"HIP_VISIBLE_DEVICES": "1"},
            {"ROCR_VISIBLE_DEVICES": "-1"},
            {"CUDA_VISIBLE_DEVICES": "0,1"},
            {"HSA_OVERRIDE_GFX_VERSION": "11.0.0"},
        ]
        for bad in bad_envs:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    suite.validate_pre_audit_json(make_audit_json(GpuEnv=make_gpu_env(**bad)))
                res = suite.evaluate_report_dict("3", make_case_report("3", GpuEnv=make_gpu_env(**bad)), base, run_id="hip3d-test-run")
                self.assertEqual(res["status"], "FAIL")

        for bad_devs in [
            [],
            ["Vulkan0: AMD Radeon(TM) 8060S Graphics"],
            ["ROCm0: AMD Radeon(TM) 8060S Graphics", "Vulkan0: AMD Radeon(TM) 8060S Graphics"],
        ]:
            with self.subTest(bad_devs=bad_devs), self.assertRaisesRegex(ValueError, "EnumeratedDevices"):
                suite.validate_pre_audit_json(make_audit_json(EnumeratedDevices=bad_devs))

    def test_14_python_pin_case_hash_and_product_sha_rejections(self) -> None:
        base = make_audit_json()
        for bad_py in [
            {"PythonExe": r"C:\TheRock\build\.venv\Scripts\python.exe"},
            {"PythonExe": ""},
            {"PythonSha256": "xyz"},
            {"PythonSysExecutable": r"C:\Other\python.exe"},
        ]:
            with self.subTest(bad_py=bad_py), self.assertRaises(ValueError):
                suite.validate_pre_audit_json(make_audit_json(**bad_py))

        bad_audit = make_audit_json()
        del bad_audit["PythonBasePrefix"]
        with self.assertRaisesRegex(ValueError, "PythonBasePrefix"):
            suite.validate_pre_audit_json(bad_audit)

        # Case-level Python SHA mismatch rejected in evaluate_report_dict & build_case_ps
        res_py = suite.evaluate_report_dict("3", make_case_report("3", PythonSha256="2" * 64), base, run_id="hip3d-test-run")
        self.assertEqual(res_py["status"], "FAIL")
        case_ps = suite.build_case_ps("3", "hip3d-test-run", 70275, 45136, base)
        self.assertIn("$actualPySha -ne $expectedPySha", case_ps)

        # Product SHA mismatch rejected
        with self.assertRaisesRegex(ValueError, "product SHA mismatch"):
            suite.validate_pre_audit_json(make_audit_json(RemoteProduct="0" * 40))

    def test_15_handoff_json_hash_and_content_mismatch_rejected(self) -> None:
        orig_bytes = suite.DEFAULT_HANDOFF_JSON_PATH.read_bytes()
        with tempfile.TemporaryDirectory() as td:
            bad_file = Path(td) / "handoff.json"
            bad_data = json.loads(orig_bytes.decode("utf-8"))
            bad_data["source_commit"] = "0" * 40
            tampered = json.dumps(bad_data).encode("utf-8")
            bad_file.write_bytes(tampered)

            # Hash mismatch rejected
            with self.assertRaisesRegex(ValueError, "Handoff JSON SHA-256 mismatch"):
                suite.verify_pinned_configuration(handoff_path=bad_file)

            # Even if hash matches, embedded pin disagreement is rejected
            tampered_sha = hashlib.sha256(tampered).hexdigest()
            with patch.dict(suite.PINNED, handoff_json_sha256=tampered_sha):
                with self.assertRaisesRegex(ValueError, "Handoff JSON top-level pins disagree"):
                    suite.verify_pinned_configuration(handoff_path=bad_file)

    def test_16_ps_no_unbraced_colon_variable_refs(self) -> None:
        pre_ps = suite.build_pre_audit_ps()
        case_ps = suite.build_case_ps("3", "hip3d-run1", 70275, 45136, make_audit_json())

        self.assertIn("${k}:", pre_ps)
        self.assertIn("${i}:", pre_ps)
        self.assertIn("${caseId}:", case_ps)

        colon_var_re = re.compile(r"\$(?!env:|script:|global:|local:|private:|using:)([A-Za-z_][A-Za-z0-9_]*):")
        for name, sc in (("pre_audit", pre_ps), ("case", case_ps)):
            matches = colon_var_re.findall(sc)
            self.assertEqual(matches, [], f"Unbraced colon variable ref in {name}: {matches}")

        # Verify detector catches unbraced colon variable refs like $foo:
        self.assertEqual(colon_var_re.findall('throw "error for $foo: $bar"'), ["foo"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
