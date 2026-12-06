#!/usr/bin/env python3
"""HIP-4C-4-R2: Precheck + PS 5.1 event-gate test + run 64k-off once."""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

EXPECTED_BOOT_RECORD = 71535
EXPECTED_BOOT_FILETIME = 134409030025000000
EXPECTED_LUID_HIGH = 0
EXPECTED_LUID_LOW = 55394
EXPECTED_BDF = "0000:c5:00.0"
RO_PROBE_PATH = Path(r"C:\llama-build\_logs\codex\b1-2c-ro-probe\ro_gpu_qual_probe.exe")
RO_PROBE_SHA = "e7fe46edec68437704e3ef1bc58ed8dec17d88bb1e243045130703420574ca49"
CANDIDATE_DLL = Path(r"C:\llama-build\automation\r4c4\run\ggml-hip.dll")
CANDIDATE_DLL_SHA = "fe2c085b9594aecfefb7caebc1c3f8487aef97079cde1fc843d9c58731a7d351"
MODEL_PATH = Path(r"C:\llama\models\agentionai\Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf")
MODEL_SIZE = 93484237760
MODEL_MTIME_NS = 1788646890890608900
MODEL_SHA = "552a7a162f6a620c3aa0850d070086bc2b95094e0a4e8b860694c7f212cb59d8"
IN64_PATH = Path(r"C:\llama\inputs\qwen38\nlp-survey-paper-japanese\long-input-abstract-out\data\nlp-survey-ch3-d7-b1.txt")
IN64_SHA = "2c06456c13b9b2b60292742bbff116d234805bfe88ce5765a83721c3ce2d4751"

PREV_R1_SYS_CURSOR = 71870
PREV_R1_APP_CURSOR = 46839

STAGE = Path(r"C:\llama-build\_logs\codex\hip4c4-r2-stage")
PREV_STAGE = Path(r"C:\llama-build\_logs\codex\hip4c4-stage")
R4C4_RUN = Path(r"C:\llama-build\automation\r4c4\run")
MATRIX_PS = r"C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\benchmark\Invoke-BenchmarkMatrix.ps1"
CASES = ["64k-off"]

ENV_KEYS = [
    "HIP_VISIBLE_DEVICES", "ROCR_VISIBLE_DEVICES", "CUDA_VISIBLE_DEVICES", "GPU_DEVICE_ORDINAL",
    "HSA_OVERRIDE_GFX_VERSION", "GGML_CUDA_DEVICES", "HIP_LAUNCH_BLOCKING", "AMD_SERIALIZE_COPY",
    "GGML_CUDA_CUBLAS_COMPUTE_TYPE", "GGML_CUDA_ENABLE_UNIFIED_MEMORY", "GGML_CUDA_POOL_DEBUG",
    "GGML_BACKEND_PATH", "GGML_HIP_FAST_TG_PROFILE",
    "GGML_HIP_FAST_TG_DIRECT_DOT", "GGML_HIP_FAST_TG_DIRECT_DOT_LOG",
]

