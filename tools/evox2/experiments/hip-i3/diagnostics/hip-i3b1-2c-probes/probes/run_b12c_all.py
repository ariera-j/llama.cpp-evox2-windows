"""HIP-I3-B1-2C EVO-X2 one-shot runner:
1. Non-CIM host preservation, event diff, WER 1001 detailed attribution
2. Transitive HIP DLL dependency check & isolated byte-identical staging
3. Phase 1: Read-only HIP/DXGI/D3D12 API qualification (strict non-zero exit & JSON check)
4. Phase 2 (conditional, 1 attempt only, NO retry): 64 MiB limited GPU allocation under supervisor lease/heartbeat/stop + 5s recovery window
"""
import ctypes
import datetime
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

GIT = r"C:\Program Files\Git\cmd\git.exe"
W68 = Path(r"C:\llama-build\automation\w68")
W68_SHA = "ce6ce3646d7da98b028447b8f42697c78f26f897"
H3N_BIN = Path(r"C:\llama-build\automation\w68\build-h3n\bin\Release")
H3T_DIR = Path(r"C:\llama-build\automation\w68\build-h3t")
R2_BIN = Path(r"C:\llama-build\_logs\codex\b1-2a-r2-build\bin\Release")
LIVE_B3 = Path(r"C:\llama-build\_logs\codex\hip-i3c3-b3")
ADLX_EXE = Path(r"C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\monitors\adlx\build\Release\evox2-adlx-gpu-monitor.exe")

STAGE_DIR = Path(r"C:\llama-build\_logs\codex\b1-2c-stage")
RO_PROBE_DIR = Path(r"C:\llama-build\_logs\codex\b1-2c-ro-probe")
LIM_PROBE_DIR = Path(r"C:\llama-build\_logs\codex\b1-2c-limited-probe")
OUT_DIR = Path(r"C:\llama-build\_logs\codex\b1-2c-out")
OUT_ZIP = Path(r"C:\llama-build\_logs\codex\b1-2c-out.zip")

VSDEVCMD = r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\Common7\Tools\VsDevCmd.bat"
ROCM_ROOT = Path(r"C:\TheRock\build\.venv\Lib\site-packages\_rocm_sdk_devel")
CLANG_CXX = ROCM_ROOT / "lib" / "llvm" / "bin" / "clang++.exe"
PS_EXE = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"

EXPECTED_BOOT_START_FT = 134408486585000000
EXPECTED_BINDING_SHA = "bae3e6862047c48c74d70309e2fef247a1c532afca63648a7ad865e7d65e5ee8"
EXPECTED_BDF = "0000:c5:00.0"
EXPECTED_LUID_HIGH = 0
EXPECTED_LUID_LOW = 0x0000D868

GIB = 1 << 30
ALLOC_BYTES = 64 * 1024 * 1024  # 64 MiB hard cap
HOLD_MS = 5000
WALL_MS = 30000
HEARTBEAT_MS = 5000
RAM_FLOOR = 4 * GIB
COMMIT_FLOOR = 4 * GIB
BUDGET_FLOOR = 4 * GIB

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]


def ft_u64(ft: FILETIME) -> int:
    return (int(ft.dwHighDateTime) << 32) | int(ft.dwLowDateTime)


def snap_mem():
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(m)
    ok = bool(kernel32.GlobalMemoryStatusEx(ctypes.byref(m)))
    return {
        "ok": ok,
        "avail_phys_bytes": m.ullAvailPhys,
        "total_phys_bytes": m.ullTotalPhys,
        "avail_commit_bytes": m.ullAvailPageFile,
        "total_commit_bytes": m.ullTotalPageFile,
    }


def get_proc_creation_ft(handle: int) -> int:
    c, e, k, u = FILETIME(), FILETIME(), FILETIME(), FILETIME()
    if not kernel32.GetProcessTimes(ctypes.c_void_p(handle), ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)):
        return 0
    return ft_u64(c)


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).astimezone().isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run_cmd(cmd, cwd=None, timeout=300):
    t0 = time.monotonic()
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return p.returncode, round(time.monotonic() - t0, 3), p.stdout, p.stderr


