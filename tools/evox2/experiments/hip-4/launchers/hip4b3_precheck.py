#!/usr/bin/env python3
"""HIP-4B-3 EVO-X2 precheck: boot, GPU LUID/BDF/DXGI/HIP via pinned B1-2C probe, 262-file pins, P-MODE, RAM/Commit, events, env."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

EXPECTED_BOOT_RECORD = 71535
EXPECTED_BOOT_FILETIME = 134409030025000000
EXPECTED_W68_HEAD = "ce6ce3646d7da98b028447b8f42697c78f26f897"
EXPECTED_LUID_HIGH = 0
EXPECTED_LUID_LOW = 55394
EXPECTED_BDF = "0000:c5:00.0"
EXPECTED_RO_PROBE_PATH = Path(r"C:\llama-build\_logs\codex\b1-2c-ro-probe\ro_gpu_qual_probe.exe")
EXPECTED_RO_PROBE_SHA256 = "e7fe46edec68437704e3ef1bc58ed8dec17d88bb1e243045130703420574ca49"
MIN_FREE_BYTES = 16 * 1024 ** 3
MIN_GPU_FREE_BYTES = 2 * 1024 ** 3
HIP4B2_SYS_CURSOR = 71850
HIP4B2_APP_CURSOR = 46767

ENV_KEYS = [
    "HIP_VISIBLE_DEVICES", "ROCR_VISIBLE_DEVICES", "CUDA_VISIBLE_DEVICES", "GPU_DEVICE_ORDINAL",
    "HSA_OVERRIDE_GFX_VERSION", "GGML_CUDA_DEVICES", "HIP_LAUNCH_BLOCKING", "AMD_SERIALIZE_COPY",
    "GGML_CUDA_CUBLAS_COMPUTE_TYPE", "GGML_CUDA_ENABLE_UNIFIED_MEMORY", "GGML_CUDA_POOL_DEBUG",
    "GGML_BACKEND_PATH",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run_ps(cmd: str) -> dict:
    import base64
    encoded = base64.b64encode(cmd.encode("utf-16-le")).decode("ascii")
    p = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-EncodedCommand", encoded],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30
    )
    return {"rc": p.returncode, "stdout": p.stdout.strip(), "stderr": p.stderr.strip()}


def main() -> int:
    stage = Path(r"C:\llama-build\_logs\codex\hip4b3-stage")
    pins_path = stage / "BUILD-AND-RUNTIME-PINS.tsv"
    out_path = stage / "hip4b3_precheck.json"

    result = {"checks": {}, "failures": []}

    # 1. Boot check via Kernel-General EventID=12 (same as hip4b2_precheck.py)
    ps_boot = r"""
