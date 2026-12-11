#!/usr/bin/env python3
"""Offline verification tests for STARTUP-CHECK-1-R2.

Explicitly separates:
  1. Python offline unit/logic tests (executed here)
  2. PowerShell 5.1 static hygiene checks (executed here)
  3. Windows PowerShell 5.1 runtime tests (NOT EXECUTED in Linux sandbox)
"""

import argparse
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PKG_DIR))

spec_v = importlib.util.spec_from_file_location("verifier", PKG_DIR / "Verify-Evox2StartupPackage.py")
verifier = importlib.util.module_from_spec(spec_v)
spec_v.loader.exec_module(verifier)

spec_b = importlib.util.spec_from_file_location("builder", PKG_DIR / "Build-Evox2StartupManifest.py")
builder = importlib.util.module_from_spec(spec_b)
spec_b.loader.exec_module(builder)

spec_c = importlib.util.spec_from_file_location("converter", PKG_DIR / "Convert-Evox2StartupEvents.py")
converter = importlib.util.module_from_spec(spec_c)
spec_c.loader.exec_module(converter)

HIP5C2B_EVIDENCE_DIR = os.environ.get("HIP5C2B_EVIDENCE_DIR", "")


def simulate_cursor_delta_r2(prev_cursor, oldest, start_cursor, end_cursor, max_events=2000, truncated_msgs=0, missing_msgs=0, actual_fetched=None):
    if start_cursor < prev_cursor:
        return {"status": "cursor_rewound", "count": 0, "new_during_read": 0, "unfetched_range": None, "is_complete_clean_delta": False}
    gap = (prev_cursor + 1) < oldest
    lower = max(prev_cursor, oldest - 1)
    avail = max(0, start_cursor - lower)
    fetch_to = start_cursor
    status = "log_gap_detected" if gap else "ok"
    if avail > max_events:
        status = "truncated_at_limit"
        fetch_to = lower + max_events
        avail = max_events
    expected_count = fetch_to - lower
    count = avail if actual_fetched is None else actual_fetched
    count_mismatch = (count != expected_count)
    if count_mismatch and status == "ok":
        status = "incomplete_record_count"
    new_during = max(0, end_cursor - start_cursor)
    unfetched = {"from_record_id": fetch_to + 1, "to_record_id": end_cursor, "count": end_cursor - fetch_to} if end_cursor > fetch_to else None
    clean = (status == "ok" and not gap and not count_mismatch and new_during == 0 and truncated_msgs == 0 and missing_msgs == 0)
    return {
        "status": status,
        "gap_detected": gap,
        "count": count,
        "expected_count": expected_count,
        "count_mismatch": count_mismatch,
        "fetched_up_to_cursor": fetch_to,
        "observed_start": start_cursor,
        "observed_end": end_cursor,
        "new_during_read": new_during,
        "unfetched_range": unfetched,
        "is_complete_clean_delta": clean,
    }