EVENT_HELPERS_PS = r"""
function Get-EventDelta {
    param([string]$Channel, [long]$Before, [long]$After)
    $oldest = [long](Get-WinEvent -LogName $Channel -Oldest -MaxEvents 1 -ErrorAction Stop).RecordId
    if ($oldest -le 0 -or $Before -lt $oldest -or $After -lt $Before) { throw "Invalid cursor: $Channel" }
    if ($After -eq $Before) { return }
    $events = @(Get-WinEvent -LogName $Channel -FilterXPath "*[System[EventRecordID > $Before and EventRecordID <= $After]]" -ErrorAction Stop)
    if ($events.Count -eq 0 -or ($events | Measure-Object -Property RecordId -Maximum).Maximum -ne $After) { throw "Incomplete delta: $Channel" }
    $events | Select-Object RecordId, TimeCreated, @{Name='Channel';Expression={$Channel}}, ProviderName, Id, Level, LevelDisplayName, Message
}
function Get-Evox2AllowedAppReason($ev) {
    if ($null -eq $ev -or $ev.Channel -ne 'Application') { return $null }
    if ($null -eq $ev.Id -or $null -eq $ev.Level -or [string]::IsNullOrWhiteSpace([string]$ev.Message)) { return $null }
    try { $evId = [int64]$ev.Id; $evLvl = [int64]$ev.Level } catch { return $null }
    if ($evLvl -ne 4) { return $null }
    $m = [string]$ev.Message
    if ($ev.ProviderName -eq 'Microsoft-Windows-Security-SPP') {
        if ($evId -eq 16384) {
            if ($m -match '^Successfully scheduled Software Protection service for re-?start at .+\. Reason: RulesEngine\.$') {
                return 'Known Application Security-SPP Id=16384 Level=4 EN RulesEngine'
            }
            if (($m -match 'RulesEngine') -and ($m -match 'ソフトウェア保護サービス.*再起動をスケジュールしました')) {
                return 'Known Application Security-SPP Id=16384 Level=4 JA RulesEngine'
            }
        }
        if ($evId -eq 16394 -and $m -ceq 'Offline downlevel migration succeeded.') {
            return 'Known Application Security-SPP Id=16394 Level=4 Offline downlevel migration'
        }
    }
    if ($ev.ProviderName -eq 'SecurityCenter' -and $evId -eq 15 -and $m -ceq 'Updated Windows Defender status successfully to SECURITY_PRODUCT_STATE_ON.') {
        return 'Known Application SecurityCenter Id=15 Level=4 Defender status ON'
    }
    return $null
}
function Split-Evox2AppEvents([object[]]$Events) {
    $allowed = @(); $disallowed = @()
    foreach ($ev in @($Events)) {
        $r = Get-Evox2AllowedAppReason $ev
        if ($null -ne $r) {
            $allowed += [ordered]@{ RecordId=$ev.RecordId; TimeCreated=$ev.TimeCreated; Channel=$ev.Channel; ProviderName=$ev.ProviderName; Id=$ev.Id; Level=$ev.Level; LevelDisplayName=$ev.LevelDisplayName; Message=$ev.Message; allowed_reason=$r }
        } else { $disallowed += $ev }
    }
    return [ordered]@{ allowed = $allowed; disallowed = $disallowed }
}
function Split-Evox2SysEvents([object[]]$Events) {
    $all = @($Events)
    if ($all.Count -eq 0) { return [ordered]@{ perf_disturbance = @(); disallowed = @() } }
    $hasDefender19 = @($all | Where-Object {
        $_.Channel -eq 'System' -and $_.ProviderName -eq 'Microsoft-Windows-WindowsUpdateClient' -and
        $null -ne $_.Id -and [int64]$_.Id -eq 19 -and $null -ne $_.Level -and [int64]$_.Level -eq 4 -and
        ([string]$_.Message -match 'KB2267602' -or [string]$_.Message -match 'Microsoft Defender')
    }).Count -gt 0
    $perf = @(); $disallowed = @()
    foreach ($ev in $all) {
        $eid = if ($null -ne $ev.Id) { [int64]$ev.Id } else { -1 }
        $elvl = if ($null -ne $ev.Level) { [int64]$ev.Level } else { -1 }
        $msg = [string]$ev.Message
        $isWuDefender = ($hasDefender19 -and $ev.Channel -eq 'System' -and $ev.ProviderName -eq 'Microsoft-Windows-WindowsUpdateClient' -and $elvl -eq 4 -and (
            (($eid -eq 19 -or $eid -eq 43) -and ($msg -match 'KB2267602' -or $msg -match 'Microsoft Defender')) -or
            ($eid -eq 44 -and $msg -ceq 'Windows Update started downloading an update.')
        ))
        if ($isWuDefender) { $perf += $ev } else { $disallowed += $ev }
    }
    return [ordered]@{ perf_disturbance = $perf; disallowed = $disallowed }
}
"""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run_ps_file(path: Path, body: str, timeout=60):
    wrapped = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\r\n" + body.replace("\r\n", "\n").replace("\n", "\r\n")
    path.write_bytes(b"\xef\xbb\xbf" + wrapped.encode("utf-8"))
    p = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout
    )
    return p.returncode, p.stdout, p.stderr