def collect_events_and_wer(out_path: Path, sys_after: int, app_after: int, include_wer_detail: bool):
    ps_script = OUT_DIR / f"collect_events_{sys_after}_{app_after}.ps1"
    ps_code = rf"""$ErrorActionPreference = 'Stop'
$bootEv = Get-WinEvent -FilterHashtable @{{LogName='System'; ProviderName='Microsoft-Windows-Kernel-General'; Id=12}} -MaxEvents 1
[xml]$bootXml = $bootEv.ToXml()
$startNode = $bootXml.Event.EventData.Data | Where-Object {{ $_.Name -eq 'StartTime' }} | Select-Object -First 1
$startUtcStr = $startNode.'#text'
$startDt = [DateTime]::Parse($startUtcStr, [System.Globalization.CultureInfo]::InvariantCulture, [System.Globalization.DateTimeStyles]::RoundtripKind)
$startFt = $startDt.ToUniversalTime().ToFileTimeUtc()
$createdFt = $bootEv.TimeCreated.ToUniversalTime().ToFileTimeUtc()

$sysLatest = (Get-WinEvent -LogName System -MaxEvents 1).RecordId
$appLatest = (Get-WinEvent -LogName Application -MaxEvents 1).RecordId

$sysDiff = @()
try {{
    $evs = Get-WinEvent -LogName System -FilterXPath "*[System[(EventRecordID > {sys_after})]]" -ErrorAction SilentlyContinue
    foreach ($e in ($evs | Sort-Object RecordId)) {{
        $msg = if ($e.Message) {{ ($e.Message -replace "\r?\n", " ").Substring(0, [Math]::Min(240, ($e.Message -replace "\r?\n", " ").Length)) }} else {{ "" }}
        $sysDiff += [ordered]@{{ record_id = $e.RecordId; id = $e.Id; provider = $e.ProviderName; level = $e.LevelDisplayName; time_utc = $e.TimeCreated.ToUniversalTime().ToString("o"); message = $msg }}
    }}
}} catch {{}}

$appDiff = @()
try {{
    $evs = Get-WinEvent -LogName Application -FilterXPath "*[System[(EventRecordID > {app_after})]]" -ErrorAction SilentlyContinue
    foreach ($e in ($evs | Sort-Object RecordId)) {{
        $msg = if ($e.Message) {{ ($e.Message -replace "\r?\n", " ").Substring(0, [Math]::Min(240, ($e.Message -replace "\r?\n", " ").Length)) }} else {{ "" }}
        $appDiff += [ordered]@{{ record_id = $e.RecordId; id = $e.Id; provider = $e.ProviderName; level = $e.LevelDisplayName; time_utc = $e.TimeCreated.ToUniversalTime().ToString("o"); message = $msg }}
    }}
}} catch {{}}

$werDetails = @()
if ({'1' if include_wer_detail else '0'} -eq 1) {{
    try {{
        $wevs = Get-WinEvent -LogName Application -FilterXPath "*[System[(EventRecordID >= 46358) and (EventRecordID <= 46398) and (EventID = 1001)]]" -ErrorAction SilentlyContinue
        foreach ($e in ($wevs | Sort-Object RecordId)) {{
            $werDetails += [ordered]@{{
                record_id = $e.RecordId
                time_utc = $e.TimeCreated.ToUniversalTime().ToString("o")
                message_full = if ($e.Message) {{ $e.Message }} else {{ "" }}
            }}
        }}
    }} catch {{}}
}}

$pmodeText = (& powercfg.exe /getactivescheme) -join "`n"
$res = [ordered]@{{
    boot_record_id = $bootEv.RecordId
    boot_start_time_xml = $startUtcStr
    boot_start_filetime = $startFt
    boot_time_created_filetime = $createdFt
    system_latest_record = $sysLatest
    application_latest_record = $appLatest
    system_diff_count = $sysDiff.Count
    application_diff_count = $appDiff.Count
    system_diff = $sysDiff
    application_diff = $appDiff
    wer_1001_details = $werDetails
    power_scheme = $pmodeText.Trim()
}}
$jsonOut = $res | ConvertTo-Json -Depth 6
[System.IO.File]::WriteAllText($args[0], $jsonOut, [System.Text.UTF8Encoding]::new($false))
"""
    ps_script.write_bytes(b"\xef\xbb\xbf" + ps_code.encode("utf-8"))
    rc, dt, out, err = run_cmd([PS_EXE, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_script), str(out_path)])
    if rc != 0:
        return {"error": err.strip(), "rc": rc}
    return json.loads(out_path.read_text(encoding="utf-8"))