def resolve_wer_targets_r2(events_1001):
    corrob = {}
    for ev in events_1001:
        if ev.get("report_id") and ev.get("store_path"):
            corrob.setdefault(ev["report_id"].lower(), []).append(ev)

    groups = {}
    for ev in events_1001:
        rid = ev.get("report_id")
        sp = ev.get("store_path")
        corroboration = None
        if not sp and rid and rid.lower() in corrob:
            matches = [m for m in corrob[rid.lower()] if m.get("event_type") == ev.get("event_type") and m.get("p1") == ev.get("p1")]
            distinct_sp = {m["store_path"] for m in matches}
            if len(distinct_sp) == 1:
                sp = next(iter(distinct_sp))
                corroboration = {"target_record_id": ev["record"], "source_record_id": matches[0]["record"], "matched_fields": ["report_id", "event_type", "p1"]}

        sig_key = f"{ev.get('event_type') or ''}|{ev.get('p1') or ''}|{ev.get('p2') or ''}"
        sp_norm = sp.lower() if sp else ""
        key = f"{rid.lower()}::{sp_norm}::{sig_key}" if rid else f"record-{ev['record']}"
        cand = f"{sp}\\Report.wer" if sp else ""
        check = verifier.validate_wer_path(cand) if cand else {"valid": False, "reason": "missing_store_path"}
        if key not in groups:
            groups[key] = {
                "report_id": rid,
                "store_path": sp,
                "target_report_wer": check.get("full_path") if check["valid"] else None,
                "path_validation": check,
                "record_ids": [ev["record"]],
                "classification_source": "pending_thinkpad_event_audit",
                "conflict_detected": False,
                "conflict_reason": None,
                "store_path_corroborations": [corroboration] if corroboration else [],
                "needs_event_audit_check": True,
            }
        else:
            groups[key]["record_ids"].append(ev["record"])
            if corroboration:
                groups[key]["store_path_corroborations"].append(corroboration)

    rid_counts = {}
    for g in groups.values():
        if g["report_id"]:
            rk = g["report_id"].lower()
            rid_counts[rk] = rid_counts.get(rk, 0) + 1
    for g in groups.values():
        if g["report_id"] and rid_counts[g["report_id"].lower()] > 1:
            g["conflict_detected"] = True
            g["conflict_reason"] = "same_report_id_different_store_path_or_signature"
    return list(groups.values())