def main() -> int:
    STAGE.mkdir(parents=True, exist_ok=True)
    pre_fail = []
    pre = {"checks": {}, "failures": pre_fail, "go": False}

    # 1. PS 5.1 event-gate unit tests
    p_test = subprocess.run([
        "powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
        "-File", str(STAGE / "test_phase_b_r2_event_gate.ps1"),
    ], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    (STAGE / "event_gate_test.stdout.log").write_text(p_test.stdout, encoding="utf-8")
    (STAGE / "event_gate_test.stderr.log").write_text(p_test.stderr, encoding="utf-8")
    pre["checks"]["event_gate_test"] = {"rc": p_test.returncode, "stdout": p_test.stdout.strip()}
    if p_test.returncode != 0 or "ALL_PHASE_B_R2_EVENT_GATE_TESTS_PASS" not in p_test.stdout:
        pre_fail.append("event_gate_test_failed")

    # 2. System, boot, P-MODE, model non-reparse, Test-Evox2RuntimeArtifacts, gap events since R1
    rc_s, out_s, err_s = run_ps_file(STAGE / "_precheck_r2.ps1", rf"""$ErrorActionPreference = 'Stop'
Import-Module 'C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\lib\Evox2.Common.psm1' -Force
Import-Module 'C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\benchmark\Evox2.Memory.psm1' -Force
{EVENT_HELPERS_PS}
$bootEv = Get-WinEvent -FilterHashtable @{{LogName='System'; ProviderName='Microsoft-Windows-Kernel-General'; Id=12}} -MaxEvents 1
$xml = [xml]$bootEv.ToXml()
$startStr = ($xml.Event.EventData.Data | Where-Object {{ $_.Name -eq 'StartTime' }}).'#text'
$startDt = [DateTime]::Parse($startStr, [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::RoundtripKind)
$pm = Get-Evox2PModeMetadata
$mem = Get-Evox2SystemMemory
$procs = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {{ @('llama-cli','llama-bench','llama-server','test-backend-ops','evox2-adlx-gpu-monitor') -contains $_.ProcessName.ToLower() }} | Select-Object Id, ProcessName)
$manifest = Get-Content -LiteralPath 'C:\llama-build\automation\r4c4\run\evox2-build.json' -Raw | ConvertFrom-Json
$rt = Test-Evox2RuntimeArtifacts -Executable 'C:\llama-build\automation\r4c4\run\llama-cli.exe' -Manifest $manifest
$mItem = Get-Item -LiteralPath '{MODEL_PATH}' -Force
$mReparse = [bool]($mItem.Attributes -band [IO.FileAttributes]::ReparsePoint)
$sysHead = [int64](Get-WinEvent -LogName System -MaxEvents 1).RecordId
$appHead = [int64](Get-WinEvent -LogName Application -MaxEvents 1).RecordId
$sysGap = @(Get-EventDelta -Channel System -Before {PREV_R1_SYS_CURSOR} -After $sysHead)
$appGap = @(Get-EventDelta -Channel Application -Before {PREV_R1_APP_CURSOR} -After $appHead)
$sysGapSplit = Split-Evox2SysEvents -Events $sysGap
$appGapSplit = Split-Evox2AppEvents -Events $appGap
@{{
  boot = @{{ record_id = [int64]$bootEv.RecordId; start_filetime = [int64]$startDt.ToFileTimeUtc() }}
  pmode = $pm; mem = $mem; procs = $procs
  rt = @{{ Status = $rt.Status; IssueCount = @($rt.Issues).Count }}
  model_reparse = $mReparse
  gap_events = @{{ sys_diff = $sysGap; sys_perf = $sysGapSplit.perf_disturbance; sys_disallowed = $sysGapSplit.disallowed; app_diff = $appGap; app_allowed = $appGapSplit.allowed; app_disallowed = $appGapSplit.disallowed }}
}} | ConvertTo-Json -Depth 6
""")
    sys_info = json.loads(out_s) if rc_s == 0 and out_s.strip().startswith("{") else {"err": err_s}
    pre["checks"]["system"] = sys_info
    if rc_s != 0 or sys_info.get("boot", {}).get("record_id") != EXPECTED_BOOT_RECORD or sys_info.get("boot", {}).get("start_filetime") != EXPECTED_BOOT_FILETIME:
        pre_fail.append("boot_mismatch")
    if not sys_info.get("pmode", {}).get("ProbeSucceeded") or sys_info.get("pmode", {}).get("Mode") != "Performance" or sys_info.get("pmode", {}).get("MethodId") != 2:
        pre_fail.append("pmode_failed")
    if sys_info.get("procs") or sys_info.get("model_reparse") is not False:
        pre_fail.append("procs_or_model_reparse")
    if sys_info.get("rt", {}).get("Status") != "Verified" or sys_info.get("rt", {}).get("IssueCount", 1) != 0:
        pre_fail.append("rt_not_verified")
    gap = sys_info.get("gap_events", {})
    gap_sys_unexpected = [
        ev for ev in (gap.get("sys_disallowed") or [])
        if not (ev.get("ProviderName") == "Microsoft-Windows-DistributedCOM" and ev.get("Id") == 10016 and ev.get("Level") == 3)
    ]
    if gap_sys_unexpected or gap.get("app_disallowed"):
        pre_fail.append("gap_disallowed_events")

    # 3. 274 pins, model size + mtime_ns, in64 SHA, probe (commit >= 100 GiB for 64k!)
    pin_lines = (PREV_STAGE / "RUNTIME-PINS.tsv").read_text(encoding="utf-8-sig").splitlines()
    pin_mismatches = []
    for line in pin_lines[1:]:
        if not line.strip():
            continue
        parts = line.split("\t")
        rel, exp_sz, exp_sha = parts[1], int(parts[2]), parts[4]
        t = R4C4_RUN / rel
        if not t.exists() or t.stat().st_size != exp_sz or sha256_file(t) != exp_sha:
            pin_mismatches.append(rel)
    pre["checks"]["runtime_pins"] = {"total": len(pin_lines) - 1, "mismatches": pin_mismatches}
    if pin_mismatches or sha256_file(CANDIDATE_DLL) != CANDIDATE_DLL_SHA:
        pre_fail.append("runtime_pin_mismatch")

    st = MODEL_PATH.stat()
    pre["checks"]["model_identity"] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns, "expected_mtime_ns": MODEL_MTIME_NS, "sha256_same_boot": MODEL_SHA}
    if st.st_size != MODEL_SIZE or st.st_mtime_ns != MODEL_MTIME_NS:
        pre_fail.append("model_stat_or_mtime_mismatch")

    if sha256_file(IN64_PATH) != IN64_SHA:
        pre_fail.append("in64_sha_mismatch")

    if sha256_file(RO_PROBE_PATH) != RO_PROBE_SHA:
        pre_fail.append("ro_probe_sha_mismatch")
    else:
        pr = subprocess.run([str(RO_PROBE_PATH), str(EXPECTED_LUID_HIGH), str(EXPECTED_LUID_LOW), EXPECTED_BDF], cwd=str(RO_PROBE_PATH.parent), capture_output=True, text=True, timeout=30)
        ro = json.loads(pr.stdout) if pr.stdout.strip().startswith("{") else {}
        pre["checks"]["ro_probe"] = {"rc": pr.returncode, "data": ro}
        if pr.returncode != 0 or not ro.get("qualification_ok"):
            pre_fail.append("ro_probe_failed")
        else:
            dx = ro["dxgi"]["local_before"]
            hb = ro["host_memory_before"]
            if (int(dx["budget"]) - int(dx["current_usage"])) < 95 * 1024**3 or int(ro["hip"]["mem_free"]) < 95 * 1024**3:
                pre_fail.append("gpu_mem_insufficient")
            if int(hb["avail_phys"]) < 16 * 1024**3 or int(hb["avail_commit"]) < 100 * 1024**3:
                pre_fail.append("host_mem_or_commit_low_for_64k")

    env_snap = {k: os.environ.get(k) for k in ENV_KEYS}
    pre["checks"]["env_vars"] = env_snap
    if any(v is not None for v in env_snap.values()):
        pre_fail.append("non_null_env")

    pre["go"] = (len(pre_fail) == 0)
    (STAGE / "hip4c4_r2_precheck.json").write_text(json.dumps(pre, indent=2), encoding="utf-8")
    print(json.dumps({"go": pre["go"], "failures": pre_fail, "pins": len(pin_lines) - 1, "event_test": p_test.stdout.strip()}, indent=2), flush=True)
    if not pre["go"]:
        return 1

    # 4. Run 64k-off once
    print("=== PHASE B R2: 64k-off ===", flush=True)
    rc_p, out_p, err_p = run_ps_file(STAGE / "_pb_pre.ps1", r"""$ErrorActionPreference = 'Stop'
Import-Module 'C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\lib\Evox2.Common.psm1' -Force
Import-Module 'C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\benchmark\Evox2.Memory.psm1' -Force
$pm = Get-Evox2PModeMetadata
$mem = Get-Evox2SystemMemory
$procs = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { @('llama-cli','llama-bench','llama-server','evox2-adlx-gpu-monitor') -contains $_.ProcessName.ToLower() } | Select-Object Id, ProcessName)
if (-not $pm.ProbeSucceeded -or $pm.Mode -ne 'Performance' -or $mem.Available -lt 17179869184 -or $procs.Count -gt 0) {
    throw "Pre-gate failed"
}
@{ sys = [int64](Get-WinEvent -LogName System -MaxEvents 1).RecordId; app = [int64](Get-WinEvent -LogName Application -MaxEvents 1).RecordId; avail = $mem.Available; pmode = $pm.Mode } | ConvertTo-Json -Compress
""")
    if rc_p != 0:
        print(f"HOLD pre-gate: {err_p}", file=sys.stderr)
        return 1
    pre_info = json.loads(out_p)

    t0 = time.time()
    p = subprocess.run([
        "powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
        "-File", MATRIX_PS,
        "-LocalConfig", str(STAGE / "r4c4_r2_local_matrix.psd1"),
        "-Plan", str(PREV_STAGE / "r4c4_matrix_32k_64k.psd1"),
        "-OnlyCase", "64k-off",
    ], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600)
    dt = round(time.time() - t0, 3)
    (STAGE / "phase_b_64k-off.stdout.log").write_text(p.stdout, encoding="utf-8")
    (STAGE / "phase_b_64k-off.stderr.log").write_text(p.stderr, encoding="utf-8")

    rc_q, out_q, err_q = run_ps_file(STAGE / "_pb_post.ps1", rf"""$ErrorActionPreference = 'Stop'
Import-Module 'C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\lib\Evox2.Common.psm1' -Force
Import-Module 'C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\benchmark\Evox2.Memory.psm1' -Force
{EVENT_HELPERS_PS}
$postMem = @()
for ($i=0; $i -lt 3; $i++) {{ $postMem += (Get-Evox2SystemMemory); if ($i -lt 2) {{ Start-Sleep -Seconds 2 }} }}
$pm = Get-Evox2PModeMetadata
$procs = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {{ @('llama-cli','llama-bench','llama-server','evox2-adlx-gpu-monitor') -contains $_.ProcessName.ToLower() }} | Select-Object Id, ProcessName)
$sysPost = [int64](Get-WinEvent -LogName System -MaxEvents 1).RecordId
$appPost = [int64](Get-WinEvent -LogName Application -MaxEvents 1).RecordId
$sysDiff = @(Get-EventDelta -Channel System -Before {pre_info['sys']} -After $sysPost)
$appDiff = @(Get-EventDelta -Channel Application -Before {pre_info['app']} -After $appPost)
$sysSplit = Split-Evox2SysEvents -Events $sysDiff
$appSplit = Split-Evox2AppEvents -Events $appDiff
@{{
  pmode = $pm.Mode; pmode_ok = $pm.ProbeSucceeded
  residuals = $procs.Count
  avail_post = $postMem[-1].Available
  sys_diff = $sysDiff; sys_perf_disturbance = $sysSplit.perf_disturbance; sys_disallowed = $sysSplit.disallowed
  app_diff = $appDiff; app_allowed = $appSplit.allowed; app_disallowed = $appSplit.disallowed
}} | ConvertTo-Json -Depth 6
""")
    post_info = json.loads(out_q) if rc_q == 0 and out_q.strip().startswith("{") else {"err": err_q}
    ok = (
        p.returncode == 0 and rc_q == 0
        and post_info.get("pmode_ok") and post_info.get("pmode") == "Performance"
        and post_info.get("residuals") == 0
        and post_info.get("avail_post", 0) >= 17179869184
        and len(post_info.get("sys_disallowed", [])) == 0
        and len(post_info.get("app_disallowed", [])) == 0
    )
    manifest = {"case": "64k-off", "matrix_rc": p.returncode, "elapsed_s": dt, "ok": ok, "pre": pre_info, "post": post_info}
    (STAGE / "phase_b_r2_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"=== PHASE B R2 64k-off: ok={ok} matrix_rc={p.returncode} elapsed_s={dt} sys_disallowed={len(post_info.get('sys_disallowed',[]))} app_disallowed={len(post_info.get('app_disallowed',[]))} ===", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
