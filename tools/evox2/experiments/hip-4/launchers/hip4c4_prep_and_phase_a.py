#!/usr/bin/env python3
"""HIP-4C-4: precheck -> stage r4c4\run -> Test-Evox2RuntimeArtifacts -> PlanOnly/DryRun -> Phase A short inference."""
import hashlib
import json
import os
import shutil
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

CANDIDATE_DLL = Path(r"C:\llama-build\automation\w4c2\build-h4c2\bin\Release\ggml-hip.dll")
CANDIDATE_DLL_SHA = "fe2c085b9594aecfefb7caebc1c3f8487aef97079cde1fc843d9c58731a7d351"
CANDIDATE_DLL_SIZE = 80095232
H3N_DLL_SHA = "0011aa3b85dd62cd117a65789e00a1156b70388c312f88bbf5495caeefbb0d37"
LLAMA_CLI_SHA = "aeb4a42e8f35c8139a3845d6deae5e97fa2e5297819f5a073db632adc902d36d"
MODEL_PATH = Path(r"C:\llama\models\agentionai\Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf")
MODEL_SIZE = 93484237760
MODEL_SHA = "552a7a162f6a620c3aa0850d070086bc2b95094e0a4e8b860694c7f212cb59d8"
IN32_PATH = Path(r"C:\llama\inputs\qwen38\nlp-survey-paper-japanese\long-input-abstract-out\data\nlp-survey-ch3-d3-b1.txt")
IN32_SHA = "1709ebfd6f2e005d94af03fe7029e8d4d87f66ba1a22a226d9f63da6a003b601"
IN64_PATH = Path(r"C:\llama\inputs\qwen38\nlp-survey-paper-japanese\long-input-abstract-out\data\nlp-survey-ch3-d7-b1.txt")
IN64_SHA = "2c06456c13b9b2b60292742bbff116d234805bfe88ce5765a83721c3ce2d4751"

H3N_RELEASE = Path(r"C:\llama-build\automation\w68\build-h3n\bin\Release")
R4C4_RUN = Path(r"C:\llama-build\automation\r4c4\run")
STAGE = Path(r"C:\llama-build\_logs\codex\hip4c4-stage")
HIP4B3_SYS_CURSOR = 71850
HIP4B3_APP_CURSOR = 46767

ENV_KEYS = [
    "HIP_VISIBLE_DEVICES", "ROCR_VISIBLE_DEVICES", "CUDA_VISIBLE_DEVICES", "GPU_DEVICE_ORDINAL",
    "HSA_OVERRIDE_GFX_VERSION", "GGML_CUDA_DEVICES", "HIP_LAUNCH_BLOCKING", "AMD_SERIALIZE_COPY",
    "GGML_CUDA_CUBLAS_COMPUTE_TYPE", "GGML_CUDA_ENABLE_UNIFIED_MEMORY", "GGML_CUDA_POOL_DEBUG",
    "GGML_BACKEND_PATH", "GGML_HIP_FAST_TG_PROFILE",
    "GGML_HIP_FAST_TG_DIRECT_DOT", "GGML_HIP_FAST_TG_DIRECT_DOT_LOG",
]

EXPECTED_MARKER = "ggml_hip: FAST TG direct dot dispatched (K=640 M=2560 E=512 slots=10 T=1)"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run_cmd(cmd, cwd=None, timeout=600):
    t0 = time.time()
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return p.returncode, round(time.time() - t0, 3), p.stdout, p.stderr


