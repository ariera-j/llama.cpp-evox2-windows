#!/usr/bin/env python3
"""
EVO-X2 Admin Preflight Phase 1 A4 — Offline Static & Specification-Model Verifier (ThinkPad Linux).

IMPORTANT BOUNDARY:
  ThinkPad Linux does NOT have Windows PowerShell 5.1 / pwsh installed.
  This script NEVER claims to execute PowerShell production code.
  It strictly separates:
    - STATIC_ANALYSIS: direct inspection of actual .ps1 source files & test_registry.json consistency
    - SPEC_MODEL_CHECK: Python-side model verification (CP932 bytes, full-schema compressed JSON size)
    - PROTECTED_FILES: SHA-256 verification of protected baseline files in rules-main (8d37e0f)
    - ACTUAL_POWERSHELL_EXECUTION / WINDOWS_RUNTIME_VERIFICATION: NOT_EXECUTED (pending Windows PS 5.1)
"""
import hashlib
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
PS_MAIN = os.path.join(ROOT, "tools", "evox2", "admin-preflight", "Invoke-Evox2AdminPreflight.ps1")
PS_TEST = os.path.join(ROOT, "tools", "evox2", "admin-preflight", "tests", "Invoke-AdminPreflightOfflineTests.ps1")
PS_MUT = os.path.join(ROOT, "tools", "evox2", "admin-preflight", "tests", "Invoke-AdminPreflightMutationTests.ps1")
FIXTURE = os.path.join(ROOT, "tools", "evox2", "admin-preflight", "tests", "fixtures", "offline_scenarios.json")
REGISTRY = os.path.join(ROOT, "tools", "evox2", "admin-preflight", "tests", "fixtures", "test_registry.json")
RULES_MAIN = "/home/antigravity/workspaces/evox2-controller/rules-main"
A3_SV = os.path.join(ROOT, "inputs", "extracted", "EVENT-AUDIT-EFFICIENCY-PHASE1-A3-REVIEW-20261226", "SOURCE-VERIFICATION.tsv")

results = []

def rec(cid, category, passed, detail):
    status = "PASS" if passed else "FAIL"
    results.append((cid, category, status, detail))
    print(f"[{status}] {cid} ({category}): {detail}")

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def unescape_ps_dq(s):
    return s.replace("`$", "$").replace("`n", "\n").replace("`r", "\r").replace("`t", "\t")