$ErrorActionPreference = 'Stop'
$bootEv = Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='Microsoft-Windows-Kernel-General'; Id=12} -MaxEvents 1
$xml = [xml]$bootEv.ToXml()
$startStr = ($xml.Event.EventData.Data | Where-Object { $_.Name -eq 'StartTime' }).'#text'
$startDt = [DateTime]::Parse($startStr, [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::RoundtripKind)
@{ record_id = [int64]$bootEv.RecordId; start_time_utc = $startStr; start_filetime = [int64]$startDt.ToFileTimeUtc() } | ConvertTo-Json -Compress
"""
    r_boot = run_ps(ps_boot)
    boot_info = json.loads(r_boot["stdout"]) if r_boot["rc"] == 0 and r_boot["stdout"] else {}
    result["checks"]["boot"] = boot_info
    if boot_info.get("record_id") != EXPECTED_BOOT_RECORD or boot_info.get("start_filetime") != EXPECTED_BOOT_FILETIME:
        result["failures"].append(f"boot_mismatch:{boot_info}")

    # 2. w68 HEAD & clean
    r_head = subprocess.run(["git", "-C", r"C:\llama-build\automation\w68", "rev-parse", "HEAD"], capture_output=True, text=True)
    r_stat = subprocess.run(["git", "-C", r"C:\llama-build\automation\w68", "status", "--porcelain"], capture_output=True, text=True)
    w68_head = r_head.stdout.strip()
    w68_dirty = bool(r_stat.stdout.strip())
    result["checks"]["w68"] = {"head": w68_head, "dirty": w68_dirty}
    if w68_head != EXPECTED_W68_HEAD or w68_dirty:
        result["failures"].append(f"w68_mismatch:head={w68_head},dirty={w68_dirty}")

    # 3. Verify all 262 pinned files in BUILD-AND-RUNTIME-PINS.tsv
    pin_lines = pins_path.read_text(encoding="utf-8").splitlines()
    pin_mismatches = []
    pin_count = 0
    for line in pin_lines[1:]:
        if not line.strip():
            continue
        parts = line.split("\t")
        category, rel_path, expected_size, expected_sha = parts[0], parts[1], int(parts[2]), parts[3]
        target = Path(r"C:\llama-build\automation\t4b1\run") / rel_path
        pin_count += 1
        if not target.exists():
            pin_mismatches.append({"rel_path": rel_path, "reason": "missing"})
            continue
        actual_size = target.stat().st_size
        actual_sha = sha256_file(target)
        if actual_size != expected_size or actual_sha != expected_sha:
            pin_mismatches.append({
                "rel_path": rel_path,
                "reason": "mismatch",
                "expected_size": expected_size, "actual_size": actual_size,
                "expected_sha": expected_sha, "actual_sha": actual_sha,
            })
    result["checks"]["runtime_pins"] = {"total": pin_count, "mismatch_count": len(pin_mismatches), "mismatches": pin_mismatches}
    if pin_count != 262 or pin_mismatches:
        result["failures"].append(f"pin_check_failed:total={pin_count},mismatches={len(pin_mismatches)}")

    # 4. Pinned B1-2C read-only GPU qualification probe (DXGI + D3D12 + HIP)
    if not EXPECTED_RO_PROBE_PATH.exists():
        result["failures"].append("ro_probe_missing")
    else:
        ro_sha = sha256_file(EXPECTED_RO_PROBE_PATH)
        result["checks"]["ro_probe_pin"] = {"path": str(EXPECTED_RO_PROBE_PATH), "sha256": ro_sha, "expected": EXPECTED_RO_PROBE_SHA256}
        if ro_sha != EXPECTED_RO_PROBE_SHA256:
            result["failures"].append(f"ro_probe_sha_mismatch:{ro_sha}")
        else:
            rp = subprocess.run(
                [str(EXPECTED_RO_PROBE_PATH), str(EXPECTED_LUID_HIGH), str(EXPECTED_LUID_LOW), EXPECTED_BDF],
                cwd=str(EXPECTED_RO_PROBE_PATH.parent),
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30
            )
            ro_data = json.loads(rp.stdout) if rp.stdout.strip().startswith("{") else {}
            result["checks"]["ro_probe"] = {"rc": rp.returncode, "data": ro_data, "stderr": rp.stderr.strip()}
            dxgi = ro_data.get("dxgi", {})
            local_before = dxgi.get("local_before", {})
            dxgi_slack = int(local_before.get("budget", 0)) - int(local_before.get("current_usage", 0))
            hip = ro_data.get("hip", {})
            hb = ro_data.get("host_memory_before", {})
            if rp.returncode != 0 or not ro_data.get("qualification_ok"):
                result["failures"].append(f"ro_probe_failed:rc={rp.returncode}")
            if dxgi.get("adapter_luid_high") != EXPECTED_LUID_HIGH or dxgi.get("adapter_luid_low") != EXPECTED_LUID_LOW:
                result["failures"].append(f"luid_mismatch:{dxgi.get('adapter_luid_high')},{dxgi.get('adapter_luid_low')}")
            if hip.get("pci_bus_id_norm") != EXPECTED_BDF:
                result["failures"].append(f"bdf_mismatch:{hip.get('pci_bus_id_norm')}")
            if dxgi_slack < MIN_GPU_FREE_BYTES:
                result["failures"].append(f"dxgi_local_slack_low:{dxgi_slack}")
            if int(hip.get("mem_free", 0)) < MIN_GPU_FREE_BYTES:
                result["failures"].append(f"hip_free_low:{hip.get('mem_free')}")
            if int(hb.get("avail_phys", 0)) < MIN_FREE_BYTES:
                result["failures"].append(f"avail_phys_low:{hb.get('avail_phys')}")
            if int(hb.get("avail_commit", 0)) < MIN_FREE_BYTES:
                result["failures"].append(f"avail_commit_low:{hb.get('avail_commit')}")

    # 5. P-MODE, competing processes, PerfMon, events since HIP-4B-2
    ps_sys = rf"""
$ErrorActionPreference = 'Stop'
Import-Module 'C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\lib\Evox2.Common.psm1' -Force
$pm = Get-Evox2PModeMetadata
$procs = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {{ @('llama-cli','llama-server','llama-bench','test-backend-ops','evox2-tg-a0','evox2-adlx-gpu-monitor') -contains $_.ProcessName.ToLower() }} | Select-Object Id, ProcessName)
$sysErr = @()
try {{
  $sysErr = @(Get-WinEvent -LogName System -FilterXPath "*[System[EventRecordID > {HIP4B2_SYS_CURSOR} and (Level=1 or Level=2)]]" -ErrorAction Stop | Select-Object RecordId, Id, ProviderName, LevelDisplayName)
}} catch {{}}
$appErr = @()
try {{
  $appErr = @(Get-WinEvent -LogName Application -FilterXPath "*[System[EventRecordID > {HIP4B2_APP_CURSOR} and (Level=1 or Level=2)]]" -ErrorAction Stop | Select-Object RecordId, Id, ProviderName, LevelDisplayName)
}} catch {{}}
$sysHead = [int64](Get-WinEvent -LogName System -MaxEvents 1).RecordId
$appHead = [int64](Get-WinEvent -LogName Application -MaxEvents 1).RecordId
@{{
  pmode = $pm
  competing_procs = $procs
  sys_head = $sysHead
  app_head = $appHead
  sys_critical_error_since_4b2 = $sysErr
  app_critical_error_since_4b2 = $appErr
}} | ConvertTo-Json -Depth 6
"""
    r_sys = run_ps(ps_sys)
    sys_info = {}
    if r_sys["rc"] == 0 and r_sys["stdout"]:
        try:
            sys_info = json.loads(r_sys["stdout"])
        except Exception as exc:
            result["failures"].append(f"sys_json_parse_error:{exc}:{r_sys['stdout'][:200]}")
    else:
        result["failures"].append(f"sys_ps_failed:rc={r_sys['rc']},stderr={r_sys['stderr'][:200]}")
    result["checks"]["system"] = sys_info
    pm = sys_info.get("pmode") or {}
    if not pm:
        result["checks"]["system_raw"] = r_sys
    if not pm.get("ProbeSucceeded") or pm.get("Mode") != "Performance" or pm.get("MethodId") != 2:
        result["failures"].append(f"pmode_failed:{pm}")
    if sys_info.get("competing_procs"):
        result["failures"].append(f"competing_procs:{sys_info.get('competing_procs')}")
    if sys_info.get("sys_critical_error_since_4b2") or sys_info.get("app_critical_error_since_4b2"):
        result["failures"].append("critical_events_since_4b2")

    # 6. Env vars
    env_snap = {k: os.environ.get(k) for k in ENV_KEYS}
    result["checks"]["env_vars"] = env_snap
    non_null_env = {k: v for k, v in env_snap.items() if v is not None}
    if non_null_env:
        result["failures"].append(f"non_null_env:{non_null_env}")

    result["go"] = len(result["failures"]) == 0
    out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"go": result["go"], "failures": result["failures"], "pin_count": pin_count}, indent=2))
    return 0 if result["go"] else 1


if __name__ == "__main__":
    sys.exit(main())