def main() -> int:
    STAGE.mkdir(parents=True, exist_ok=True)
    pre_fail = []
    pre = {"checks": {}, "failures": pre_fail, "go": False}

    # 1. System / boot / P-MODE / PS 5.1 AST
    ps_pre = STAGE / "_precheck.ps1"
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
$pe = $null; $tk = $null
[void][System.Management.Automation.Language.Parser]::ParseFile('C:\llama-build\_logs\codex\hip4c4-stage\r4c4_phase_a_short.ps1', [ref]$tk, [ref]$pe)
$astErrs = @($pe | ForEach-Object {{ $_.Message }})
@{{
  boot = @{{ record_id = [int64]$bootEv.RecordId; start_filetime = [int64]$startDt.ToFileTimeUtc() }}
  pmode = $pm; procs = $procs; sysErr = $sysErr; appErr = $appErr; astErrs = $astErrs
}} | ConvertTo-Json -Depth 5
""".encode("utf-8"))
    rc, _, out, err = run_cmd(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File", str(ps_pre)], timeout=45)
    sys_info = json.loads(out) if rc == 0 and out.strip().startswith("{") else {"err": err}
    pre["checks"]["system"] = sys_info
    if rc != 0 or sys_info.get("boot", {}).get("record_id") != EXPECTED_BOOT_RECORD or sys_info.get("boot", {}).get("start_filetime") != EXPECTED_BOOT_FILETIME:
        pre_fail.append("boot_mismatch")
    pm = sys_info.get("pmode") or {}
    if not pm.get("ProbeSucceeded") or pm.get("Mode") != "Performance" or pm.get("MethodId") != 2:
        pre_fail.append("pmode_failed")
    if sys_info.get("procs") or sys_info.get("sysErr") or sys_info.get("appErr") or sys_info.get("astErrs"):
        pre_fail.append("sys_or_ast_failed")

    # 2. Probe check (require >= 95 GiB HIP free & DXGI LOCAL slack for 93.5 GB model + KV)
    if sha256_file(RO_PROBE_PATH) != RO_PROBE_SHA:
        pre_fail.append("ro_probe_sha_mismatch")
    else:
        prc, _, pout, _ = run_cmd([str(RO_PROBE_PATH), str(EXPECTED_LUID_HIGH), str(EXPECTED_LUID_LOW), EXPECTED_BDF], cwd=str(RO_PROBE_PATH.parent), timeout=30)
        ro = json.loads(pout) if pout.strip().startswith("{") else {}
        pre["checks"]["ro_probe"] = {"rc": prc, "data": ro}
        if prc != 0 or not ro.get("qualification_ok"):
            pre_fail.append("ro_probe_failed")
        else:
            dx = ro["dxgi"]["local_before"]
            hb = ro["host_memory_before"]
            dx_slack = int(dx["budget"]) - int(dx["current_usage"])
            hip_free = int(ro["hip"]["mem_free"])
            if dx_slack < 95 * 1024**3 or hip_free < 95 * 1024**3:
                pre_fail.append(f"gpu_mem_insufficient_for_model:dx={dx_slack},hip={hip_free}")
            if int(hb["avail_phys"]) < 16 * 1024**3 or int(hb["avail_commit"]) < 16 * 1024**3:
                pre_fail.append("host_mem_low")

    # 3. Verify model, inputs, candidate DLL, and r4c4 state
    already_staged = R4C4_RUN.exists() and (STAGE / "RUNTIME-PINS.tsv").exists()
    if R4C4_RUN.parent.exists() and not already_staged:
        pre_fail.append("r4c4_already_exists_without_pins")
    if not CANDIDATE_DLL.exists() or CANDIDATE_DLL.stat().st_size != CANDIDATE_DLL_SIZE or sha256_file(CANDIDATE_DLL) != CANDIDATE_DLL_SHA:
        pre_fail.append("candidate_dll_mismatch")
    if not IN32_PATH.exists() or sha256_file(IN32_PATH) != IN32_SHA:
        pre_fail.append("in32_mismatch")
    if not IN64_PATH.exists() or sha256_file(IN64_PATH) != IN64_SHA:
        pre_fail.append("in64_mismatch")
    if not MODEL_PATH.exists() or MODEL_PATH.stat().st_size != MODEL_SIZE or os.path.islink(MODEL_PATH):
        pre_fail.append("model_stat_mismatch")
    else:
        prev_pre = STAGE / "hip4c4_precheck.json"
        if prev_pre.exists():
            prev_d = json.loads(prev_pre.read_text(encoding="utf-8"))
            if prev_d.get("go") and prev_d.get("checks", {}).get("model", {}).get("sha256") == MODEL_SHA:
                pre["checks"]["model"] = prev_d["checks"]["model"]
        if "model" not in pre["checks"]:
            print("Hashing 93.5 GB model...", flush=True)
            m_sha = sha256_file(MODEL_PATH)
            pre["checks"]["model"] = {"size": MODEL_PATH.stat().st_size, "sha256": m_sha}
            if m_sha != MODEL_SHA:
                pre_fail.append(f"model_sha_mismatch:{m_sha}")

    env_snap = {k: os.environ.get(k) for k in ENV_KEYS}
    pre["checks"]["env_vars"] = env_snap
    if any(v is not None for v in env_snap.values()):
        pre_fail.append("non_null_env")

    pre["go"] = (len(pre_fail) == 0)
    (STAGE / "hip4c4_precheck.json").write_text(json.dumps(pre, indent=2), encoding="utf-8")
    print(json.dumps({"go": pre["go"], "failures": pre_fail}, indent=2), flush=True)
    if not pre["go"]:
        return 1

    # 4. Stage C:\llama-build\automation\r4c4\run from h3n Release + replace ggml-hip.dll
    print("=== STAGING r4c4\\run ===", flush=True)
    R4C4_RUN.mkdir(parents=True, exist_ok=True)
    pin_rows = ["Category\tRelPath\tBytes\tSourceSha256\tStagedSha256\tMatch"]
    for src in sorted(H3N_RELEASE.rglob("*")):
        if src.is_dir():
            continue
        rel = src.relative_to(H3N_RELEASE).as_posix()
        dst = R4C4_RUN / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if rel.lower() == "ggml-hip.dll":
            shutil.copy2(CANDIDATE_DLL, dst)
            s_sha = CANDIDATE_DLL_SHA
            cat = "candidate-direct-dot-hip-dll"
        elif rel.lower() == "evox2-build.json":
            bj = json.loads(src.read_text(encoding="utf-8-sig"))
            def patch_hip_entry(obj):
                if isinstance(obj, dict):
                    if obj.get("Name", "").lower() == "ggml-hip.dll" or obj.get("RelativePath", "").lower() == "ggml-hip.dll":
                        if "Sha256" in obj: obj["Sha256"] = CANDIDATE_DLL_SHA
                        if "Bytes" in obj: obj["Bytes"] = CANDIDATE_DLL_SIZE
                        if "LengthBytes" in obj: obj["LengthBytes"] = CANDIDATE_DLL_SIZE
                    for k, v in obj.items():
                        if isinstance(k, str) and k.lower() == "ggml-hip.dll" and isinstance(v, dict):
                            if "Sha256" in v: v["Sha256"] = CANDIDATE_DLL_SHA
                            if "Bytes" in v: v["Bytes"] = CANDIDATE_DLL_SIZE
                            if "LengthBytes" in v: v["LengthBytes"] = CANDIDATE_DLL_SIZE
                        else:
                            patch_hip_entry(v)
                elif isinstance(obj, list):
                    for item in obj:
                        patch_hip_entry(item)
            patch_hip_entry(bj)
            dst.write_text(json.dumps(bj, indent=2), encoding="utf-8")
            s_sha = sha256_file(dst)
            cat = "r4c4-updated-build-manifest"
        else:
            shutil.copy2(src, dst)
            s_sha = sha256_file(src)
            cat = "h3n-release-runtime"
        d_sha = sha256_file(dst)
        d_sz = dst.stat().st_size
        ok = (s_sha == d_sha)
        pin_rows.append(f"{cat}\t{rel}\t{d_sz}\t{s_sha}\t{d_sha}\t{ok}")
        if not ok:
            print(f"HOLD: staging copy mismatch on {rel}", file=sys.stderr)
            return 1
    (STAGE / "RUNTIME-PINS.tsv").write_text("\n".join(pin_rows) + "\n", encoding="utf-8")
    if sha256_file(R4C4_RUN / "llama-cli.exe") != LLAMA_CLI_SHA:
        print("HOLD: llama-cli.exe SHA mismatch", file=sys.stderr)
        return 1

    # 5. Test-Evox2RuntimeArtifacts + llama-cli --version / --list-devices
    ps_rt = STAGE / "_verify_r4c4_rt.ps1"
    ps_rt.write_bytes(b"\xef\xbb\xbf" + r"""$ErrorActionPreference = 'Stop'