def sample_wddm_pid_gpu(pid: int):
    """Non-CIM PDH query for WDDM PID Dedicated/Shared memory. Never coerces missing values to 0."""
    ps_script = OUT_DIR / "sample_wddm_pid.ps1"
    ps_code = r"""param([int]$TargetPid, [string]$OutFile)
$ErrorActionPreference = 'SilentlyContinue'
$ded = $null
$shr = $null
$rawCount = 0
$errText = $null
try {
    $c = Get-Counter -Counter "\GPU Process Memory(pid_$TargetPid*)\Dedicated Usage", "\GPU Process Memory(pid_$TargetPid*)\Shared Usage" -ErrorAction Stop
    $rawCount = $c.CounterSamples.Count
    foreach ($s in $c.CounterSamples) {
        if ($s.Path -like "*dedicated usage*") {
            if ($null -eq $ded) { $ded = [int64]$s.CookedValue } else { $ded += [int64]$s.CookedValue }
        } elseif ($s.Path -like "*shared usage*") {
            if ($null -eq $shr) { $shr = [int64]$s.CookedValue } else { $shr += [int64]$s.CookedValue }
        }
    }
} catch {
    $errText = $_.Exception.Message
}
$obj = [ordered]@{
    timestamp = (Get-Date).ToUniversalTime().ToString("o")
    pid = $TargetPid
    dedicated_bytes = $ded
    shared_bytes = $shr
    sample_count = $rawCount
    error = $errText
}
[System.IO.File]::WriteAllText($OutFile, ($obj | ConvertTo-Json -Compress), [System.Text.UTF8Encoding]::new($false))
"""
    if not ps_script.exists():
        ps_script.write_bytes(b"\xef\xbb\xbf" + ps_code.encode("utf-8"))
    out_f = OUT_DIR / f"wddm_pid_{pid}_{int(time.time()*1000)}.json"
    rc, _, _, err = run_cmd([PS_EXE, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_script), str(pid), str(out_f)], timeout=15)
    if out_f.exists():
        try:
            data = json.loads(out_f.read_text(encoding="utf-8"))
            out_f.unlink(missing_ok=True)
            return data
        except Exception as exc:
            return {"pid": pid, "dedicated_bytes": None, "shared_bytes": None, "error": str(exc)}
    return {"pid": pid, "dedicated_bytes": None, "shared_bytes": None, "error": err.strip() or f"rc={rc}"}