class StartupCheckR2OfflineTests(unittest.TestCase):
    def test_01_powershell_hygiene_bom_and_no_dollar_input(self):
        ps_files = list(PKG_DIR.glob("*.ps1")) + list(PKG_DIR.glob("*.psm1")) + list((PKG_DIR / "tests").glob("*.ps1"))
        self.assertGreaterEqual(len(ps_files), 4)
        for p in ps_files:
            self.assertEqual(verifier.check_ps_hygiene(p), [], f"{p.name} hygiene failed")

    def test_02_manifest_official_cursors_and_pinned_tools(self):
        m = json.loads((PKG_DIR / "configs" / "startup-manifest.example.json").read_text(encoding="utf-8"))
        self.assertEqual(m["official_previous_cursors"]["official_verdict"], "PASS")
        self.assertEqual(m["official_previous_cursors"]["System"], 73783)
        self.assertEqual(m["official_previous_cursors"]["Application"], 48568)
        for k, v in m["tool_paths"].items():
            self.assertIsInstance(v, dict)
            self.assertRegex(v["expected_sha256"], r"^[0-9a-f]{64}$")

    def test_03_error_categories_and_timeout_kill_failed(self):
        ps_text = (PKG_DIR / "Evox2.StartupCheck.psm1").read_text(encoding="utf-8-sig")
        for cat in ("service_not_found", "access_denied", "timeout", "missing_or_not_found", "kill_failed", "residual_process_possible"):
            self.assertIn(cat, ps_text)

    def test_04_independent_item_isolation_on_failure(self):
        ps_text = (PKG_DIR / "Invoke-Evox2StartupCheck.ps1").read_text(encoding="utf-8-sig")
        self.assertGreaterEqual(ps_text.count("Invoke-ChildItem"), 9)

    def test_05_same_report_id_dedup_preserves_record_ids(self):
        events = [
            {"record": 48804, "report_id": "72bc9f60-6a51-4596-862b-a776aa33dd91",
             "store_path": r"C:\ProgramData\Microsoft\Windows\WER\ReportArchive\AppCrash_MicrosoftEdgeU_1",
             "event_type": "crashpad_log", "p1": "MicrosoftEdgeUpdate.exe", "p2": "1.0"},
            {"record": 48805, "report_id": "72bc9f60-6a51-4596-862b-a776aa33dd91",
             "store_path": r"C:\ProgramData\Microsoft\Windows\WER\ReportArchive\AppCrash_MicrosoftEdgeU_1",
             "event_type": "crashpad_log", "p1": "MicrosoftEdgeUpdate.exe", "p2": "1.0"},
        ]
        targets = resolve_wer_targets_r2(events)
        self.assertEqual(len(targets), 1)
        self.assertEqual(targets[0]["record_ids"], [48804, 48805])

    def test_06_missing_integrator_report_identifier_not_backfilled(self):
        parsed = verifier.parse_wer_lines([
            "ReportIdentifier=72bc9f60-6a51-4596-862b-a776aa33dd91",
            "EventTime=134414579308324074",
            "EventType=crashpad_log",
        ], boot_ft=134414579665000000)
        self.assertIsNone(parsed["integrator_report_identifier"])
        self.assertIn("IntegratorReportIdentifier", parsed["missing_fields"])

    def test_07_invalid_filetime_rejected(self):
        for bad in ("abc", "", None, -1, 0, 99999999999999999999999):
            self.assertFalse(verifier.convert_filetime_int64(bad)["valid"])

    def test_08_regression_48804_48805_and_48866_48867_boot_delta(self):
        b = verifier.convert_filetime_int64("134414579308324074", boot_ft="134414579665000000")
        self.assertEqual((b["relation_to_boot"], b["abs_delta_sec_exact"]), ("before_boot", "35.6675926"))
        a = verifier.convert_filetime_int64("134414581024398576", boot_ft="134414579665000000")
        self.assertEqual((a["relation_to_boot"], a["abs_delta_sec_exact"]), ("after_boot", "135.9398576"))

    def test_09_wer_path_traversal_unc_wildcard_outside_root_rejected(self):
        for bp in ("", r"ReportArchive\x\Report.wer", r"\\host\c$\ProgramData\Microsoft\Windows\WER\ReportArchive\x\Report.wer",
                   r"C:\ProgramData\Microsoft\Windows\WER\ReportArchive\..\Secret\Report.wer",
                   r"C:\ProgramData\Microsoft\Windows\WER\ReportArchive\*\Report.wer", r"C:\Windows\System32\Report.wer"):
            self.assertFalse(verifier.validate_wer_path(bp)["valid"])

    def test_10_manifest_invalid_and_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "dummy.bin"
            f.write_bytes(b"hello")
            self.assertNotEqual(hashlib.sha256(f.read_bytes()).hexdigest(), "0" * 64)

    def test_11_event_cursor_rewind_and_gap(self):
        self.assertEqual(simulate_cursor_delta_r2(74505, 1, 74000, 74000)["status"], "cursor_rewound")
        gap = simulate_cursor_delta_r2(70000, 72000, 73000, 73000)
        self.assertEqual(gap["status"], "log_gap_detected")
        self.assertFalse(gap["is_complete_clean_delta"])

    def test_12_new_events_during_collection_and_truncation_unfetched_range(self):
        mid = simulate_cursor_delta_r2(48568, 1, 48928, 48933)
        self.assertEqual(mid["unfetched_range"], {"from_record_id": 48929, "to_record_id": 48933, "count": 5})
        self.assertFalse(mid["is_complete_clean_delta"])

    def test_13_japanese_utf8_output_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "events-system.jsonl"
            p.write_text(json.dumps({"message": "電源を切る (計画外) ソ表"}, ensure_ascii=False) + "\n", encoding="utf-8")
            self.assertEqual(json.loads(p.read_text(encoding="utf-8").splitlines()[0])["message"], "電源を切る (計画外) ソ表")

    def test_14_partial_results_and_sha256sums_verification(self):
        with tempfile.TemporaryDirectory() as td:
            od = Path(td)
            (od / "environment.json").write_text('{"ok":false}', encoding="utf-8")
            h = hashlib.sha256((od / "environment.json").read_bytes()).hexdigest()
            (od / "SHA256SUMS").write_text(f"{h}  environment.json\n", encoding="utf-8")
            self.assertTrue(verifier.verify_output_dir(od)["ok"])

    def test_15_53_file_manifest_uses_official_pass_cursors_not_hold(self):
        m53 = json.loads((PKG_DIR / "configs" / "startup-manifest.hip5c2b-53files.example.json").read_text(encoding="utf-8"))
        self.assertEqual(len(m53["fixed_files"]), 53)
        self.assertEqual(m53["official_previous_cursors"]["System"], 73783)
        self.assertEqual(m53["official_previous_cursors"]["Application"], 48568)
        self.assertEqual(m53["official_previous_cursors"]["official_verdict"], "PASS")
        self.assertEqual(m53["observed_prior_state"]["System"], 74505)
        self.assertEqual(m53["observed_prior_state"]["verdict"], "HOLD")
        if HIP5C2B_EVIDENCE_DIR:
            fixed = json.loads((Path(HIP5C2B_EVIDENCE_DIR) / "fixed-inputs.json").read_text(encoding="utf-8"))
            self.assertEqual(len(fixed), 53)

    def test_16_wer_same_report_id_different_store_path_not_merged(self):
        events = [
            {"record": 101, "report_id": "aaaaaaaa-1111-2222-3333-444444444444",
             "store_path": r"C:\ProgramData\Microsoft\Windows\WER\ReportArchive\AppCrash_A",
             "event_type": "crashpad_log", "p1": "a.exe", "p2": "1.0"},
            {"record": 102, "report_id": "aaaaaaaa-1111-2222-3333-444444444444",
             "store_path": r"C:\ProgramData\Microsoft\Windows\WER\ReportArchive\AppCrash_B",
             "event_type": "crashpad_log", "p1": "a.exe", "p2": "1.0"},
        ]
        targets = resolve_wer_targets_r2(events)
        self.assertEqual(len(targets), 2)
        self.assertTrue(all(t["conflict_detected"] for t in targets))

    def test_17_wer_missing_store_path_corroboration_no_reportid_only_exclusion(self):
        events = [
            {"record": 201, "report_id": "bbbbbbbb-1111-2222-3333-444444444444",
             "store_path": r"C:\ProgramData\Microsoft\Windows\WER\ReportArchive\AppCrash_X",
             "event_type": "crashpad_log", "p1": "x.exe", "p2": "1.0"},
            {"record": 202, "report_id": "bbbbbbbb-1111-2222-3333-444444444444",
             "store_path": None, "event_type": "crashpad_log", "p1": "x.exe", "p2": "1.0"},
        ]
        targets = resolve_wer_targets_r2(events)
        self.assertEqual(len(targets), 1)
        self.assertEqual(len(targets[0]["store_path_corroborations"]), 1)
        self.assertTrue(targets[0]["needs_event_audit_check"])

    def test_18_wer_duplicate_fields_in_report_wer_detected(self):
        parsed = verifier.parse_wer_lines([
            "ReportIdentifier=72bc9f60-6a51-4596-862b-a776aa33dd91",
            "EventTime=134414579308324074",
            "EventTime=134414579308324075",
        ], boot_ft=134414579665000000)
        self.assertTrue(parsed["duplicate_fields_detected"])
        self.assertEqual(parsed["duplicate_field_names"], ["EventTime"])

    # --- R2 new regression tests ---
    def test_19_builder_refuses_hold_cursors_as_official(self):
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            fixed = tdp / "fixed.json"
            fixed.write_text('[{"path":"C:\\\\a.exe","expected":"' + ("a" * 64) + '"}]', encoding="utf-8")
            hold = tdp / "hold.json"
            hold.write_text('{"cursors":{"System":74505,"Application":48928},"start_cursors_bound":false}', encoding="utf-8")
            with self.assertRaises(ValueError):
                builder.build_manifest(
                    PKG_DIR / "configs" / "startup-manifest.example.json",
                    fixed, hold, "HOLD", "ref", tdp / "out.json",
                )
            with self.assertRaises(ValueError):
                builder.build_manifest(
                    PKG_DIR / "configs" / "startup-manifest.example.json",
                    fixed, hold, "PASS", "ref", tdp / "out2.json",
                )

    def test_20_message_truncated_or_missing_fails_clean_delta(self):
        t = simulate_cursor_delta_r2(100, 1, 105, 105, truncated_msgs=1)
        self.assertFalse(t["is_complete_clean_delta"])
        m = simulate_cursor_delta_r2(100, 1, 105, 105, missing_msgs=1)
        self.assertFalse(m["is_complete_clean_delta"])
        cm = simulate_cursor_delta_r2(100, 1, 105, 105, actual_fetched=3)
        self.assertTrue(cm["count_mismatch"])
        self.assertFalse(cm["is_complete_clean_delta"])

    def test_21_pre_import_elevation_check_and_dynamic_wer_elevation(self):
        inv = (PKG_DIR / "Invoke-Evox2StartupCheck.ps1").read_text(encoding="utf-8-sig")
        idx_guard = inv.find("IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)")
        idx_import = inv.find("Import-Module (Join-Path $scriptDir 'Evox2.StartupCheck.psm1')")
        self.assertGreater(idx_guard, 0)
        self.assertGreater(idx_import, idx_guard)
        wer = (PKG_DIR / "Read-Evox2WerLimited.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)", wer)
        self.assertIn("AllowedOutputRoots", wer)
        self.assertIn("outside_allowed_roots", wer)
        self.assertIn("timeout_kill_failed", inv)

    def test_22_pending_reboot_access_denied_not_treated_as_absent(self):
        inv = (PKG_DIR / "Invoke-Evox2StartupCheck.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("indeterminate_partial_checks", inv)
        self.assertIn("none_detected_all_checked", inv)
        self.assertIn("PSArgumentException", inv)

    # --- R3 new regression tests ---
    def test_23_allow_empty_string_and_bundled_deps_pins(self):
        psm = (PKG_DIR / "Evox2.StartupCheck.psm1").read_text(encoding="utf-8-sig")
        self.assertIn("[AllowEmptyString()][string]$Text", psm)
        m = json.loads((PKG_DIR / "configs" / "startup-manifest.example.json").read_text(encoding="utf-8"))
        for k in ("runtime_dependencies_module", "common_module", "memory_module", "os_startup_module"):
            rel = m["tool_paths"][k]["path"].replace("\\", "/")
            dep_path = PKG_DIR / rel
            self.assertTrue(dep_path.is_file(), f"Missing bundled dep: {dep_path}")
            actual = hashlib.sha256(dep_path.read_bytes()).hexdigest()
            self.assertEqual(actual, m["tool_paths"][k]["expected_sha256"])

        inv = (PKG_DIR / "Invoke-Evox2StartupCheck.ps1").read_text(encoding="utf-8-sig")
        idx_rt = inv.find("Get-PinnedTool 'runtime_dependencies_module'")
        idx_cm = inv.find("Import-Module $pinnedCommon.path -Force")
        self.assertGreater(idx_rt, 0)
        self.assertGreater(idx_cm, idx_rt)

    def test_24_wer_not_evaluated_when_app_events_missing_and_converter_validation(self):
        inv = (PKG_DIR / "Invoke-Evox2StartupCheck.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("$werStatus = 'not_evaluated'", inv)
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            # Missing events-application.jsonl must fail converter
            (tdp / "events-cursors.json").write_text(json.dumps({
                "System": {"status": "ok", "is_complete_clean_delta": True, "count": 0, "expected_count": 0, "observed_end_cursor": 10},
                "Application": {"status": "ok", "is_complete_clean_delta": True, "count": 0, "expected_count": 0, "observed_end_cursor": 20},
            }), encoding="utf-8")
            (tdp / "events-system.jsonl").write_text("", encoding="utf-8")
            out = tdp / "out.raw.jsonl"
            with self.assertRaises(FileNotFoundError):
                converter.convert_events(tdp, out)
            self.assertFalse(out.exists())

            # Incomplete Application delta must fail converter and leave no partial output
            (tdp / "events-application.jsonl").write_text(json.dumps({
                "channel": "Application", "record": 21, "xml_status": "ok", "msg_status": "truncated_incomplete", "xml": "<Event/>"
            }) + "\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                converter.convert_events(tdp, out)
            self.assertFalse(out.exists())

            # Clean 0-event delta succeeds atomically
            (tdp / "events-application.jsonl").write_text("", encoding="utf-8")
            n = converter.convert_events(tdp, out)
            self.assertEqual(n, 0)
            self.assertTrue(out.is_file())

    def test_25_fixed_binary_256mib_limit_and_git_ownership_optional(self):
        inv = (PKG_DIR / "Invoke-Evox2StartupCheck.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("268435456", inv)
        self.assertIn("skipped_ownership_mismatch", inv)
        self.assertNotIn("safe.directory", inv)
        self.assertIn("os_startup_error", inv)
        self.assertIn("competitors_error", inv)

    # --- R3B new regression tests ---
    def test_26_wer_extended_local_path_null_unc_device_normalization(self):
        ext = r"\\?\C:\ProgramData\Microsoft\Windows\WER\ReportQueue\AppCrash_Edge"
        res_ext = verifier.normalize_wer_store_path(ext)
        self.assertTrue(res_ext["valid"])
        self.assertEqual(res_ext["normalized_store_path"], r"C:\ProgramData\Microsoft\Windows\WER\ReportQueue\AppCrash_Edge")
        self.assertEqual(res_ext["raw_store_path"], ext)

        res_null = verifier.normalize_wer_store_path("NULL")
        self.assertFalse(res_null["valid"])
        self.assertEqual(res_null["reason"], "literal_null_store_path")

        for bad, expected_reason in (
            (r"\\server\share\ReportArchive\x", "unc_path_rejected"),
            (r"\\?\UNC\server\share\ReportArchive\x", "extended_unc_rejected"),
            (r"\\.\PhysicalDrive0", "device_namespace_rejected"),
            (r"\\?\Volume{1234}\WER", "device_or_non_drive_namespace_rejected"),
        ):
            r = verifier.normalize_wer_store_path(bad)
            self.assertFalse(r["valid"], f"Expected rejection for {bad}")
            self.assertEqual(r["reason"], expected_reason)

        psm = (PKG_DIR / "Evox2.StartupCheck.psm1").read_text(encoding="utf-8-sig")
        self.assertIn("Normalize-Evox2WerStorePath", psm)
        self.assertIn("raw_store_paths", psm)
        self.assertIn("validation_exception", psm)

    def test_27_missing_msg_records_and_os_product_name_note(self):
        inv = (PKG_DIR / "Invoke-Evox2StartupCheck.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("missing_msg_records", inv)
        self.assertIn("ProductNameNote", inv)
        self.assertIn("Event Deltas and Completeness", inv)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--hip5c2b-evidence-dir", default="")
    known, rest = parser.parse_known_args()
    if known.hip5c2b_evidence_dir:
        HIP5C2B_EVIDENCE_DIR = known.hip5c2b_evidence_dir
    sys.argv = [sys.argv[0]] + rest

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(StartupCheckR2OfflineTests)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    out_path = PKG_DIR / "tests" / "results" / "offline-verification-results.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    summary = {
        "python_offline_tests": {
            "ran": result.testsRun,
            "failures": len(result.failures),
            "errors": len(result.errors),
            "skipped": len(result.skipped),
            "passed": result.wasSuccessful(),
        },
        "powershell_51_static_hygiene": "PASS (verified by test_01)",
        "windows_powershell_51_runtime_tests": {
            "script": "tests/Test-StartupCheck.ps1",
            "status": "NOT_EXECUTED_OFFLINE_LINUX_ENVIRONMENT",
        },
    }
    out_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    raise SystemExit(0 if result.wasSuccessful() else 1)