Import-Module 'C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\lib\Evox2.Common.psm1' -Force
$manifest = Get-Content -LiteralPath 'C:\llama-build\automation\r4c4\run\evox2-build.json' -Raw | ConvertFrom-Json
$rt = Test-Evox2RuntimeArtifacts -Executable 'C:\llama-build\automation\r4c4\run\llama-cli.exe' -Manifest $manifest
@{ Status = $rt.Status; IssueCount = @($rt.Issues).Count; Issues = @($rt.Issues) } | ConvertTo-Json -Depth 4
""".encode("utf-8"))
    rc, _, out, err = run_cmd(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File", str(ps_rt)], timeout=30)
    rt_info = json.loads(out) if rc == 0 and out.strip().startswith("{") else {"err": err}
    (STAGE / "r4c4_runtime_artifacts.json").write_text(json.dumps(rt_info, indent=2), encoding="utf-8")
    if rc != 0 or rt_info.get("Status") != "Verified" or rt_info.get("IssueCount", 1) != 0:
        print(f"HOLD: Test-Evox2RuntimeArtifacts failed: {rt_info}", file=sys.stderr)
        return 1

    rc_v, _, out_v, err_v = run_cmd([str(R4C4_RUN / "llama-cli.exe"), "--version"], cwd=str(R4C4_RUN), timeout=30)
    rc_d, _, out_d, err_d = run_cmd([str(R4C4_RUN / "llama-cli.exe"), "--list-devices"], cwd=str(R4C4_RUN), timeout=30)
    (STAGE / "r4c4_cli_version.txt").write_text(out_v + err_v, encoding="utf-8")
    (STAGE / "r4c4_cli_devices.txt").write_text(out_d + err_d, encoding="utf-8")
    if rc_v != 0 or rc_d != 0 or "ROCm0" not in out_d:
        print("HOLD: llama-cli --version or --list-devices failed", file=sys.stderr)
        return 1

    # 6. Phase B PlanOnly verification (Invoke-BenchmarkMatrix.ps1 -PlanOnly)
    print("=== PHASE B PlanOnly ===", flush=True)
    matrix_ps = r"C:\llama-build\automation\llama.cpp-evox2-windows\tools\evox2\benchmark\Invoke-BenchmarkMatrix.ps1"
    rc_m, _, out_m, err_m = run_cmd([
        "powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
        "-File", matrix_ps,
        "-LocalConfig", str(STAGE / "r4c4_local_matrix.psd1"),
        "-Plan", str(STAGE / "r4c4_matrix_32k_64k.psd1"),
        "-PlanOnly",
    ], timeout=60)
    (STAGE / "phase_b_planonly.txt").write_text(out_m + ("\nSTDERR:\n" + err_m if err_m else ""), encoding="utf-8")
    if rc_m != 0:
        print(f"HOLD: -PlanOnly failed rc={rc_m}", file=sys.stderr)
        return 1

    # 7. Phase A: Short inference + dispatch proof
    print("=== PHASE A: Short Inference & Dispatch Proof ===", flush=True)
    rc_a, dt_a, out_a, err_a = run_cmd([
        "powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
        "-File", str(STAGE / "r4c4_phase_a_short.ps1"),
    ], timeout=600)
    (STAGE / "phase_a_launcher.stdout.log").write_text(out_a, encoding="utf-8")
    (STAGE / "phase_a_launcher.stderr.log").write_text(err_a, encoding="utf-8")
    print(out_a.strip(), flush=True)
    if rc_a != 0:
        print(f"HOLD: Phase A launcher failed rc={rc_a} {err_a[:300]}", file=sys.stderr)
        return 1

    pa_sum = json.loads((STAGE / "phase_a_short_summary.json").read_text(encoding="utf-8-sig"))
    run_dir = Path(pa_sum["latest_run_dir"])
    stderr_txt = (run_dir / "stderr.log").read_text(encoding="utf-8", errors="replace")
    stdout_txt = (run_dir / "stdout.log").read_text(encoding="utf-8", errors="replace")
    marker_cnt = stderr_txt.count(EXPECTED_MARKER)
    print(f"Phase A run_dir={run_dir} marker_cnt={marker_cnt} elapsed_s={dt_a}", flush=True)
    if marker_cnt != 1 or not stdout_txt.strip():
        print(f"HOLD: Phase A dispatch marker_cnt={marker_cnt}", file=sys.stderr)
        return 1

    print("PHASE_A_AND_PLAN_PASS", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
