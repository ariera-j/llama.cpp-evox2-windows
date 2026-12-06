#!/usr/bin/env python3
"""HIP-4C-3-R1: PS 5.1 event-gate offline test + precheck + 262-pin audit + 12 serialized OFF/ON runs."""
import hashlib
import json
import math
import os
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

EXPECTED_BOOT_RECORD = 71535
EXPECTED_BOOT_FILETIME = 134409030025000000
EXPECTED_LUID_HIGH = 0
EXPECTED_LUID_LOW = 55394
EXPECTED_BDF = "0000:c5:00.0"
ADAPTER_TOKEN = "luid_0x00000000_0x0000d862_phys_0"
RO_PROBE_PATH = Path(r"C:\llama-build\_logs\codex\b1-2c-ro-probe\ro_gpu_qual_probe.exe")
RO_PROBE_SHA = "e7fe46edec68437704e3ef1bc58ed8dec17d88bb1e243045130703420574ca49"
STAGE = Path(r"C:\llama-build\_logs\codex\hip4c3-r1-stage")
LAUNCHER_PATH = STAGE / "hip4c3_r1_run_once.ps1"
LAUNCHER_SHA = "16dc0022696c084be9811d9c20167c8482730e8be99a72ce8a8991b7ec31f1d6"
A0_EXE_SHA = "28a705c4bc09a8e375f2dfd8c0c5161bc5ebd3517b740b2db710afa834b207e5"
HIP_DLL_SHA = "fe2c085b9594aecfefb7caebc1c3f8487aef97079cde1fc843d9c58731a7d351"
HIP4B3_SYS_CURSOR = 71850
HIP4B3_APP_CURSOR = 46767

T4C2_RUN = Path(r"C:\llama-build\automation\t4c2\run")
LOGS_ROOT = Path(r"C:\llama-build\_logs\codex")

ENV_KEYS = [
    "HIP_VISIBLE_DEVICES", "ROCR_VISIBLE_DEVICES", "CUDA_VISIBLE_DEVICES", "GPU_DEVICE_ORDINAL",
    "HSA_OVERRIDE_GFX_VERSION", "GGML_CUDA_DEVICES", "HIP_LAUNCH_BLOCKING", "AMD_SERIALIZE_COPY",
    "GGML_CUDA_CUBLAS_COMPUTE_TYPE", "GGML_CUDA_ENABLE_UNIFIED_MEMORY", "GGML_CUDA_POOL_DEBUG",
    "GGML_BACKEND_PATH", "GGML_HIP_FAST_TG_PROFILE",
    "GGML_HIP_FAST_TG_DIRECT_DOT", "GGML_HIP_FAST_TG_DIRECT_DOT_LOG",
]