def main():
    main_text = open(PS_MAIN, "r", encoding="utf-8-sig").read()
    test_text = open(PS_TEST, "r", encoding="utf-8-sig").read()
    mut_text = open(PS_MUT, "r", encoding="utf-8-sig").read()
    registry = json.load(open(REGISTRY, "r", encoding="utf-8"))
    reg_direct_ids = list(registry["direct_test_ids"])
    reg_mutations = list(registry["mutations"])

    # 1. UTF-8 BOM
    bom_ok = True
    bom_info = []
    for name, path in [("Invoke-Evox2AdminPreflight.ps1", PS_MAIN), ("Invoke-AdminPreflightOfflineTests.ps1", PS_TEST), ("Invoke-AdminPreflightMutationTests.ps1", PS_MUT)]:
        raw = open(path, "rb").read()
        hb = raw.startswith(b"\xef\xbb\xbf")
        bom_ok = bom_ok and hb
        bom_info.append(f"{name}={len(raw)}B,bom={hb}")
    rec("A4-ST-01", "STATIC_ANALYSIS", bom_ok, "; ".join(bom_info))

    # 2. Reserved $input & PS7 syntax & CommandLine/owner_account removal
    input_hits = [n for n, t in [("main", main_text), ("test", test_text), ("mut", mut_text)] if re.search(r"(?<![A-Za-z0-9_])\$input\b", t, re.IGNORECASE)]
    ps7_hits = [p for p, rx in [("null_coalesce", r"\?\?"), ("for_parallel", r"ForEach-Object\s+-Parallel")] if re.search(rx, main_text)]
    removed_hits = [t for t in ["IncludeCimCommandLine", "Get-CimInstance", "Convert-SanitizedCommandLine", "cim_cmdline", "owner_account"] if t in main_text]
    rec("A4-ST-02", "STATIC_ANALYSIS", not input_hits and not ps7_hits and not removed_hits, f"input={input_hits}, ps7={ps7_hits}, removed={removed_hits}")

    # 3. A3-FIND-01: Get-RecordField + OrderedDictionary/IDictionary handling in Read-TimeSyncState & Resolve-OverallStatus + PS51-STATUS-08
    has_find01 = (
        "function Get-RecordField" in main_text
        and "Get-RecordField -Record $recentEvents -Name 'time_service_35'" in main_text
        and "Get-RecordField -Record $tsObj -Name 'last_sync_older_than_boot'" in main_text
        and "Get-RecordField -Record $tsObj -Name 'event35_in_current_boot'" in main_text
        and "recent_events.PSObject.Properties" not in main_text
        and "time_sync.PSObject.Properties" not in main_text
        and "New-OrderedBaselineChecks" in test_text
        and "OrderedDictionary" in test_text
    )
    rec("A4-ST-03", "STATIC_ANALYSIS", has_find01, "A3-FIND-01 Get-RecordField IDictionary/PSObject handling + OrderedDictionary test coverage verified")

    # 4. A3-FIND-02: Strict 1-match verification for ALL 11 mutations + expected test ID validation
    mut_blocks = re.findall(
        r"id\s*=\s*'(MUT-\d+)';\s*target\s*=\s*'([^']+)';\s*expected\s*=\s*@\(([^)]+)\);\s*expected_matches\s*=\s*(\d+)\s*\n\s*find\s*=\s*\"([^\"]+)\"\s*\n\s*replace\s*=\s*\"([^\"]+)\"",
        mut_text,
    )
    anchor_issues = []
    mut_ids_found = []
    for mid, tgt, exp_raw, exp_cnt_s, find_raw, rep_raw in mut_blocks:
        mut_ids_found.append(mid)
        find_s = unescape_ps_dq(find_raw)
        rep_s = unescape_ps_dq(rep_raw)
        actual_cnt = main_text.count(find_s)
        if actual_cnt != 1 or int(exp_cnt_s) != 1:
            anchor_issues.append(f"{mid}:expected={exp_cnt_s},actual={actual_cnt}")
        if find_s == rep_s:
            anchor_issues.append(f"{mid}:identical_replace")
        exp_ids = re.findall(r"'([^']+)'", exp_raw)
        bad_exp = [e for e in exp_ids if e not in reg_direct_ids]
        if bad_exp:
            anchor_issues.append(f"{mid}:unknown_expected={bad_exp}")
    reg_mut_ids = [m["id"] for m in reg_mutations]
    rec("A4-ST-04", "STATIC_ANALYSIS", len(mut_blocks) == len(reg_mut_ids) and mut_ids_found == reg_mut_ids and not anchor_issues, f"mutations={len(mut_blocks)}/{len(reg_mut_ids)}, all_count_eq_1={not anchor_issues}, issues={anchor_issues}")

    # 5. A3-FIND-03: Mechanical enumeration of direct test IDs == test_registry.json (28 unique IDs)
    call_ids = re.findall(r"^\s*Add-TestResult\s+-Id\s+'([^']+)'", test_text, re.MULTILINE)
    unique_call_ids = []
    for cid in call_ids:
        if cid not in unique_call_ids:
            unique_call_ids.append(cid)
    missing_from_test = [i for i in reg_direct_ids if i not in unique_call_ids]
    extra_in_test = [i for i in unique_call_ids if i not in reg_direct_ids]
    has_registry_check = ("test_registry.json" in test_text and "test_registry.json" in mut_text and "TEST_SET_MISMATCH" in test_text)
    rec("A4-ST-05", "STATIC_ANALYSIS", unique_call_ids == reg_direct_ids and len(unique_call_ids) == 28 and not missing_from_test and not extra_in_test and has_registry_check, f"direct_call_sites={len(call_ids)}, unique_ids={len(unique_call_ids)}, registry_match={unique_call_ids == reg_direct_ids}")

    # 6. A3-FIND-04: Leap no-macron regex + TryAssignProcessToJobObject C# wrapper
    has_find04 = (
        "(?:うるう|閏)インジケーター?" in main_text
        and "TryAssignProcessToJobObject(IntPtr hJob, IntPtr hProcess, out int win32Error)" in main_text
        and "TryAssignProcessToJobObject($hJob, $procHandle, [ref]$jobAssignErr)" in main_text
        and "jp_leap3_no_macron" in test_text
    )
    rec("A4-ST-06", "STATIC_ANALYSIS", has_find04, "A3-FIND-04 no-macron Leap regex + C# TryAssignProcessToJobObject wrapper verified")

    # 7. Document count consistency check (if docs exist)
    p1b_path = os.path.join(ROOT, "PHASE1-B-NON-GPU-TEST-PLAN.md")
    doc_issues = []
    if os.path.isfile(p1b_path):
        p1b_txt = open(p1b_path, "r", encoding="utf-8").read()
        if "PS51_DIRECT_TESTS_TOTAL=28 PASS=28 FAIL=0" not in p1b_txt or "PS51_MUTATION_TOTAL=11 KILLED=11" not in p1b_txt:
            doc_issues.append("PHASE1-B-NON-GPU-TEST-PLAN.md missing 28/28 or 11/11")
        if "TOTAL=22" in p1b_txt or "22/22" in p1b_txt:
            doc_issues.append("PHASE1-B-NON-GPU-TEST-PLAN.md still contains stale 22")
    rec("A4-ST-07", "STATIC_ANALYSIS", not doc_issues, f"doc_consistency_issues={doc_issues}")

    # 8. SPEC_MODEL_CHECK: CP932 round-trip for all 7 Japanese fixtures
    fixture = json.load(open(FIXTURE, "r", encoding="utf-8"))
    jp_keys = ["jp_sync", "jp_sync_win32_fmt", "jp_leap3_hiragana", "jp_leap3_no_macron", "jp_leap3_kanji", "jp_cmos", "jp_no_sync_time"]
    jp_ok = all(fixture["w32tm_samples"][k].encode("cp932").decode("cp932", errors="strict") == fixture["w32tm_samples"][k] for k in jp_keys)
    rec("A4-MOD-01", "SPEC_MODEL_CHECK", jp_ok, f"All {len(jp_keys)} Japanese w32tm fixtures round-trip cleanly in CP932")

    # 9. SPEC_MODEL_CHECK: Full real-schema compressed JSON size
    def make_full_doc(n_pids):
        items = [{
            "pid": 1000 + i, "status": "ok_present", "elapsed_ms": 2,
            "image_path": r"C:\Program Files\Example\LongSubdirectoryPath\ProcessNameExample.exe",
            "creation_filetime": "134415142975000000",
            "owner_sid": "S-1-5-21-1234567890-1234567890-1234567890-1001",
            "session_id": 1, "parent_pid": 500, "error_message": None,
        } for i in range(1, n_pids + 1)]
        doc = {
            "schema_version": "evox2-admin-preflight-v1",
            "run_id": "admin-preflight-20261226-160000-1234-abcdef01",
            "overall_status": "ATTENTION_REQUIRED" if n_pids > 0 else "CLEAR_SNAPSHOT",
            "max_output_bytes": 16384,
            "capture_timing": {
                "started_at_utc": "2026-12-26T07:00:00.0000000Z", "started_at_jst": "2026-12-26T16:00:00.0000000+09:00",
                "finished_at_utc": "2026-12-26T07:00:02.0000000Z", "finished_at_jst": "2026-12-26T16:00:02.0000000+09:00",
                "timezone_offset": "+09:00", "total_elapsed_ms": 2000, "overall_timeout_seconds": 30,
            },
            "validity": {
                "scope": "session_precheck_point_in_time", "recommended_max_age_before_session_start_minutes": 30,
                "applies_to_session_start_freshness_only": True, "invalidated_on_boot_change": True,
                "invalidated_on_hold_or_state_change": True, "certifies_current_safety": False,
                "replaces_m19": False, "clears_m19_hold": False, "authorizes_gpu_benchmark": False,
                "updates_official_event_cursor": False,
            },
            "lifecycle_metadata": {
                "artifact_kind": "admin_preflight_snapshot", "run_id": "admin-preflight-20261226-160000-1234-abcdef01",
                "capture_utc": "2026-12-26T07:00:02.0000000Z", "boot_filetime": "134415142975000000",
                "lifecycle_state": "ACTIVE", "retention_class": "STANDARD_30D",
                "archive_eligible_after_days": 30, "auto_delete_enabled": False, "archive_implemented_in_phase1": False,
            },
            "output_trust": {
                "fixed_output_root": r"C:\ProgramData\Evox2\AdminPreflight", "owner_sid": "S-1-5-32-544",
                "acl_verified": True, "parent_and_ancestors_verified": True, "reparse_verified": True,
                "script_path": r"C:\llama-build\admin-tools\Invoke-Evox2AdminPreflight.ps1",
                "script_sha256": "0" * 64, "prior_staging_residuals_count": 0, "prior_staging_residuals_names": [],
            },
            "incomplete_reasons": [],
            "attention_reasons": [f"target_pid_{1000+i}:ok_present" for i in range(1, n_pids + 1)],
            "checks": {
                "elevation_context": fixture["baseline_clear_checks"]["elevation_context"],
                "boot_identity": {
                    "status": "ok", "method": "ChildPS51:Get-WinEvent(Kernel-General/12)+Registry", "elapsed_ms": 120,
                    "boot_record_id": 75002, "boot_filetime": "134415142975000000",
                    "boot_utc": "2026-12-12T01:00:00.0000000Z", "boot_jst": "2026-12-12T10:00:00.0000000+09:00",
                    "os_build": "26300", "os_ubr": "10253", "product_name": "Windows 10 Pro", "error_message": None,
                },
                "windows_update_state": {
                    "status": "ok", "method": "ChildPS51:Get-Service+Get-WinEvent(WindowsUpdateClient)", "elapsed_ms": 80,
                    "services": fixture["baseline_clear_checks"]["windows_update_state"]["services"],
                    "latest_wu_event": {"record_id": 75100, "event_id": 19, "utc": "2026-12-12T02:00:00.0000000Z", "in_current_boot": True},
                    "latest_wu_event_stat": "ok_present", "error_message": None,
                },
                "pending_reboot": {
                    "status": "ok_zero", "overall": "none_detected_all_checked", "method": "RegistryDirectRead(4keys)", "elapsed_ms": 5,
                    "keys": [
                        {"key": r"HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending", "present": False, "status": "ok_zero"},
                        {"key": r"HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired", "present": False, "status": "ok_zero"},
                        {"key": r"HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\PendingFileRenameOperations", "present": False, "status": "ok_zero"},
                        {"key": r"HKLM:\SOFTWARE\Microsoft\Updates\UpdateExeVolatile", "present": False, "status": "ok_zero"},
                    ], "error_message": None,
                },
                "bits_jobs": {
                    "status": "ok_zero", "method": r"ChildPS51(system_queries):BitsTransfer\Get-BitsTransfer(-AllUsers)", "elapsed_ms": 200,
                    "total_count": 0, "active_count": 0, "by_state": {}, "bytes_transferred": 0, "bytes_total": 0,
                    "child_killed": False, "child_exited_confirmed": True, "residual_process_suspected": False, "error_message": None,
                },
                "delivery_optimization": {
                    "status": "ok_zero", "method": r"ChildPS51(system_queries):DeliveryOptimization\Get-Status+PerfSnap", "elapsed_ms": 250,
                    "total_items_count": 0, "active_transfer_count": 0, "non_clear_item_count": 0, "completed_residual_connection_count": 0,
                    "by_state": {}, "perf_snap_status": "ok", "downlink_bps": 0, "uplink_bps": 0,
                    "child_killed": False, "child_exited_confirmed": True, "residual_process_suspected": False, "error_message": None,
                },
                "update_workers": {
                    "status": "ok_zero", "method": "Diagnostics.Process.GetProcesses(PerProcessProtected)", "elapsed_ms": 40,
                    "active_update_worker_count": 0, "update_workers": [], "resident_auxiliary_count": 1,
                    "resident_auxiliary_workers": [{"pid": 3100, "name": "MsMpEng", "session_id": 0, "working_set_bytes": 150000000, "private_bytes": 120000000, "creation_filetime": "134415142975000000"}],
                    "partial_property_failures": 0, "error_message": None,
                },
                "time_sync": {
                    "status": "ok", "sync_state": "synchronized", "parse_status": "ok", "output_encoding": "cp932(win32_GetOEMCP)",
                    "method": "w32tm(child_oem_bytes)+ChildPS51(W32Time+Events)", "elapsed_ms": 95, "w32time_service_state": "Running",
                    "leap_indicator": "0(警告なし)", "source": "time.windows.com,0x9", "stratum": "4",
                    "last_sync_time": "2026/12/26 12:00:00", "last_sync_time_parsed": True, "last_sync_utc": "2026-12-26T03:00:00.0000000Z",
                    "last_sync_age_hours": 4.0, "last_sync_older_than_boot": False, "event35_in_current_boot": True,
                    "poll_interval": "10 (1024s)", "last_sync_err": "0 (この操作を正しく終了しました。)",
                    "job_assigned": True, "job_assign_win32_error": 0, "residual_process_suspected": False,
                    "recent_events": {
                        "time_service_35": {"status": "ok_present", "record_id": 75110, "utc": "2026-12-26T03:00:00.0000000Z", "in_current_boot": True, "error_message": None},
                        "time_service_158": {"status": "ok_zero", "record_id": None, "utc": None, "in_current_boot": None, "error_message": None},
                        "kernel_general_1": {"status": "ok_present", "record_id": 75111, "utc": "2026-12-26T03:00:00.0000000Z", "in_current_boot": True, "error_message": None},
                    }, "error_message": None,
                },
                "target_pids": {"status": "ok_present" if n_pids else "not_executed", "method": "Win32NonCimOnly", "requested_count": n_pids, "items": items},
                "advisory_memory_snapshot": {
                    "status": "ok", "method": "Win32.GetPerformanceInfo", "elapsed_ms": 3, "replaces_m19": False, "clears_m19_hold": False,
                    "physical_total_bytes": 103079215104, "physical_available_bytes": 27154931712,
                    "commit_total_bytes": 12884901888, "commit_limit_bytes": 137438953472, "commit_headroom_bytes": 124554051584, "error_message": None,
                },
            },
            "operator_confirmations_required": [{"id": f"OP-CHK-0{k}", "status": "operator_confirmation_required", "description": "Operator check required"} for k in range(1, 5)],
        }
        return len((json.dumps(doc, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8"))

    sz0, sz8, sz16 = make_full_doc(0), make_full_doc(8), make_full_doc(16)
    rec("A4-MOD-02", "SPEC_MODEL_CHECK", sz0 <= 16384 and sz8 <= 16384 and sz16 <= 16384, f"full_schema_compressed_bytes: 0PID={sz0}B, 8PID={sz8}B, 16PID={sz16}B (limit=16384B)")

    # 10. PROTECTED_FILES (142/142)
    checked = 0
    mismatches = []
    for line in open(A3_SV, "r", encoding="utf-8").read().splitlines()[1:]:
        grp, rel, sz, exp_sha, st, notes = line.split("\t")
        if grp.startswith("PROTECTED_"):
            fp = os.path.join(RULES_MAIN, rel)
            if not os.path.isfile(fp) or sha256_file(fp) != exp_sha:
                mismatches.append(rel)
            checked += 1
    rec("A4-PROT-01", "PROTECTED_FILES", checked == 142 and not mismatches, f"protected_verified={checked - len(mismatches)}/{checked}, mismatches={mismatches}")

    passed = sum(1 for r in results if r[2] == "PASS")
    failed = sum(1 for r in results if r[2] == "FAIL")
    print(f"OFFLINE_STATIC_AND_MODEL_TOTAL={len(results)} PASS={passed} FAIL={failed}")
    print(f"ACTUAL_POWERSHELL_EXECUTION=NOT_EXECUTED (28 direct IDs, 11 mutations pending Windows PS 5.1)")
    print(f"WINDOWS_RUNTIME_VERIFICATION=NOT_EXECUTED (P1B-00..P1B-09 pending Windows PS 5.1)")
    sys.exit(0 if failed == 0 else 1)

if __name__ == "__main__":
    main()