def sample_adlx_once(tag: str):
    """Capture 1-2 lines from existing ADLX monitor if present; never modifies live monitor."""
    adlx = ADLX_EXE
    if not adlx.is_file():
        # Also check live B3 directory
        alt = LIVE_B3 / "evox2-adlx-gpu-monitor.exe"
        if alt.is_file():
            adlx = alt
        else:
            return {"available": False, "error": "adlx exe not found"}
    csv_out = OUT_DIR / f"adlx_{tag}.csv"
    try:
        p = subprocess.Popen([str(adlx), "--interval-ms", "500", "--duration-s", "2", "--output", str(csv_out)],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            out, err = p.communicate(timeout=8)
        except subprocess.TimeoutExpired:
            p.terminate()
            out, err = p.communicate(timeout=3)
        if csv_out.is_file():
            lines = csv_out.read_text(encoding="utf-8", errors="replace").splitlines()
            return {"available": True, "rc": p.returncode, "lines": lines[:10]}
        return {"available": True, "rc": p.returncode, "stdout": out[:500], "stderr": err[:500]}
    except Exception as exc:
        return {"available": False, "error": str(exc)}


def find_live_adapter_binding():
    for cand in [
        LIVE_B3 / "adapter-binding.json",
        Path(r"C:\llama-build\_logs\codex\hip-i3c3-b3\adapter-binding.json"),
        Path(r"C:\llama-build\_logs\codex\r4b2-live\adapter-binding.json"),
    ]:
        if cand.is_file():
            return cand
    # Search under C:\llama-build\_logs\codex for exact SHA match
    for p in Path(r"C:\llama-build\_logs\codex").rglob("adapter-binding.json"):
        if p.is_file() and sha256_file(p) == EXPECTED_BINDING_SHA:
            return p
    return None


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    summary = {
        "started_at": now_iso(),
        "status": "STARTED",
        "pre_mem": snap_mem(),
        "phase1_ro_qual": None,
        "phase2_limited_gpu": None,
    }

    # 1. Host preservation, events, WER 1001 detailed attribution
    _, _, w68_h, _ = run_cmd([GIT, "--no-optional-locks", "-C", str(W68), "rev-parse", "HEAD"])
    _, _, w68_st, _ = run_cmd([GIT, "--no-optional-locks", "-C", str(W68), "status", "--porcelain"])
    summary["w68"] = {"head": w68_h.strip(), "clean": w68_st.strip() == "", "matches_base": w68_h.strip() == W68_SHA}
    _, _, tl_out, _ = run_cmd(["tasklist.exe", "/fo", "csv", "/nh"])
    summary["competing_processes"] = [l for l in tl_out.splitlines() if any(k in l.lower() for k in ("llama", "evox2", "adlx", "hip", "rocm"))]

    ev_pre = collect_events_and_wer(OUT_DIR / "events-pre.json", 71495, 46398, include_wer_detail=True)
    summary["events_pre"] = {
        k: ev_pre.get(k) for k in (
            "boot_record_id", "boot_start_time_xml", "boot_start_filetime",
            "boot_time_created_filetime", "system_latest_record", "application_latest_record",
            "system_diff_count", "application_diff_count", "power_scheme", "error",
        )
    }
    summary["wer_1001_detail_count"] = len(ev_pre.get("wer_1001_details", []))

    # Locate live adapter-binding.json
    binding_path = find_live_adapter_binding()
    binding_sha = sha256_file(binding_path) if binding_path else None
    summary["live_adapter_binding"] = {
        "path": str(binding_path) if binding_path else None,
        "sha256": binding_sha,
        "matches_expected": (binding_sha == EXPECTED_BINDING_SHA),
    }

    # 2. Prepare isolated probe directories & copy verified TheRock DLLs byte-identical
    for d in (RO_PROBE_DIR, LIM_PROBE_DIR):
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True, exist_ok=True)

    dll_list = ["amdhip64_7.dll", "amd_comgr.dll", "rocm_kpack.dll"]
    dll_pins = {}
    for dll_name in dll_list:
        src = H3N_BIN / dll_name
        src_sha = sha256_file(src)
        dll_pins[dll_name] = {"src": str(src), "size": src.stat().st_size, "sha256": src_sha}
        for dst_dir in (RO_PROBE_DIR, LIM_PROBE_DIR):
            dst = dst_dir / dll_name
            shutil.copy2(src, dst)
            assert sha256_file(dst) == src_sha, f"Copy SHA mismatch for {dll_name}"
    summary["staged_dll_pins"] = dll_pins

    # 3. Build both probes + dumpbin transitive dependents
    ro_cpp = STAGE_DIR / "ro_gpu_qual_probe_r2.cpp"
    lim_cpp = STAGE_DIR / "evox2_limited_gpu_probe_r2.cpp"
    ro_exe = RO_PROBE_DIR / "ro_gpu_qual_probe.exe"
    lim_exe = LIM_PROBE_DIR / "evox2-limited-gpu-probe.exe"

    bat_path = OUT_DIR / "build_probes_r2.bat"
    bat_lines = [
        "@echo off",
        "setlocal",
        f'call "{VSDEVCMD}" -arch=x64 -host_arch=x64',
        "if errorlevel 1 exit /b 11",
        f'"{CLANG_CXX}" -std=c++17 -O2 -D__HIP_PLATFORM_AMD__=1 -DNOMINMAX -DWIN32_LEAN_AND_MEAN -D_WIN32_WINNT=0x0A00 -DWINVER=0x0A00 -I"{ROCM_ROOT}\\include" "{ro_cpp}" -o "{ro_exe}" -ldxgi -lpsapi',
        "if errorlevel 1 exit /b 12",
        f'"{CLANG_CXX}" -std=c++17 -O2 -D__HIP_PLATFORM_AMD__=1 -DNOMINMAX -DWIN32_LEAN_AND_MEAN -D_WIN32_WINNT=0x0A00 -DWINVER=0x0A00 -I"{ROCM_ROOT}\\include" "{lim_cpp}" -o "{lim_exe}" -ldxgi -lpsapi',
        "if errorlevel 1 exit /b 13",
        f'dumpbin /dependents "{ro_exe}" > "{OUT_DIR}\\dumpbin_ro_probe_r2.txt"',
        f'dumpbin /dependents "{lim_exe}" > "{OUT_DIR}\\dumpbin_limited_probe_r2.txt"',
        f'dumpbin /dependents "{H3N_BIN}\\amdhip64_7.dll" > "{OUT_DIR}\\dumpbin_amdhip64_7.txt"',
        f'dumpbin /dependents "{H3N_BIN}\\amd_comgr.dll" > "{OUT_DIR}\\dumpbin_amd_comgr.txt"',
        f'dumpbin /dependents "{H3N_BIN}\\rocm_kpack.dll" > "{OUT_DIR}\\dumpbin_rocm_kpack.txt"',
        "exit /b 0",
    ]
    bat_path.write_text("\r\n".join(bat_lines) + "\r\n", encoding="ascii")
    brc, bdt, bout, berr = run_cmd(["cmd.exe", "/c", str(bat_path)])
    (OUT_DIR / "build_probes_r2.stdout.log").write_text(bout, encoding="utf-8")
    (OUT_DIR / "build_probes_r2.stderr.log").write_text(berr, encoding="utf-8")
    summary["build_probes_r2"] = {"rc": brc, "elapsed_s": bdt}

    if brc != 0:
        summary["status"] = f"HOLD_BUILD_FAIL_{brc}"
        finalize(summary)
        sys.exit(1)

    summary["ro_probe_exe"] = {"size": ro_exe.stat().st_size, "sha256": sha256_file(ro_exe)}
    summary["limited_probe_exe"] = {
        "size": lim_exe.stat().st_size,
        "sha256": sha256_file(lim_exe),
        "no_direct_amdhip": ("amdhip64" not in (OUT_DIR / "dumpbin_limited_probe_r2.txt").read_text(encoding="utf-8", errors="replace").lower()),
    }

    # 4. PHASE 1: Read-only HIP/DXGI/D3D12 API qualification
    prc, pdt, pout, perr = run_cmd([str(ro_exe), str(EXPECTED_LUID_HIGH), str(EXPECTED_LUID_LOW), EXPECTED_BDF], cwd=str(RO_PROBE_DIR))
    (OUT_DIR / "ro_gpu_qual_probe_r2.stdout.json").write_text(pout, encoding="utf-8")
    (OUT_DIR / "ro_gpu_qual_probe_r2.stderr.log").write_text(perr, encoding="utf-8")

    ro_json = None
    ro_pass = False
    ro_reasons = []
    try:
        ro_json = json.loads(pout)
    except Exception as exc:
        ro_reasons.append(f"json_parse_error:{exc}")

    if prc != 0:
        ro_reasons.append(f"nonzero_exit:{prc}")
    if ro_json:
        hip = ro_json.get("hip", {})
        dxgi = ro_json.get("dxgi", {})
        d3d12 = ro_json.get("d3d12", {})
        if not ro_json.get("set_default_dll_dirs_ok"):
            ro_reasons.append("set_default_dll_dirs_failed")
        if not ro_json.get("qualification_ok"):
            ro_reasons.append("qualification_ok_false")
        if not hip.get("dll_loaded") or hip.get("load_error") != 0:
            ro_reasons.append(f"hip_dll_load_err:{hip.get('load_error')}")
        if not (hip.get("rc_runtime_version") == 0 and isinstance(hip.get("runtime_version"), int) and hip["runtime_version"] > 0):
            ro_reasons.append("hip_runtime_version_invalid")
        if not (hip.get("device_count") == 1 and hip.get("active_device") == 0):
            ro_reasons.append("hip_device_ordinal_invalid")
        if not (hip.get("pci_bus_id_norm") == EXPECTED_BDF):
            ro_reasons.append(f"hip_bdf_mismatch:{hip.get('pci_bus_id_norm')}")
        if not (isinstance(hip.get("mem_free"), int) and isinstance(hip.get("mem_total"), int) and 0 < hip["mem_total"] and hip["mem_free"] <= hip["mem_total"]):
            ro_reasons.append("hip_mem_info_invalid")
        if not (d3d12.get("node_count") == 1 and dxgi.get("adapter_luid_low") == EXPECTED_LUID_LOW and dxgi.get("vendor_id") == 0x1002):
            ro_reasons.append("dxgi_or_d3d12_mismatch")
        # Check loaded amdhip64_7.dll path is inside RO_PROBE_DIR and SHA matches pin
        loaded_hip_path = Path(hip.get("dll_path", "")) if hip.get("dll_path") else None
        if not loaded_hip_path or loaded_hip_path.parent.resolve() != RO_PROBE_DIR.resolve() or sha256_file(loaded_hip_path) != dll_pins["amdhip64_7.dll"]["sha256"]:
            ro_reasons.append("loaded_hip_dll_pin_mismatch")

    ro_pass = (len(ro_reasons) == 0)
    summary["phase1_ro_qual"] = {
        "rc": prc,
        "elapsed_s": pdt,
        "pass": ro_pass,
        "reasons": ro_reasons,
        "hip_runtime_version": ro_json.get("hip", {}).get("runtime_version") if ro_json else None,
        "hip_bdf": ro_json.get("hip", {}).get("pci_bus_id_norm") if ro_json else None,
        "hip_mem_free": ro_json.get("hip", {}).get("mem_free") if ro_json else None,
        "hip_mem_total": ro_json.get("hip", {}).get("mem_total") if ro_json else None,
    }

    # Gate before Phase 2
    pre_ok = (
        ro_pass
        and summary["w68"]["matches_base"] and summary["w68"]["clean"]
        and len(summary["competing_processes"]) == 0
        and ev_pre.get("boot_start_filetime") == EXPECTED_BOOT_START_FT
        and summary["live_adapter_binding"]["matches_expected"]
        and summary["limited_probe_exe"]["no_direct_amdhip"]
    )
    if not pre_ok:
        summary["status"] = "HOLD_PHASE1_OR_PREGATE"
        finalize(summary)
        sys.exit(0 if ro_pass else 1)

    # 5. PHASE 2: Conditional 64 MiB limited GPU allocation test (1 attempt ONLY, NO retry)
    run_id = secrets.token_hex(16)
    prefix = f"Local\\Evox2I3Load-{run_id}"
    capsule = {
        "schema": 1,
        "scope": "limited-gpu-probe",
        "profile": "limited-gpu-64mib",
        "run_id": run_id,
        "alloc_bytes": ALLOC_BYTES,
        "max_allocations": 1,
        "hold_ms": HOLD_MS,
        "wall_ms": WALL_MS,
        "heartbeat_ms": HEARTBEAT_MS,
        "ram_floor_bytes": RAM_FLOOR,
        "commit_floor_bytes": COMMIT_FLOOR,
        "budget_floor_bytes": BUDGET_FLOOR,
        "hip_runtime_version": ro_json["hip"]["runtime_version"],
        "gpu_binding": {
            "hip_bdf": EXPECTED_BDF,
            "adapter_luid_high": EXPECTED_LUID_HIGH,
            "adapter_luid_low": EXPECTED_LUID_LOW,
            "node_index": 0,
            "node_mask": 1,
            "vendor_id": 0x1002,
            "boot_filetime": EXPECTED_BOOT_START_FT,
            "binding_sha256": EXPECTED_BINDING_SHA,
        },
        "pins": {
            str(lim_exe): summary["limited_probe_exe"]["sha256"],
            **{str(LIM_PROBE_DIR / k): v["sha256"] for k, v in dll_pins.items()},
        },
    }
    (OUT_DIR / "limited-gpu-capsule.json").write_text(json.dumps(capsule, indent=2), encoding="utf-8")

    # Pre-run host samples
    adlx_pre = sample_adlx_once("pre")
    mem_pre_p2 = snap_mem()
    sys_cursor_before_p2 = ev_pre["system_latest_record"]
    app_cursor_before_p2 = ev_pre["application_latest_record"]

    # Create named events (must be brand new)
    CreateEventW = kernel32.CreateEventW
    CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_bool, ctypes.c_wchar_p]
    CreateEventW.restype = ctypes.c_void_p
    SetEvent = kernel32.SetEvent
    SetEvent.argtypes = [ctypes.c_void_p]
    SetEvent.restype = ctypes.c_bool
    CloseHandle = kernel32.CloseHandle
    CloseHandle.argtypes = [ctypes.c_void_p]
    CloseHandle.restype = ctypes.c_bool
    OpenEventW = kernel32.OpenEventW
    OpenEventW.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_wchar_p]
    OpenEventW.restype = ctypes.c_void_p

    h_start = CreateEventW(None, True, False, prefix + "-start")
    err_s = ctypes.get_last_error()
    h_stop = CreateEventW(None, True, False, prefix + "-stop")
    err_p = ctypes.get_last_error()
    h_beat = CreateEventW(None, False, False, prefix + "-heartbeat")
    err_b = ctypes.get_last_error()
    if not (h_start and h_stop and h_beat) or any(e == 183 for e in (err_s, err_p, err_b)):
        summary["status"] = "HOLD_EVENT_CREATE_FAIL"
        finalize(summary)
        sys.exit(1)

    argv = [
        str(lim_exe),
        str(ALLOC_BYTES),
        str(HOLD_MS),
        str(WALL_MS),
        str(HEARTBEAT_MS),
        str(RAM_FLOOR),
        str(COMMIT_FLOOR),
        str(BUDGET_FLOOR),
        EXPECTED_BDF,
        str(EXPECTED_LUID_HIGH),
        str(EXPECTED_LUID_LOW),
        prefix,
    ]
    t_p2 = time.monotonic()
    proc = subprocess.Popen(argv, cwd=str(LIM_PROBE_DIR), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    child_pid = proc.pid
    child_creation_ft = get_proc_creation_ft(int(proc._handle))

    # Read first line (probe_ready) and verify PID/creation_filetime before signaling start
    raw_lines = []
    ready_line = proc.stdout.readline()
    raw_lines.append(ready_line)
    ready_ok = False
    try:
        r_obj = json.loads(ready_line)
        ready_ok = (r_obj.get("phase") == "probe_ready" and r_obj.get("pid") == child_pid and r_obj.get("creation_filetime") == child_creation_ft)
    except Exception:
        ready_ok = False

    stop_hb = threading.Event()
    hb_sent = 0
    pid_gpu_samples = []
    host_mem_during = []

    def hb_and_monitor_loop():
        nonlocal hb_sent
        while not stop_hb.is_set():
            SetEvent(ctypes.c_void_p(h_beat))
            hb_sent += 1
            host_mem_during.append({"t_s": round(time.monotonic() - t_p2, 3), **snap_mem()})
            if hb_sent in (2, 5, 8):
                pid_gpu_samples.append(sample_wddm_pid_gpu(child_pid))
            stop_hb.wait(0.5)

    if ready_ok:
        SetEvent(ctypes.c_void_p(h_beat))
        hb_sent += 1
        SetEvent(ctypes.c_void_p(h_start))
        t_mon = threading.Thread(target=hb_and_monitor_loop, daemon=True)
        t_mon.start()
        for line in proc.stdout:
            raw_lines.append(line)
        try:
            child_rc = proc.wait(timeout=35)
        except subprocess.TimeoutExpired:
            SetEvent(ctypes.c_void_p(h_stop))
            proc.terminate()
            child_rc = proc.wait(timeout=5)
        stop_hb.set()
        t_mon.join(timeout=5)
        child_stderr = proc.stderr.read()
    else:
        SetEvent(ctypes.c_void_p(h_stop))
        child_rc = proc.wait(timeout=5)
        child_stderr = proc.stderr.read()

    # Release named events & verify cleanup
    CloseHandle(ctypes.c_void_p(h_start))
    CloseHandle(ctypes.c_void_p(h_stop))
    CloseHandle(ctypes.c_void_p(h_beat))
    ev_cleanup_ok = all(OpenEventW(0x00100000, False, prefix + suf) in (0, None) for suf in ("-start", "-stop", "-heartbeat"))

    # Recovery window >= 5 seconds (5.5s, 1s intervals)
    recovery_samples = []
    for i in range(6):
        time.sleep(1.0)
        recovery_samples.append({"sec": i + 1, **snap_mem()})
    adlx_post = sample_adlx_once("post")
    _, _, tl_post, _ = run_cmd(["tasklist.exe", "/fo", "csv", "/nh"])
    residual_post = [l for l in tl_post.splitlines() if any(k in l.lower() for k in ("llama", "evox2", "adlx", "hip", "rocm"))]
    ev_post = collect_events_and_wer(OUT_DIR / "events-post.json", sys_cursor_before_p2, app_cursor_before_p2, include_wer_detail=False)

    (OUT_DIR / "limited-probe.jsonl").write_text("".join(raw_lines), encoding="utf-8")
    (OUT_DIR / "limited-probe.stderr.log").write_text(child_stderr, encoding="utf-8")

    parsed_events = []
    for ln in raw_lines:
        ln = ln.strip()
        if ln:
            try:
                parsed_events.append(json.loads(ln))
            except Exception as exc:
                parsed_events.append({"parse_error": str(exc), "raw": ln})

    valid_pid_gpu = [s for s in pid_gpu_samples if s.get("dedicated_bytes") is not None and s.get("shared_bytes") is not None]
    p2_data = {
        "run_id": run_id,
        "child_pid": child_pid,
        "child_creation_filetime": child_creation_ft,
        "ready_handshake_ok": ready_ok,
        "child_exit_code": child_rc,
        "elapsed_s": round(time.monotonic() - t_p2, 3),
        "heartbeats_sent": hb_sent,
        "events_cleaned_up": ev_cleanup_ok,
        "residual_processes_post": residual_post,
        "mem_pre": mem_pre_p2,
        "host_mem_during": host_mem_during,
        "recovery_samples_5s": recovery_samples,
        "pid_gpu_samples": pid_gpu_samples,
        "pid_gpu_status": "verified" if valid_pid_gpu else "unverified",
        "adlx_pre": adlx_pre,
        "adlx_post": adlx_post,
        "events_post_diff": {
            "system_diff_count": ev_post.get("system_diff_count"),
            "application_diff_count": ev_post.get("application_diff_count"),
            "system_latest_record": ev_post.get("system_latest_record"),
            "application_latest_record": ev_post.get("application_latest_record"),
        },
        "probe_events": parsed_events,
    }
    (OUT_DIR / "phase2-limited-gpu.json").write_text(json.dumps(p2_data, indent=2), encoding="utf-8")
    summary["phase2_limited_gpu"] = {
        "run_id": run_id,
        "ready_handshake_ok": ready_ok,
        "child_exit_code": child_rc,
        "heartbeats_sent": hb_sent,
        "events_cleaned_up": ev_cleanup_ok,
        "residual_count": len(residual_post),
        "pid_gpu_status": p2_data["pid_gpu_status"],
        "events_post_sys_diff": ev_post.get("system_diff_count"),
        "events_post_app_diff": ev_post.get("application_diff_count"),
    }
    summary["status"] = "B1_2C_ALL_PASS" if (ready_ok and child_rc == 0 and ev_cleanup_ok and len(residual_post) == 0) else "B1_2C_PHASE2_CHECK"
    finalize(summary)
    sys.exit(0 if summary["status"] == "B1_2C_ALL_PASS" else 1)


def finalize(summary):
    summary["post_mem"] = snap_mem()
    summary["finished_at"] = now_iso()
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    if OUT_ZIP.exists():
        OUT_ZIP.unlink()
    with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(OUT_DIR.rglob("*")):
            if f.is_file():
                zf.write(f, f.relative_to(OUT_DIR).as_posix())
    print(json.dumps({
        "status": summary["status"],
        "w68": summary.get("w68"),
        "live_adapter_binding": summary.get("live_adapter_binding"),
        "phase1_ro_qual": summary.get("phase1_ro_qual"),
        "phase2_limited_gpu": summary.get("phase2_limited_gpu"),
    }, indent=2))


if __name__ == "__main__":
    main()