RUN_PLAN = [
    (1,  "fixed",  "off"),
    (2,  "fixed",  "on"),
    (3,  "fixed",  "off"),
    (4,  "fixed",  "on"),
    (5,  "fixed",  "off"),
    (6,  "fixed",  "on"),
    (7,  "rotate", "on"),
    (8,  "rotate", "off"),
    (9,  "rotate", "on"),
    (10, "rotate", "off"),
    (11, "rotate", "on"),
    (12, "rotate", "off"),
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run_cmd(cmd, cwd=None, timeout=150):
    t0 = time.time()
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return p.returncode, round(time.time() - t0, 3), p.stdout, p.stderr


def main() -> int:
    STAGE.mkdir(parents=True, exist_ok=True)
    pre_fail = []
    pre_data = {"checks": {}, "failures": pre_fail, "go": False}

    # 0. Offline PS 5.1 event-gate unit test (7 cases + AST + BOM + no $input)
    rc_t, _, out_t, err_t = run_cmd([
        "powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
        "-File", str(STAGE / "test_event_gate.ps1"), "-LauncherPath", str(LAUNCHER_PATH),
    ], timeout=30)
    (STAGE / "event_gate_test.stdout.log").write_text(out_t, encoding="utf-8")
    (STAGE / "event_gate_test.stderr.log").write_text(err_t, encoding="utf-8")
    pre_data["checks"]["event_gate_test"] = {"rc": rc_t, "stdout": out_t.strip(), "stderr": err_t.strip()}
    if rc_t != 0 or "ALL_7_OFFLINE_EVENT_GATE_TESTS_PASS" not in out_t:
        pre_fail.append(f"event_gate_test_failed:rc={rc_t}")

    # 1. Verify launcher SHA + single BOM
    if not LAUNCHER_PATH.exists() or sha256_file(LAUNCHER_PATH) != LAUNCHER_SHA:
        pre_fail.append("launcher_sha_mismatch")
    else:
        b = LAUNCHER_PATH.read_bytes()
        if not (b.startswith(b"\xef\xbb\xbf") and not b[3:].startswith(b"\xef\xbb\xbf")):
            pre_fail.append("launcher_bom_invalid")

    # 2. Boot, P-MODE, competing procs, events
    ps_pre = STAGE / "_precheck_sys.ps1"
    ps_pre.write_bytes(b"\xef\xbb\xbf" + rf"""$ErrorActionPreference = 'Stop'
$bootEv = Get-WinEvent -FilterHashtable @{{LogName='System'; ProviderName='Microsoft-Windows-Kernel-General'; Id=12}} -MaxEvents 1
$xml = [xml]$bootEv.ToXml()
$startStr = ($xml.Event.EventData.Data | Where-Object {{ $_.Name -eq 'StartTime' }}).'#text'
$startDt = [DateTime]::Parse($startStr, [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::RoundtripKind)
Import-Module 'C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\lib\Evox2.Common.psm1' -Force
$pm = Get-Evox2PModeMetadata
$procs = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {{ @('llama-cli','llama-server','llama-bench','test-backend-ops','evox2-tg-a0','evox2-adlx-gpu-monitor') -contains $_.ProcessName.ToLower() }} | Select-Object Id, ProcessName)
$sysErr = @()
try {{ $sysErr = @(Get-WinEvent -LogName System -FilterXPath "*[System[EventRecordID > {HIP4B3_SYS_CURSOR} and (Level=1 or Level=2)]]" -ErrorAction Stop | Select-Object RecordId, Id, ProviderName) }} catch {{ if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound,*') {{ throw }} }}
$appErr = @()
try {{ $appErr = @(Get-WinEvent -LogName Application -FilterXPath "*[System[EventRecordID > {HIP4B3_APP_CURSOR} and (Level=1 or Level=2)]]" -ErrorAction Stop | Select-Object RecordId, Id, ProviderName) }} catch {{ if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound,*') {{ throw }} }}
@{{
  boot = @{{ record_id = [int64]$bootEv.RecordId; start_time_utc = $startStr; start_filetime = [int64]$startDt.ToFileTimeUtc() }}
  pmode = $pm; procs = $procs; sysErr = $sysErr; appErr = $appErr
}} | ConvertTo-Json -Depth 5
""".encode("utf-8"))
    rc, _, out, err = run_cmd(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File", str(ps_pre)], timeout=45)
    sys_info = json.loads(out) if rc == 0 and out.strip().startswith("{") else {"raw_err": err}
    pre_data["checks"]["system"] = sys_info
    if rc != 0 or sys_info.get("boot", {}).get("record_id") != EXPECTED_BOOT_RECORD or sys_info.get("boot", {}).get("start_filetime") != EXPECTED_BOOT_FILETIME:
        pre_fail.append("boot_mismatch")
    pm = sys_info.get("pmode") or {}
    if not pm.get("ProbeSucceeded") or pm.get("Mode") != "Performance" or pm.get("MethodId") != 2:
        pre_fail.append("pmode_failed")
    if sys_info.get("procs") or sys_info.get("sysErr") or sys_info.get("appErr"):
        pre_fail.append("sys_checks_failed")

    # 3. Verify all 262 runtime pins in t4c2\run
    pins_path = STAGE / "t4c2-BUILD-AND-RUNTIME-PINS.tsv"
    pin_lines = pins_path.read_text(encoding="utf-8-sig").splitlines()
    pin_mismatches = []
    pin_count = 0
    for line in pin_lines[1:]:
        if not line.strip():
            continue
        parts = line.split("\t")
        rel, exp_sz, exp_sha = parts[1], int(parts[2]), parts[4]
        target = T4C2_RUN / rel
        pin_count += 1
        if not target.exists() or target.stat().st_size != exp_sz or sha256_file(target) != exp_sha:
            pin_mismatches.append(rel)
    pre_data["checks"]["t4c2_pins"] = {"total": pin_count, "mismatches": pin_mismatches}
    if pin_count != 262 or pin_mismatches:
        pre_fail.append(f"pin_mismatch:{len(pin_mismatches)}")

    # 4. Probe check
    if sha256_file(RO_PROBE_PATH) != RO_PROBE_SHA:
        pre_fail.append("ro_probe_sha_mismatch")
    else:
        prc, _, pout, _ = run_cmd([str(RO_PROBE_PATH), str(EXPECTED_LUID_HIGH), str(EXPECTED_LUID_LOW), EXPECTED_BDF], cwd=str(RO_PROBE_PATH.parent), timeout=30)
        ro = json.loads(pout) if pout.strip().startswith("{") else {}
        pre_data["checks"]["ro_probe"] = {"rc": prc, "data": ro}
        if prc != 0 or not ro.get("qualification_ok"):
            pre_fail.append("ro_probe_failed")
        else:
            dx = ro["dxgi"]["local_before"]
            hb = ro["host_memory_before"]
            if (int(dx["budget"]) - int(dx["current_usage"])) < 2 * 1024**3 or int(ro["hip"]["mem_free"]) < 2 * 1024**3:
                pre_fail.append("gpu_mem_low")
            if int(hb["avail_phys"]) < 16 * 1024**3 or int(hb["avail_commit"]) < 16 * 1024**3:
                pre_fail.append("host_mem_low")

    # 5. Env vars unset
    env_snap = {k: os.environ.get(k) for k in ENV_KEYS}
    pre_data["checks"]["env_vars"] = env_snap
    if any(v is not None for v in env_snap.values()):
        pre_fail.append("non_null_env")

    pre_data["go"] = (len(pre_fail) == 0)
    (STAGE / "hip4c3_r1_precheck.json").write_text(json.dumps(pre_data, indent=2), encoding="utf-8")
    print(json.dumps({"go": pre_data["go"], "failures": pre_fail, "pin_count": pin_count, "event_gate_test": out_t.strip()}, indent=2), flush=True)
    if not pre_data["go"]:
        return 1

    # 6. Execute 12 serialized independent runs
    manifest_runs = []
    manifest_path = STAGE / "hip4c3-r1-12runs-manifest.json"
    for idx, mode, ddot in RUN_PLAN:
        print(f"=== RUN {idx}/12: mode={mode} direct_dot={ddot} ===", flush=True)
        cmd = [
            "powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
            "-File", str(LAUNCHER_PATH),
            "-Mode", mode, "-DirectDot", ddot, "-DispatchProof", "none",
            "-WorkerName", "evox2-tg-a0.exe", "-WorkerSha256", A0_EXE_SHA,
            "-HipDllSha256", HIP_DLL_SHA, "-AdapterToken", ADAPTER_TOKEN,
        ]
        rc, dt, out, err = run_cmd(cmd, timeout=150)
        print(out.strip(), flush=True)
        if err.strip():
            print("STDERR:", err.strip(), flush=True)
        m = re.search(r"run_id=(hip4c2-[a-z]+-[a-z]+-[0-9a-fA-F]+)", out)
        rid = m.group(1) if m else None
        rec = {
            "index": idx, "mode": mode, "direct_dot": ddot, "run_id": rid,
            "launcher_rc": rc, "elapsed_s": dt, "status": "HOLD",
        }
        if rc == 0 and rid:
            rdir = LOGS_ROOT / rid
            sout_lines = (rdir / "stdout.log").read_text(encoding="utf-8").splitlines()
            serr = (rdir / "stderr.log").read_text(encoding="utf-8")
            ops = [l.split(",") for l in sout_lines if l.startswith("op,")]
            warm_vals = [float(x[3]) for x in ops if x[1] == "warm"]
            cold_val = float([x[3] for x in ops if x[1] == "first"][0])
            num_lines = [l for l in sout_lines if l.startswith("numeric,")]
            ok_struct = (
                len(ops) == 37 and len(warm_vals) == 32
                and all(math.isfinite(v) and v > 0 for v in warm_vals + [cold_val])
                and f"PASS {mode}" in sout_lines
                and len(num_lines) == 1
                and "FAST TG direct dot dispatched" not in serr
            )
            if ok_struct:
                rec["status"] = "PASS"
                rec["cold_ms"] = cold_val
                rec["warm_median_ms"] = statistics.median(warm_vals)
                rec["warm_mean_ms"] = statistics.mean(warm_vals)
                rec["warm_stdev_ms"] = statistics.stdev(warm_vals)
                rec["warm_min_ms"] = min(warm_vals)
                rec["warm_max_ms"] = max(warm_vals)
        manifest_runs.append(rec)
        manifest_path.write_text(json.dumps({
            "exe_sha256": A0_EXE_SHA, "hip_dll_sha256": HIP_DLL_SHA,
            "launcher_sha256": LAUNCHER_SHA,
            "all_12_pass": False, "runs": manifest_runs
        }, indent=2), encoding="utf-8")
        if rec["status"] != "PASS":
            print(f"HOLD at run {idx}/12", file=sys.stderr)
            return 1

    manifest_path.write_text(json.dumps({
        "exe_sha256": A0_EXE_SHA, "hip_dll_sha256": HIP_DLL_SHA,
        "launcher_sha256": LAUNCHER_SHA,
        "all_12_pass": True, "runs": manifest_runs
    }, indent=2), encoding="utf-8")
    print("ALL_12_HIP4C3_R1_RUNS_PASS", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
