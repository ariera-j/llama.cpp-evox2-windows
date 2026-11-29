#!/usr/bin/env python3
"""HIP-3D serial GPU validation supervisor for FP3 GET_ROWS (ThinkPad controller side).

Derived from the HIP-2E-4 unpinned supervisor. Executes pre-suite audit and runs
each of the 9 pinned HIP-3 cases serially over independent SSH invocations with
a strict 60s execution deadline, PID/StartTime tracking, inter-case resource/event
recovery checks, incremental summary persistence, remote vs collected SHA-256
verification for all 36 original logs, and post-collection report re-evaluation.
"""

from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

SSH_HOST = "evox2-runner@192.168.240.38"
SSH_KEY = "/home/antigravity/.ssh/id_ed25519_evox2"
SSH_OPTIONS: List[str] = [
    "-F", "/dev/null",
    "-o", "BatchMode=yes",
    "-o", "ControlMaster=no",
    "-o", "ControlPath=none",
    "-o", "StrictHostKeyChecking=yes",
    "-o", "IdentitiesOnly=yes",
    "-o", "ForwardAgent=no",
    "-i", SSH_KEY,
]

DEFAULT_HANDOFF_JSON_PATH = (
    Path(__file__).resolve().parent.parent / "hip3c" / "hip3d-handoff-20261129.json"
)

NUMERICAL_CASES: List[str] = [
    "3",
    "3-X",
    "4",
    "4-V",
    "S-FP3-ID-CPU",
    "S-FP3-ID-PIN",
]
NON_NUMERICAL_CASES: List[str] = [
    "N-FP3-META",
    "N-FP3-BUF",
    "S-FP3-PIN-REJECT",
]
CASES: List[str] = NUMERICAL_CASES + NON_NUMERICAL_CASES

EXPECTED_REF_SHA256: Dict[str, str] = {
    "3": "0693cf78b3b6fa966ecad22937900dbd21e390c00acba198f35d80cb9ebdc24a",
    "3-X": "07fcc077e308a91928559cd1d834a26ec0d4de4053d0cb4db85cb2c1a8d86f26",
    "4": "6e5a0a0fae91e6bcfe5744e327ecd6149b30aacb64a59132541e29a1b1f307df",
    "4-V": "6e5a0a0fae91e6bcfe5744e327ecd6149b30aacb64a59132541e29a1b1f307df",
    "S-FP3-ID-CPU": "6e5a0a0fae91e6bcfe5744e327ecd6149b30aacb64a59132541e29a1b1f307df",
    "S-FP3-ID-PIN": "6e5a0a0fae91e6bcfe5744e327ecd6149b30aacb64a59132541e29a1b1f307df",
}

EXPECTED_ROUTE: Dict[str, Dict[str, Any]] = {
    "3": {
        "backend": "ROCm0", "weight": "ROCm0", "index": "ROCm0->ROCm0", "dst": "ROCm0",
        "split_copy": 0, "weight_offset": 0, "index_offset": 0, "index_span": 12,
        "compute": 1, "ops": 1, "kernels": 1,
    },
    "3-X": {
        "backend": "ROCm0", "weight": "ROCm0", "index": "ROCm0->ROCm0", "dst": "ROCm0",
        "split_copy": 0, "weight_offset": 0, "index_offset": 0, "index_span": 512,
        "compute": 1, "ops": 1, "kernels": 1,
    },
    "4": {
        "backend": "ROCm0", "weight": "ROCm0", "index": "ROCm0->ROCm0", "dst": "ROCm0",
        "split_copy": 0, "weight_offset": 73, "index_offset": 0, "index_span": 12,
        "compute": 1, "ops": 1, "kernels": 1,
    },
    "4-V": {
        "backend": "ROCm0", "weight": "ROCm0", "index": "ROCm0->ROCm0", "dst": "ROCm0",
        "split_copy": 0, "weight_offset": 73, "index_offset": 12, "index_span": 12,
        "compute": 1, "ops": 1, "kernels": 1,
    },
    "S-FP3-ID-CPU": {
        "backend": "ROCm0", "weight": "ROCm0", "index": "CPU->ROCm0", "dst": "ROCm0",
        "split_copy": 1, "weight_offset": 73, "index_offset": 12, "index_span": 12,
        "compute": 1, "ops": 1, "kernels": 1,
    },
    "S-FP3-ID-PIN": {
        "backend": "ROCm0", "weight": "ROCm0", "index": "ROCm_Host->ROCm0", "dst": "ROCm0",
        "split_copy": 1, "weight_offset": 73, "index_offset": 12, "index_span": 12,
        "compute": 1, "ops": 1, "kernels": 1,
    },
    "N-FP3-META": {
        "kind": "metadata", "probe": "ROCm0", "hip_op": 0,
        "compute": 0, "ops": 0, "kernels": 0,
    },
    "N-FP3-BUF": {
        "kind": "buffers", "probe": "ROCm0", "hip_op": 0,
        "compute": 0, "ops": 0, "kernels": 0,
    },
    "S-FP3-PIN-REJECT": {
        "kind": "scheduler", "backend": "CPU", "dst": "ROCm_Host",
        "hip_buft": 0, "hip_op": 0, "cpu_buft": 1, "cpu_op": 1, "alloc": 1,
        "compute": 0, "ops": 0, "kernels": 0,
    },
}

EXPECTED_ARTIFACTS_SHA256: Dict[str, str] = {
    "evox2-build.json": "76B71BEE23C3A806AE51BD61A86460AECC5A2D1D009B4163BEBAA30D7C3EAC59",
    "llama-cli.exe": "81D753DE4B666C66C6B7BFAB6771660EA8D9C818E9CC04165FD40921FF84F9DE",
    "llama-cli-impl.dll": "805D6247B732C9E8A3D315FC80F21AFE72B61D594D4679F6103213ED328F70B5",
    "llama-bench.exe": "1F63AD93992FEDE981EBED44A4C77083BCB24044A7113531C8DC96949A1D55BA",
    "llama-bench-impl.dll": "B62EF06C12D18D320396C44CD90310389A320A392A528DF9E606A8AC669CB43D",
    "llama-server.exe": "85297B555375C75D91DF60DC0B8DF28047A58C5D06FEB89C7A65D31D466D8890",
    "llama-server-impl.dll": "FBF4D6E482CB1B2AD6C15F54E8274846CA3E8DB41B51FBEAA909AC43A99D5223",
    "llama.dll": "7185466A997F622078E6D5EF3944347995A9B0FF362605A76341EDC1023A3124",
    "llama-common.dll": "F74F15B169C0399CD5586BE3ABB38D6A5C78ADDF1BD542B53DB289C64106D19D",
    "mtmd.dll": "6F988A7CFE0422DDB91BDD054DD17E43FA93ACC1591678B77D5729E13A15B996",
    "ggml.dll": "FA6DA67ECB35998CCAB61E3335360698490094344B7A1D1D6E3ACDEBB1579D7A",
    "ggml-base.dll": "0FC593689DAF948D4AFC5B82062201532A836C4D996A55282F201288465F1AB6",
    "ggml-cpu.dll": "C6E547A4ACDB78A81189F14E9BBBCC18657CD2D25D622361A0E1A817E66ED598",
    "ggml-hip.dll": "43161AE14A5534BAA9227454E265824CEA37E276624B2E7C612D79FD34E5EBD9",
    "ggml-rpc.dll": "6170D16A7318C4631CE3920A8CB921980B7A9EF0D4719B40C2E08A18CE2245EA",
    "amd_comgr.dll": "213DB0BEDAA07027CE136BA1797299A2B0CFA2C6BB33584CE3861BE8BE067937",
    "amdhip64_7.dll": "546FB3D6E2D2194A9526FB94EC2FD3AA5B92A48A7595F04EFECE80162047EF69",
    "hipblas.dll": "343BD57671DC96D035FF0E7591ECCE926A102DF1D52B50025F4A41A45CDF9581",
    "libhipblaslt.dll": "746FA2F7E037B3D03A0B904659BFC21BFBF0FE1A86F127564AC2DEE38B85442E",
    "origami.dll": "F10A142EFC441E90F4BA116F2F901A9433899D0F74860C20B58BF4F1381E2B56",
    "rocblas.dll": "8ECBE340D8052E5292A47B96F3C93C20767CED0032DB47851B792DA7039D1E0B",
    "rocm_kpack.dll": "97B59CA4E7B5EDFCDA72D66C5B6643F557168B3C60091CF5C6FE9BB226597BF1",
    "rocsolver.dll": "9EEDF3904E548F6B9B049ABB41728CE6DC25A3B26266A5E1E94AF55BE1E779BD",
    "test-backend-ops.exe": "0989310B7635DAEC9F8B56D74D0DAD897CB907CC8DD42AE17C12B4E4CD056A48",
}

PINNED: Dict[str, str] = {
    "main_sha": "bed600b820ab6b14ba074a3e876985b8993fc3ae",
    "branch": "codex/b12651-rocmfp4-hip3a-20261129",
    "product_branch": "codex/vulkan-manifest-cpu-variants-20261124",
    "source_commit": "ce6ce3646d7da98b028447b8f42697c78f26f897",
    "hip3b1_impl_sha": "dfc49b218c97d978256507f23acf8c9f8032a5b2",
    "product_sha": "a650d641ee99198543697e1e3913c593059721f7",
    "worktree": r"C:\llama-build\automation\w68",
    "build_dir": r"C:\llama-build\automation\w68\build-h3t",
    "binary_dir": r"C:\llama-build\automation\w68\build-h3t\bin\Release",
    "python_exe": r"C:\Python314\python.exe",
    "normal_hip_dll_sha256": "0011AA3B85DD62CD117A65789E00A1156B70388C312F88BBF5495CAEEFBB0D37",
    "handoff_json_sha256": "001434e66865ff1064bdc11b43bdcd3e083361b115ce1f9e875e689285dbf253",
    "fixtures_py_sha256": "D4BFBC7290FCE4D3AA4559DDA0BA797841C4C9B49EB6A1DC52271DA30BF487D2",
    "cases_inc_sha256": "CF1BD52455DCAA2681B2DA17CE7F327167D0FF36DE8F5C7AAC67149AA57EE74E",
    "remote_log_root": r"C:\llama-build\_logs\codex",
}

GPU_ENV_VARS: List[str] = [
    "GGML_CUDA_ENABLE_UNIFIED_MEMORY",
    "GGML_CUDA_NO_PINNED",
    "GGML_CUDA_NO_VMM",
    "HIP_VISIBLE_DEVICES",
    "ROCR_VISIBLE_DEVICES",
    "CUDA_VISIBLE_DEVICES",
    "GPU_DEVICE_ORDINAL",
    "HSA_OVERRIDE_GFX_VERSION",
]

MIN_PHYS_AVAIL_GIB = 16.0
MAX_DELTA_GIB = 4.0
CASE_TIMEOUT_SEC = 60.0
SSH_TIMEOUT_SEC = 120
COMPETING_PROC_REGEX = r"^(llama|llama-cli|llama-server|llama-bench|test-backend-ops|cmake|ninja|clang|clang\+\+|cl|msbuild|python)$"

_PS_STDIN_BOOTSTRAP = base64.b64encode(
    "$ErrorActionPreference='Stop';$b=[Console]::In.ReadLine();$c=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($b));& ([scriptblock]::Create($c))".encode("utf-16le")
).decode("ascii")


@dataclass
class CommandResult:
    returncode: int
    stdout: str
    stderr: str


SshRunner = Callable[[str, str, int], CommandResult]
ScpRunner = Callable[[str, Path, int], CommandResult]


def validate_case_id(case_id: str) -> str:
    if case_id not in CASES:
        raise ValueError(f"Unsupported or invalid case ID: {case_id!r}")
    return case_id


def validate_suite_cases(cases: Sequence[str]) -> List[str]:
    case_list = list(cases)
    if not case_list:
        raise ValueError("Case catalog must not be empty")
    if len(case_list) != len(set(case_list)):
        raise ValueError("Duplicate case ID in catalog")
    for cid in case_list:
        validate_case_id(cid)
    if case_list != CASES:
        raise ValueError(f"Case catalog must match exact pinned order {CASES!r}, got {case_list!r}")
    return case_list


def safe_case_name(case_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", case_id)


def expected_log_stem(run_id: str, case_id: str) -> str:
    return f"{PINNED['remote_log_root']}\\{run_id}-{safe_case_name(case_id)}"


def build_remote_ssh_command() -> str:
    return f"powershell -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -EncodedCommand {_PS_STDIN_BOOTSTRAP}"


def default_ssh_runner(ps_script: str, remote_cmd: str, timeout_sec: int = SSH_TIMEOUT_SEC) -> CommandResult:
    cmd = ["ssh", *SSH_OPTIONS, SSH_HOST, remote_cmd]
    payload = base64.b64encode(ps_script.encode("utf-8")) + b"\n"
    proc = subprocess.run(cmd, input=payload, capture_output=True, timeout=timeout_sec)
    return CommandResult(
        proc.returncode,
        proc.stdout.decode("utf-8", errors="replace"),
        proc.stderr.decode("utf-8", errors="replace"),
    )


def default_scp_runner(remote_glob: str, local_dir: Path, timeout_sec: int = SSH_TIMEOUT_SEC) -> CommandResult:
    local_dir.mkdir(parents=True, exist_ok=True)
    cmd = ["scp", *SSH_OPTIONS, f"{SSH_HOST}:{remote_glob}", str(local_dir)]
    proc = subprocess.run(cmd, capture_output=True, timeout=timeout_sec)
    return CommandResult(
        proc.returncode,
        proc.stdout.decode("utf-8", errors="replace"),
        proc.stderr.decode("utf-8", errors="replace"),
    )


def _require_finite_number(val: Any, name: str, non_negative: bool = False) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{name} must be a finite number, got {val!r}")
    f = float(val)
    if not math.isfinite(f):
        raise ValueError(f"{name} is not finite: {val!r}")
    if non_negative and f < 0.0:
        raise ValueError(f"{name} must be >= 0, got {f}")
    return f


def _require_int(val: Any, name: str, min_val: Optional[int] = None) -> int:
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"{name} must be an integer, got {val!r}")
    if min_val is not None and val < min_val:
        raise ValueError(f"{name} must be >= {min_val}, got {val}")
    return val


def _require_nonempty_str(val: Any, name: str) -> str:
    if not isinstance(val, str) or not val.strip():
        raise ValueError(f"{name} must be a non-empty string, got {val!r}")
    return val


def _require_bool(val: Any, name: str) -> bool:
    if not isinstance(val, bool):
        raise ValueError(f"{name} must be a bool, got {val!r}")
    return val


def verify_handoff_json(handoff_path: Path = DEFAULT_HANDOFF_JSON_PATH) -> None:
    if not handoff_path.is_file():
        raise FileNotFoundError(f"Handoff JSON not found: {handoff_path}")
    raw = handoff_path.read_bytes()
    actual_sha = hashlib.sha256(raw).hexdigest().lower()
    if actual_sha != PINNED["handoff_json_sha256"]:
        raise ValueError(
            f"Handoff JSON SHA-256 mismatch: {actual_sha} != {PINNED['handoff_json_sha256']}"
        )
    data = json.loads(raw.decode("utf-8"))
    if (
        data.get("main_sha") != PINNED["main_sha"]
        or data.get("source_commit") != PINNED["source_commit"]
        or data.get("hip3b1_impl_sha") != PINNED["hip3b1_impl_sha"]
        or data.get("product_sha") != PINNED["product_sha"]
        or data.get("branch") != PINNED["branch"]
        or data.get("worktree") != PINNED["worktree"]
    ):
        raise ValueError("Handoff JSON top-level pins disagree with embedded PINNED values")
    tb = data.get("test_build", {})
    if (
        tb.get("build_dir") != PINNED["build_dir"]
        or tb.get("bin_dir") != PINNED["binary_dir"]
        or tb.get("artifacts_sha256") != EXPECTED_ARTIFACTS_SHA256
    ):
        raise ValueError("Handoff JSON test_build pins disagree with embedded values")
    fx = data.get("fixtures", {})
    if (
        fx.get("fixtures_py_sha256") != PINNED["fixtures_py_sha256"]
        or fx.get("cases_inc_sha256") != PINNED["cases_inc_sha256"]
        or fx.get("catalog_order") != CASES
        or fx.get("cpu_reference_sha256") != EXPECTED_REF_SHA256
    ):
        raise ValueError("Handoff JSON fixtures pins disagree with embedded values")


def verify_pinned_configuration(handoff_path: Path = DEFAULT_HANDOFF_JSON_PATH) -> None:
    if not (
        re.fullmatch(r"[0-9a-f]{40}", PINNED["main_sha"])
        and re.fullmatch(r"[0-9a-f]{40}", PINNED["source_commit"])
        and re.fullmatch(r"[0-9a-f]{40}", PINNED["hip3b1_impl_sha"])
        and re.fullmatch(r"[0-9a-f]{40}", PINNED["product_sha"])
        and PINNED["worktree"]
        and PINNED["build_dir"]
        and PINNED["binary_dir"]
        and PINNED["python_exe"] == r"C:\Python314\python.exe"
        and re.fullmatch(r"[0-9A-F]{64}", PINNED["normal_hip_dll_sha256"])
        and re.fullmatch(r"[0-9a-f]{64}", PINNED["handoff_json_sha256"])
        and re.fullmatch(r"[0-9A-F]{64}", PINNED["fixtures_py_sha256"])
        and re.fullmatch(r"[0-9A-F]{64}", PINNED["cases_inc_sha256"])
        and len(EXPECTED_ARTIFACTS_SHA256) == 24
        and all(re.fullmatch(r"[0-9A-F]{64}", h) for h in EXPECTED_ARTIFACTS_SHA256.values())
    ):
        raise ValueError("HIP-3D build pins are incomplete or malformed")
    if EXPECTED_ARTIFACTS_SHA256["ggml-hip.dll"] == PINNED["normal_hip_dll_sha256"]:
        raise ValueError("Pinned ggml-hip.dll hash matches normal build instead of test build")
    verify_handoff_json(handoff_path)


def validate_gpu_env_dict(gpu_env: Any) -> Dict[str, Optional[str]]:
    if not isinstance(gpu_env, dict):
        raise ValueError("GpuEnv must be an object")
    missing = [k for k in GPU_ENV_VARS if k not in gpu_env]
    if missing:
        raise ValueError(f"GpuEnv missing keys: {missing}")

    unified = gpu_env.get("GGML_CUDA_ENABLE_UNIFIED_MEMORY")
    if unified is not None and str(unified).strip() != "" and str(unified).strip().upper() not in ("0", "OFF", "FALSE"):
        raise ValueError(f"Unified memory must be disabled, got GGML_CUDA_ENABLE_UNIFIED_MEMORY={unified!r}")

    no_pinned = gpu_env.get("GGML_CUDA_NO_PINNED")
    if no_pinned is not None and str(no_pinned).strip() != "" and str(no_pinned).strip().upper() not in ("0", "OFF", "FALSE"):
        raise ValueError(f"Pinned memory must be enabled, got GGML_CUDA_NO_PINNED={no_pinned!r}")

    for vis_key in ("HIP_VISIBLE_DEVICES", "ROCR_VISIBLE_DEVICES", "CUDA_VISIBLE_DEVICES", "GPU_DEVICE_ORDINAL"):
        val = gpu_env.get(vis_key)
        if val is not None and str(val).strip() not in ("", "0"):
            raise ValueError(f"Unexpected GPU visibility setting {vis_key}={val!r}")

    for extra_key in ("GGML_CUDA_NO_VMM", "HSA_OVERRIDE_GFX_VERSION"):
        val = gpu_env.get(extra_key)
        if val is not None and str(val).strip() != "":
            raise ValueError(f"Unexpected GPU override setting {extra_key}={val!r}")

    return {k: (None if gpu_env[k] is None else str(gpu_env[k])) for k in GPU_ENV_VARS}


def _ps_gpu_env_check_snippet() -> str:
    var_list = ", ".join(f"'{v}'" for v in GPU_ENV_VARS)
    return rf"""
$legacy = '(?i)[\\/]ROCm[\\/]7\.2(?:[\\/]|$)'
$env:Path = ($env:Path -split ';' | Where-Object {{ $_.Trim('"') -notmatch $legacy }}) -join ';'
Get-ChildItem Env: | Where-Object {{ $_.Name -match '^(HIP|ROCM|HSA|LLVM|CMAKE)' -and $_.Value -match $legacy }} | ForEach-Object {{ Remove-Item -LiteralPath "Env:$($_.Name)" }}
if (($env:Path -split ';' | Where-Object {{ $_.Trim('"') -match $legacy }}).Count -gt 0) {{ throw 'Failed to strip ROCm 7.2 from PATH' }}

$gpuEnv = [ordered]@{{}}
foreach ($vName in @({var_list})) {{
    $gpuEnv[$vName] = [Environment]::GetEnvironmentVariable($vName)
}}
$unified = $gpuEnv['GGML_CUDA_ENABLE_UNIFIED_MEMORY']
if ($null -ne $unified -and $unified.Trim() -ne '' -and $unified.Trim().ToUpperInvariant() -notin @('0','OFF','FALSE')) {{
    throw "GGML_CUDA_ENABLE_UNIFIED_MEMORY must be disabled: $unified"
}}
$noPinned = $gpuEnv['GGML_CUDA_NO_PINNED']
if ($null -ne $noPinned -and $noPinned.Trim() -ne '' -and $noPinned.Trim().ToUpperInvariant() -notin @('0','OFF','FALSE')) {{
    throw "GGML_CUDA_NO_PINNED must be disabled: $noPinned"
}}
foreach ($vk in @('HIP_VISIBLE_DEVICES','ROCR_VISIBLE_DEVICES','CUDA_VISIBLE_DEVICES','GPU_DEVICE_ORDINAL')) {{
    $vv = $gpuEnv[$vk]
    if ($null -ne $vv -and $vv.Trim() -notin @('','0')) {{
        throw "Unexpected GPU visibility env $vk=$vv"
    }}
}}
foreach ($ek in @('GGML_CUDA_NO_VMM','HSA_OVERRIDE_GFX_VERSION')) {{
    $ev = $gpuEnv[$ek]
    if ($null -ne $ev -and $ev.Trim() -ne '') {{
        throw "Unexpected GPU override env $ek=$ev"
    }}
}}
"""


def build_pre_audit_ps() -> str:
    expected_pairs = "\n".join(
        f"    '{name}' = '{sha}'"
        for name, sha in EXPECTED_ARTIFACTS_SHA256.items()
    )
    artifact_checks = "\n".join(
        f"    '{name}' = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $bin '{name}')).Hash"
        for name in EXPECTED_ARTIFACTS_SHA256
    )
    ref_checks = "\n".join(
        f"if ($refText -notmatch '(?m)^REFERENCE {re.escape(cid)} SHA256 {sha}\\r?$') {{ throw 'Reference SHA256 mismatch for {cid}' }}"
        for cid, sha in EXPECTED_REF_SHA256.items()
    )
    enum_lines_ps = "@(\n" + ",\n".join(
        f"  '{cid} '" for cid in CASES
    ) + "\n)"
    return rf"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)

$w68 = '{PINNED["worktree"]}'
$build = '{PINNED["build_dir"]}'
$bin = '{PINNED["binary_dir"]}'
Set-Location -LiteralPath $w68

# 1. Git / SHA / product branch verification
$head = (& git.exe rev-parse HEAD).Trim()
if ($LASTEXITCODE -ne 0) {{ throw 'git rev-parse HEAD failed' }}
$st = @(& git.exe status --porcelain)
if ($LASTEXITCODE -ne 0) {{ throw 'git status failed' }}
$remoteMain = ((& git.exe ls-remote origin refs/heads/main) -split '\s+')[0]
if ($LASTEXITCODE -ne 0) {{ throw 'git ls-remote main failed' }}
$remoteBranch = ((& git.exe ls-remote origin refs/heads/{PINNED["branch"]}) -split '\s+')[0]
if ($LASTEXITCODE -ne 0) {{ throw 'git ls-remote branch failed' }}
$remoteProduct = ((& git.exe ls-remote origin refs/heads/{PINNED["product_branch"]}) -split '\s+')[0]
if ($LASTEXITCODE -ne 0) {{ throw 'git ls-remote product branch failed' }}
if ($head -cne '{PINNED["source_commit"]}' -or
    $remoteBranch -cne '{PINNED["source_commit"]}' -or
    $remoteMain -cne '{PINNED["main_sha"]}' -or
    $remoteProduct -cne '{PINNED["product_sha"]}' -or
    $st.Count -ne 0) {{
    throw "Git/SHA or clean check failed: head=$head branch=$remoteBranch main=$remoteMain product=$remoteProduct dirty=$($st.Count)"
}}

# 2. Host environment & GPU env checks BEFORE touching any target EXE/DLL
{_ps_gpu_env_check_snippet()}

$competing = @(Get-Process | Where-Object {{ $_.ProcessName -match '{COMPETING_PROC_REGEX}' }})
if ($competing.Count -gt 0) {{ throw "Competing processes present: $($competing.ProcessName -join ',')" }}

# 3. Strict artifact SHA-256 verification BEFORE running Runtime check, dumpbin, CLI, or fixtures
$expectedHashes = [ordered]@{{
{expected_pairs}
}}
$hashes = [ordered]@{{
{artifact_checks}
}}
if ($hashes['ggml-hip.dll'] -eq '{PINNED["normal_hip_dll_sha256"]}') {{
    throw 'ggml-hip.dll matches normal build instead of test build'
}}
foreach ($k in $expectedHashes.Keys) {{
    if ($hashes[$k] -ne $expectedHashes[$k]) {{
        throw "Artifact SHA-256 mismatch for ${{k}}: $($hashes[$k]) != $($expectedHashes[$k])"
    }}
}}

$fixHash = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $w68 'tools\evox2\hip3a\fixtures.py')).Hash
$casesHash = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $w68 'tools\evox2\hip3a\cases.inc')).Hash
if ($fixHash -ne '{PINNED["fixtures_py_sha256"]}' -or $casesHash -ne '{PINNED["cases_inc_sha256"]}') {{
    throw "Fixture/catalog hash mismatch: fixtures.py=$fixHash cases.inc=$casesHash"
}}

$cache = Get-Content -LiteralPath (Join-Path $build 'CMakeCache.txt')
if ($cache -notcontains 'GGML_HIP_ROCMFP4_TEST:BOOL=ON' -or $cache -notcontains 'GGML_BACKEND_DL:BOOL=ON' -or $cache -notcontains 'GGML_HIP:BOOL=ON') {{
    throw 'Missing required CMakeCache flags'
}}

# 4. Pinned Python verification (C:\Python314\python.exe only; no venv or PATH fallback)
$py = '{PINNED["python_exe"]}'
if (!(Test-Path -LiteralPath $py -PathType Leaf)) {{
    throw "Missing pinned Python executable: $py"
}}
$pyHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $py).Hash.ToLowerInvariant()
$pyVer = (& $py --version 2>&1 | Out-String).Trim()
if ($LASTEXITCODE -ne 0) {{ throw "Failed to query Python version: $pyVer" }}
$pyIdJson = (& $py -I -B -c "import json,os,sys; print(json.dumps({{'executable':sys.executable,'base_prefix':sys.base_prefix,'prefix':sys.prefix,'pid':os.getpid()}}))")
if ($LASTEXITCODE -ne 0) {{ throw 'Failed to inspect Python runtime identity' }}
$pyId = $pyIdJson | ConvertFrom-Json
if ($pyId.executable -ine $py) {{
    throw "Python executable mismatch (launcher redirect?): $($pyId.executable) != $py"
}}

# 5. RuntimeDependenciesV1 & manifest details
Import-Module .\tools\evox2\lib\Evox2.Common.psm1
$manifest = Get-Content -LiteralPath (Join-Path $bin 'evox2-build.json') -Raw | ConvertFrom-Json
$rt = Test-Evox2RuntimeArtifacts -Executable (Join-Path $bin 'llama-cli.exe') -Manifest $manifest
if ($rt.Status -ne 'Verified' -or $rt.Scope -ne 'RuntimeDependenciesV1') {{
    throw "Runtime verification failed: $($rt.Issues -join ', ')"
}}

$libomp = Join-Path $env:SystemRoot 'System32\libomp140.x86_64.dll'
if (!(Test-Path -LiteralPath $libomp -PathType Leaf)) {{ throw 'Missing System32 libomp140.x86_64.dll' }}
$libompHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $libomp).Hash.ToLowerInvariant()
$libompManifest = $manifest.RuntimeDependencies.External | Where-Object {{ $_.Name -ieq 'libomp140.x86_64.dll' }} | Select-Object -First 1
if (-not $libompManifest -or $libompManifest.Sha256.ToLowerInvariant() -ne $libompHash) {{
    throw "libomp140.x86_64.dll hash mismatch vs manifest: $libompHash"
}}

$runtimeDetails = [ordered]@{{
    RuntimePolicy = $manifest.Runtime.RuntimePolicy
    RuntimeDataTrees = $manifest.Runtime.RuntimeDataTrees
    RuntimeDependenciesExternal = $manifest.RuntimeDependencies.External
    RuntimeDependenciesDataTrees = $manifest.RuntimeDependencies.DataTrees
}}

# 6. PE export inspection
$vs = Join-Path ([Environment]::GetEnvironmentVariable('ProgramFiles(x86)')) 'Microsoft Visual Studio\2022\BuildTools'
$vsDev = Join-Path $vs 'Common7\Tools\VsDevCmd.bat'
$vars = cmd.exe /d /c "`"$vsDev`" -arch=x64 -host_arch=x64 -no_logo >nul && set"
if ($LASTEXITCODE -ne 0) {{ throw 'VsDevCmd failed' }}
foreach ($line in $vars) {{
    if ($line -match '^([^=]+)=(.*)$') {{ [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], 'Process') }}
}}
$hipExp = & dumpbin.exe /nologo /exports (Join-Path $bin 'ggml-hip.dll')
if ($LASTEXITCODE -ne 0) {{ throw 'dumpbin ggml-hip.dll failed' }}
if (@($hipExp | Select-String '\bevox2_hip2a_case\b').Count -ne 1 -or
    @($hipExp | Select-String '\bevox2_hip2e_sched_case\b').Count -ne 1 -or
    @($hipExp | Select-String '\bevox2_hip3a_case\b').Count -ne 1) {{
    throw 'Unexpected ggml-hip.dll test export count'
}}
$baseExp = & dumpbin.exe /nologo /exports (Join-Path $bin 'ggml-base.dll')
if ($LASTEXITCODE -ne 0 -or
    @($baseExp | Select-String '\brocmfpx_dequantize_row_fp3\b').Count -ne 1 -or
    @($baseExp | Select-String '\brocmfpx_validate_row_data_fp3\b').Count -ne 1) {{
    throw 'Missing FP3 CPU codec exports on ggml-base.dll'
}}
$ggmlExp = & dumpbin.exe /nologo /exports (Join-Path $bin 'ggml.dll')
if ($LASTEXITCODE -ne 0 -or @($ggmlExp | Select-String '\bggml_backend_load\b').Count -lt 1) {{ throw 'Missing ggml_backend_load' }}
$cpuExp = & dumpbin.exe /nologo /exports (Join-Path $bin 'ggml-cpu.dll')
if ($LASTEXITCODE -ne 0 -or @($cpuExp | Select-String '\bggml_backend_init\b').Count -lt 1) {{ throw 'Missing ggml_backend_init' }}

# 7. Device enumeration check (must see ONLY ROCm0: AMD Radeon(TM) 8060S)
$devLines = @(& (Join-Path $bin 'llama-cli.exe') --list-devices | ForEach-Object {{ $_.Trim() }} | Where-Object {{ $_ -ne '' -and $_ -ne 'Available devices:' }})
if ($LASTEXITCODE -ne 0 -or $devLines.Count -ne 1 -or $devLines[0] -notmatch '^ROCm0: AMD Radeon.*8060S') {{
    throw "Unexpected device enumeration (expected only ROCm0 8060S): $($devLines -join ' | ')"
}}

# 8. P-MODE, boot time, event cursors, memory, WDDM
$pmode = Get-Evox2PModeMetadata
if (!$pmode.ProbeSucceeded -or $pmode.Mode -ne 'Performance') {{
    throw "P-MODE check failed: ProbeSucceeded=$($pmode.ProbeSucceeded) Mode=$($pmode.Mode) Error=$($pmode.Error)"
}}
$bootUtc = (Get-WinEvent -FilterHashtable @{{LogName='System'; ProviderName='Microsoft-Windows-Kernel-General'; Id=12}} -MaxEvents 1).TimeCreated.ToUniversalTime().ToString('o')
$sysId = [int64](Get-WinEvent -LogName System -MaxEvents 1).RecordId
$appId = [int64](Get-WinEvent -LogName Application -MaxEvents 1).RecordId

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public struct PI3D {{
    public uint cb;
    public UIntPtr CommitTotal, CommitLimit, CommitPeak, PhysicalTotal, PhysicalAvailable, SystemCache, KernelTotal, KernelPaged, KernelNonpaged, PageSize;
    public uint HandleCount, ProcessCount, ThreadCount;
}}
public static class Mem3D {{
    [DllImport("psapi.dll", SetLastError = true)]
    public static extern bool GetPerformanceInfo(out PI3D p, uint s);
}}
'@
$pi = New-Object PI3D
if (-not [Mem3D]::GetPerformanceInfo([ref]$pi, [Runtime.InteropServices.Marshal]::SizeOf($pi))) {{
    throw 'GetPerformanceInfo failed'
}}
$ps = [double]$pi.PageSize.ToUInt64()
$physAvail = [math]::Round($pi.PhysicalAvailable.ToUInt64()*$ps/1GB, 3)
$commitGiB = [math]::Round($pi.CommitTotal.ToUInt64()*$ps/1GB, 3)
$commitLim = [math]::Round($pi.CommitLimit.ToUInt64()*$ps/1GB, 3)
if ($physAvail -lt {MIN_PHYS_AVAIL_GIB}) {{ throw "PhysAvailGiB < 16: $physAvail" }}
if ($commitGiB -gt $commitLim) {{ throw "CommitGiB ($commitGiB) > CommitLimitGiB ($commitLim)" }}

$dedSamples = @((Get-Counter '\GPU Adapter Memory(*)\Dedicated Usage' -ErrorAction Stop).CounterSamples)
$shrSamples = @((Get-Counter '\GPU Adapter Memory(*)\Shared Usage' -ErrorAction Stop).CounterSamples)
if ($dedSamples.Count -eq 0 -or $shrSamples.Count -eq 0) {{ throw 'WDDM CounterSamples empty' }}
foreach ($s in ($dedSamples + $shrSamples)) {{
    if ($s.Status -ne 0 -or [double]::IsNaN($s.CookedValue) -or [double]::IsInfinity($s.CookedValue) -or $s.CookedValue -lt 0) {{
        throw "Invalid WDDM counter sample: Status=$($s.Status) Value=$($s.CookedValue)"
    }}
}}
$ded = ($dedSamples | Measure-Object -Property CookedValue -Sum).Sum / 1GB
$shr = ($shrSamples | Measure-Object -Property CookedValue -Sum).Sum / 1GB

# 9. Catalog & CPU-only reference check
$enumOut = @(& $py -I -B tools\evox2\hip3a\fixtures.py enumerate)
if ($LASTEXITCODE -ne 0 -or $enumOut.Count -ne 9) {{ throw 'Python enumerate failed or count != 9' }}
$expectedPrefixes = {enum_lines_ps}
for ($i = 0; $i -lt 9; $i++) {{
    if (-not $enumOut[$i].StartsWith($expectedPrefixes[$i])) {{
        throw "Catalog order mismatch at index ${{i}}: $($enumOut[$i])"
    }}
}}

$refText = (& $py -I -B tools\evox2\hip3a\fixtures.py reference --codec (Join-Path $bin 'ggml-base.dll')) -join "`n"
if ($LASTEXITCODE -ne 0) {{ throw 'Python reference check failed' }}
{ref_checks}

$audit = [ordered]@{{
    Head = $head; RemoteMain = $remoteMain; RemoteBranch = $remoteBranch; RemoteProduct = $remoteProduct; Clean = $true
    Hashes = $hashes; FixturesPySha256 = $fixHash; CasesIncSha256 = $casesHash
    LibompSystem32 = $libompHash
    PythonExe = $py; PythonSha256 = $pyHash; PythonVersion = $pyVer
    PythonSysExecutable = $pyId.executable; PythonBasePrefix = $pyId.base_prefix; PythonPrefix = $pyId.prefix
    GpuEnv = $gpuEnv; EnumeratedDevices = $devLines
    RuntimeDetails = $runtimeDetails
    PMode = $pmode.Mode; BootUtc = $bootUtc; SysId = $sysId; AppId = $appId
    PhysAvailGiB = $physAvail; CommitGiB = $commitGiB; CommitLimitGiB = $commitLim
    DedicatedGiB = [math]::Round($ded, 3); SharedGiB = [math]::Round($shr, 3)
}}
Write-Output ("AUDIT_JSON=" + ($audit | ConvertTo-Json -Compress -Depth 6))
"""


def build_case_ps(
    case_id: str,
    run_id: str,
    prev_sys_id: int,
    prev_app_id: int,
    suite_baseline: Dict[str, Any],
) -> str:
    validate_case_id(case_id)
    if not re.fullmatch(r"hip3d-[A-Za-z0-9_-]+", run_id):
        raise ValueError(f"Invalid run_id: {run_id!r}")
    stem = expected_log_stem(run_id, case_id)
    base_commit = float(suite_baseline["CommitGiB"])
    base_ded = float(suite_baseline["DedicatedGiB"])
    base_boot = str(suite_baseline["BootUtc"])
    py_exe = str(suite_baseline["PythonExe"])
    py_sha = str(suite_baseline["PythonSha256"]).lower()
    if py_exe != PINNED["python_exe"] or not re.fullmatch(r"[0-9a-f]{64}", py_sha):
        raise ValueError(f"Invalid baseline Python pin: {py_exe!r} / {py_sha!r}")

    return rf"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)

$caseId = '{case_id}'
$w68 = '{PINNED["worktree"]}'
$dll = '{PINNED["binary_dir"]}\ggml-hip.dll'
$py = '{py_exe}'
$expectedPySha = '{py_sha}'
$stem = '{stem}'
$prevSys = [int64]{int(prev_sys_id)}
$prevApp = [int64]{int(prev_app_id)}
$suiteCommit = [double]{base_commit}
$suiteDed = [double]{base_ded}
$suiteBoot = '{base_boot}'
Set-Location -LiteralPath $w68
Import-Module .\tools\evox2\lib\Evox2.Common.psm1

$existingLogs = @(Get-ChildItem -LiteralPath (Split-Path -Parent $stem) -Filter ([IO.Path]::GetFileName($stem) + '.*') -ErrorAction SilentlyContinue)
if ($existingLogs.Count -gt 0) {{
    throw "Remote log files already exist for $stem"
}}

if (!(Test-Path -LiteralPath $py -PathType Leaf)) {{
    throw "Missing pinned Python executable: $py"
}}
$actualPySha = (Get-FileHash -Algorithm SHA256 -LiteralPath $py).Hash.ToLowerInvariant()
if ($actualPySha -ne $expectedPySha) {{
    throw "Python SHA-256 mismatch before case ${{caseId}}: $actualPySha != $expectedPySha"
}}

{_ps_gpu_env_check_snippet()}

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public struct PI3D {{
    public uint cb;
    public UIntPtr CommitTotal, CommitLimit, CommitPeak, PhysicalTotal, PhysicalAvailable, SystemCache, KernelTotal, KernelPaged, KernelNonpaged, PageSize;
    public uint HandleCount, ProcessCount, ThreadCount;
}}
public static class Mem3D {{
    [DllImport("psapi.dll", SetLastError = true)]
    public static extern bool GetPerformanceInfo(out PI3D p, uint s);
}}
'@

function Get-MemSnapshot {{
    $pi = New-Object PI3D
    if (-not [Mem3D]::GetPerformanceInfo([ref]$pi, [Runtime.InteropServices.Marshal]::SizeOf($pi))) {{
        throw 'GetPerformanceInfo failed'
    }}
    $ps = [double]$pi.PageSize.ToUInt64()
    [ordered]@{{
        PhysAvailGiB = [math]::Round($pi.PhysicalAvailable.ToUInt64()*$ps/1GB, 3)
        CommitGiB    = [math]::Round($pi.CommitTotal.ToUInt64()*$ps/1GB, 3)
        CommitLimGiB = [math]::Round($pi.CommitLimit.ToUInt64()*$ps/1GB, 3)
    }}
}}

function Get-WddmSnapshot {{
    $dedSamples = @((Get-Counter '\GPU Adapter Memory(*)\Dedicated Usage' -ErrorAction Stop).CounterSamples)
    $shrSamples = @((Get-Counter '\GPU Adapter Memory(*)\Shared Usage' -ErrorAction Stop).CounterSamples)
    if ($dedSamples.Count -eq 0 -or $shrSamples.Count -eq 0) {{ throw 'WDDM CounterSamples empty' }}
    foreach ($s in ($dedSamples + $shrSamples)) {{
        if ($s.Status -ne 0 -or [double]::IsNaN($s.CookedValue) -or [double]::IsInfinity($s.CookedValue) -or $s.CookedValue -lt 0) {{
            throw "Invalid WDDM counter sample: Status=$($s.Status) Value=$($s.CookedValue)"
        }}
    }}
    $ded = ($dedSamples | Measure-Object -Property CookedValue -Sum).Sum / 1GB
    $shr = ($shrSamples | Measure-Object -Property CookedValue -Sum).Sum / 1GB
    [ordered]@{{ DedicatedGiB = [math]::Round($ded, 3); SharedGiB = [math]::Round($shr, 3) }}
}}

function Get-NewCriticalEvents([int64]$sysAfter, [int64]$appAfter) {{
    $sysErr = @()
    try {{
        $sysErr = @(Get-WinEvent -FilterHashtable @{{ LogName='System'; Level=1,2,3 }} -ErrorAction Stop | Where-Object {{ $_.RecordId -gt $sysAfter -and $_.ProviderName -match 'Display|amd|WHEA|Kernel-Power|BugCheck|DxgKrnl' }} | Select-Object RecordId,ProviderName,Id,Message)
    }} catch [Exception] {{
        if ($_.Exception.Message -notmatch 'NoMatchingEventsFound|指定された選択基準に一致するイベント') {{ throw }}
    }}
    $appErr = @()
    try {{
        $appErr = @(Get-WinEvent -FilterHashtable @{{ LogName='Application'; Level=1,2 }} -ErrorAction Stop | Where-Object {{ $_.RecordId -gt $appAfter -and $_.ProviderName -match 'Application Error|Windows Error Reporting|amd|HIP' }} | Select-Object RecordId,ProviderName,Id,Message)
    }} catch [Exception] {{
        if ($_.Exception.Message -notmatch 'NoMatchingEventsFound|指定された選択基準に一致するイベント') {{ throw }}
    }}
    return @{{ Sys = $sysErr; App = $appErr }}
}}

$preMem = Get-MemSnapshot
$preWddm = Get-WddmSnapshot
$prePModeObj = Get-Evox2PModeMetadata
if (!$prePModeObj.ProbeSucceeded -or $prePModeObj.Mode -ne 'Performance') {{
    throw "Pre-case P-MODE invalid: $($prePModeObj.Mode) $($prePModeObj.Error)"
}}
$preSys = [int64](Get-WinEvent -LogName System -MaxEvents 1).RecordId
$preApp = [int64](Get-WinEvent -LogName Application -MaxEvents 1).RecordId
if ($preSys -lt $prevSys -or $preApp -lt $prevApp) {{
    throw "Event log cursor regressed before case: Sys=$preSys<$prevSys App=$preApp<$prevApp"
}}
$preBoot = (Get-WinEvent -FilterHashtable @{{LogName='System'; ProviderName='Microsoft-Windows-Kernel-General'; Id=12}} -MaxEvents 1).TimeCreated.ToUniversalTime().ToString('o')
if ($preBoot -cne $suiteBoot) {{ throw "Pre-case OS boot time changed: $preBoot != $suiteBoot" }}
if ($preMem.PhysAvailGiB -lt {MIN_PHYS_AVAIL_GIB}) {{ throw "Pre-case PhysAvailGiB < 16: $($preMem.PhysAvailGiB)" }}
if ($preMem.CommitGiB -gt $preMem.CommitLimGiB) {{ throw "Pre-case Commit exceeds Limit" }}
if (($preMem.CommitGiB - $suiteCommit) -gt {MAX_DELTA_GIB}) {{ throw "Pre-case suite Commit delta exceeded 4 GiB" }}
if (($preWddm.DedicatedGiB - $suiteDed) -gt {MAX_DELTA_GIB}) {{ throw "Pre-case suite Dedicated delta exceeded 4 GiB" }}

$gapEvents = Get-NewCriticalEvents $prevSys $prevApp
if ($gapEvents.Sys.Count -gt 0 -or $gapEvents.App.Count -gt 0) {{
    throw "Inter-case critical events detected: Sys=$($gapEvents.Sys.Count) App=$($gapEvents.App.Count)"
}}
$competing = @(Get-Process | Where-Object {{ $_.ProcessName -match '{COMPETING_PROC_REGEX}' }})
if ($competing.Count -gt 0) {{ throw "Pre-case competing processes present: $($competing.ProcessName -join ',')" }}

$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = $py
$psi.Arguments = "-I -B tools\evox2\hip3a\fixtures.py gpu --case $caseId --dll `"$dll`""
$psi.WorkingDirectory = $w68
$psi.UseShellExecute = $false
$psi.RedirectStandardOutput = $true
$psi.RedirectStandardError = $true

$proc = $null
$childPid = $null
$procStartUtc = $null
$samples = @()
$sampleErrors = @()
$timedOut = $false
$unconfirmed = $false
$monitorError = $null
$stdout = ''
$stderr = ''
$exitCode = $null
$startUtc = [datetime]::UtcNow.ToString('o')
$execSw = $null

try {{
    $proc = [System.Diagnostics.Process]::Start($psi)
    $null = $proc.Handle
    $execSw = [Diagnostics.Stopwatch]::StartNew()
    $childPid = $proc.Id
    $procStartUtc = $proc.StartTime.ToUniversalTime().ToString('o')
    $initState = [ordered]@{{
        CaseId = $caseId; Status = 'Running'; Pid = $childPid; ProcessStartUtc = $procStartUtc
        StartedUtc = $startUtc; Command = "$py $($psi.Arguments)"; LogStem = $stem
    }}
    ($initState | ConvertTo-Json -Depth 4) | Set-Content -LiteralPath "$stem.state.json" -Encoding UTF8

    $outTask = $proc.StandardOutput.ReadToEndAsync()
    $errTask = $proc.StandardError.ReadToEndAsync()

    while (-not $proc.WaitForExit(2000)) {{
        try {{
            $m = Get-MemSnapshot
            $ws = $null; $pm = $null
            if (-not $proc.HasExited) {{
                $proc.Refresh()
                $ws = [math]::Round($proc.WorkingSet64/1MB,1)
                $pm = [math]::Round($proc.PrivateMemorySize64/1MB,1)
            }}
            $samples += [ordered]@{{ ElapsedSec = [math]::Round($execSw.Elapsed.TotalSeconds,2); PhysAvailGiB = $m.PhysAvailGiB; CommitGiB = $m.CommitGiB; ProcWsMiB = $ws; ProcPrivMiB = $pm }}
        }} catch {{
            $sampleErrors += $_.Exception.Message
            throw "During-execution monitoring failed: $($_.Exception.Message)"
        }}
        if ($execSw.Elapsed.TotalSeconds -ge {CASE_TIMEOUT_SEC}) {{
            $timedOut = $true
            try {{
                if (-not $proc.HasExited) {{
                    $proc.Kill()
                    if (-not $proc.WaitForExit(5000)) {{ $unconfirmed = $true }}
                }}
            }} catch {{
                $unconfirmed = $true
            }}
            break
        }}
    }}
    $execSw.Stop()
    if (-not $timedOut -and $execSw.Elapsed.TotalSeconds -ge {CASE_TIMEOUT_SEC}) {{
        $timedOut = $true
    }}
    if (-not $outTask.Wait(5000)) {{ $unconfirmed = $true }} else {{ $stdout = $outTask.GetAwaiter().GetResult() }}
    if (-not $errTask.Wait(5000)) {{ $unconfirmed = $true }} else {{ $stderr = $errTask.GetAwaiter().GetResult() }}
    if (-not $timedOut -and $proc.HasExited) {{
        $exitCode = $proc.ExitCode
        if ($null -eq $exitCode) {{ $unconfirmed = $true }}
    }} else {{
        $unconfirmed = $true
    }}
}} catch {{
    $monitorError = $_.Exception.Message
    $unconfirmed = $true
    if ($proc -ne $null) {{
        try {{
            if (-not $proc.HasExited) {{
                $proc.Kill()
                if (-not $proc.WaitForExit(5000)) {{ $unconfirmed = $true }}
            }}
        }} catch {{
            $unconfirmed = $true
        }}
    }}
}} finally {{
    if ($execSw -ne $null -and $execSw.IsRunning) {{ $execSw.Stop() }}
    if ($proc -ne $null) {{
        try {{
            if (-not $proc.HasExited) {{
                $proc.Kill()
                if (-not $proc.WaitForExit(5000)) {{ $unconfirmed = $true }}
            }}
        }} catch {{
            $unconfirmed = $true
        }}
        $proc.Dispose()
    }}
}}
$endUtc = [datetime]::UtcNow.ToString('o')
$execSec = if ($execSw -ne $null) {{ [math]::Round($execSw.Elapsed.TotalSeconds, 3) }} else {{ 0.0 }}

[IO.File]::WriteAllText("$stem.stdout.log", $stdout, [Text.UTF8Encoding]::new($false))
[IO.File]::WriteAllText("$stem.stderr.log", $stderr, [Text.UTF8Encoding]::new($false))

$postMem = Get-MemSnapshot
$postWddm = Get-WddmSnapshot
$postPModeObj = Get-Evox2PModeMetadata
if (!$postPModeObj.ProbeSucceeded) {{ throw "Post-case P-MODE probe failed: $($postPModeObj.Error)" }}
$postSys = [int64](Get-WinEvent -LogName System -MaxEvents 1).RecordId
$postApp = [int64](Get-WinEvent -LogName Application -MaxEvents 1).RecordId
if ($postSys -lt $preSys -or $postApp -lt $preApp) {{
    throw "Event log cursor regressed during case: Sys=$postSys<$preSys App=$postApp<$preApp"
}}
$postBoot = (Get-WinEvent -FilterHashtable @{{LogName='System'; ProviderName='Microsoft-Windows-Kernel-General'; Id=12}} -MaxEvents 1).TimeCreated.ToUniversalTime().ToString('o')

$postEvents = Get-NewCriticalEvents $preSys $preApp
$residual = @()
if ($childPid) {{
    $residual = @(Get-Process -Id $childPid -ErrorAction SilentlyContinue | Where-Object {{ $_.StartTime.ToUniversalTime().ToString('o') -eq $procStartUtc }})
}}
if ($residual.Count -gt 0) {{ $unconfirmed = $true }}

$commitDelta = [math]::Round($postMem.CommitGiB - $preMem.CommitGiB, 3)
$dedDelta = [math]::Round($postWddm.DedicatedGiB - $preWddm.DedicatedGiB, 3)

$finalState = [ordered]@{{
    CaseId = $caseId
    Status = if ($unconfirmed) {{ 'Unconfirmed' }} elseif (-not $timedOut -and $null -ne $exitCode -and $exitCode -eq 0) {{ 'Completed' }} else {{ 'Failed' }}
    Pid = $childPid; ProcessStartUtc = $procStartUtc; StartedUtc = $startUtc; EndedUtc = $endUtc
    ElapsedSeconds = $execSec; TimedOut = $timedOut; Unconfirmed = $unconfirmed; ExitCode = $exitCode
    MonitorError = $monitorError; LogStem = $stem
}}
[IO.File]::WriteAllText("$stem.state.json", ($finalState | ConvertTo-Json -Depth 4), [Text.UTF8Encoding]::new($false))

$peakNote = if ($sampleErrors.Count -gt 0) {{ 'sample_error' }} elseif ($samples.Count -eq 0) {{ 'unmeasured (duration < 2s)' }} else {{ 'measured at 2s intervals' }}

$report = [ordered]@{{
    CaseId = $caseId; Pid = $childPid; ProcessStartUtc = $procStartUtc
    StartUtc = $startUtc; EndUtc = $endUtc; ElapsedSeconds = $execSec
    TimedOut = $timedOut; Unconfirmed = $unconfirmed; ExitCode = $exitCode; MonitorError = $monitorError
    Command = "$py $($psi.Arguments)"
    GpuEnv = $gpuEnv; PythonExe = $py; PythonSha256 = $actualPySha
    Pre = [ordered]@{{ Mem = $preMem; Wddm = $preWddm; PMode = $prePModeObj.Mode; BootUtc = $preBoot; SysId = $preSys; AppId = $preApp }}
    DuringSamples = $samples; DuringSampleErrors = $sampleErrors; DuringPeakNote = $peakNote
    Post = [ordered]@{{ Mem = $postMem; Wddm = $postWddm; PMode = $postPModeObj.Mode; BootUtc = $postBoot; SysId = $postSys; AppId = $postApp; CommitDeltaGiB = $commitDelta; DedicatedDeltaGiB = $dedDelta; ResidualCount = $residual.Count; SysErrors = $postEvents.Sys; AppErrors = $postEvents.App }}
    Stdout = $stdout; Stderr = $stderr; LogStem = $stem
}}
[IO.File]::WriteAllText("$stem.report.json", ($report | ConvertTo-Json -Depth 6), [Text.UTF8Encoding]::new($false))

$remoteHashes = [ordered]@{{}}
foreach ($ext in @('stdout.log', 'stderr.log', 'report.json', 'state.json')) {{
    $remoteHashes[$ext] = (Get-FileHash -Algorithm SHA256 -LiteralPath "$stem.$ext").Hash.ToLowerInvariant()
}}
$report['RemoteLogHashes'] = $remoteHashes
Write-Output ("REPORT_JSON=" + ($report | ConvertTo-Json -Depth 6 -Compress))
"""


def parse_json_marker(text: str, marker: str) -> Dict[str, Any]:
    for line in text.splitlines():
        if line.startswith(marker):
            return json.loads(line[len(marker):])
    raise ValueError(f"Missing {marker} in remote output")


def validate_pre_audit_json(audit: Dict[str, Any]) -> Dict[str, Any]:
    required = {
        "Head", "RemoteMain", "RemoteBranch", "RemoteProduct", "Clean", "Hashes",
        "FixturesPySha256", "CasesIncSha256", "LibompSystem32",
        "PythonExe", "PythonSha256", "PythonVersion", "PythonSysExecutable", "PythonBasePrefix",
        "GpuEnv", "EnumeratedDevices", "RuntimeDetails",
        "PMode", "BootUtc", "SysId", "AppId", "PhysAvailGiB", "CommitGiB",
        "CommitLimitGiB", "DedicatedGiB", "SharedGiB",
    }
    missing = sorted(required - set(audit.keys()))
    if missing:
        raise ValueError(f"Pre-audit missing required fields: {missing}")

    if audit["Head"] != PINNED["source_commit"] or audit["RemoteBranch"] != PINNED["source_commit"]:
        raise ValueError(f"Pre-audit source commit mismatch: {audit['Head']} / {audit['RemoteBranch']}")
    if audit["RemoteMain"] != PINNED["main_sha"]:
        raise ValueError(f"Pre-audit main SHA mismatch: {audit['RemoteMain']}")
    if audit["RemoteProduct"] != PINNED["product_sha"]:
        raise ValueError(f"Pre-audit product SHA mismatch: {audit['RemoteProduct']}")
    if _require_bool(audit["Clean"], "Clean") is not True:
        raise ValueError("Pre-audit repository is not clean")
    if audit["PMode"] != "Performance":
        raise ValueError(f"Pre-audit PMode != Performance: {audit['PMode']!r}")
    _require_nonempty_str(audit["BootUtc"], "BootUtc")
    _require_nonempty_str(audit["LibompSystem32"], "LibompSystem32")

    py_exe = _require_nonempty_str(audit["PythonExe"], "PythonExe")
    if py_exe != PINNED["python_exe"]:
        raise ValueError(f"Pre-audit PythonExe mismatch: {py_exe!r} != {PINNED['python_exe']!r}")
    py_sha = _require_nonempty_str(audit["PythonSha256"], "PythonSha256").lower()
    if not re.fullmatch(r"[0-9a-f]{64}", py_sha):
        raise ValueError(f"Pre-audit PythonSha256 invalid: {py_sha!r}")
    _require_nonempty_str(audit["PythonVersion"], "PythonVersion")
    py_sys_exe = _require_nonempty_str(audit["PythonSysExecutable"], "PythonSysExecutable")
    if py_sys_exe.lower() != PINNED["python_exe"].lower():
        raise ValueError(f"Pre-audit PythonSysExecutable mismatch: {py_sys_exe!r}")
    _require_nonempty_str(audit["PythonBasePrefix"], "PythonBasePrefix")

    validate_gpu_env_dict(audit["GpuEnv"])
    devs = audit["EnumeratedDevices"]
    if not isinstance(devs, list) or len(devs) != 1 or not re.match(r"^ROCm0: AMD Radeon.*8060S", str(devs[0])):
        raise ValueError(f"Pre-audit EnumeratedDevices unexpected: {devs!r}")

    rt_details = audit["RuntimeDetails"]
    if not isinstance(rt_details, dict):
        raise ValueError("Pre-audit RuntimeDetails must be an object")
    for rt_key in ("RuntimePolicy", "RuntimeDataTrees", "RuntimeDependenciesExternal", "RuntimeDependenciesDataTrees"):
        if rt_key not in rt_details:
            raise ValueError(f"Pre-audit RuntimeDetails missing {rt_key}")

    fix_h = _require_nonempty_str(audit["FixturesPySha256"], "FixturesPySha256").upper()
    if fix_h != PINNED["fixtures_py_sha256"]:
        raise ValueError(f"Pre-audit fixtures.py hash mismatch: {fix_h}")
    cases_h = _require_nonempty_str(audit["CasesIncSha256"], "CasesIncSha256").upper()
    if cases_h != PINNED["cases_inc_sha256"]:
        raise ValueError(f"Pre-audit cases.inc hash mismatch: {cases_h}")

    hashes = audit["Hashes"]
    if not isinstance(hashes, dict):
        raise ValueError("Pre-audit Hashes must be a dict")
    if hashes.get("ggml-hip.dll") == PINNED["normal_hip_dll_sha256"]:
        raise ValueError("Pre-audit detected normal build ggml-hip.dll instead of test build")
    for hkey, expected_h in EXPECTED_ARTIFACTS_SHA256.items():
        actual_h = hashes.get(hkey)
        if not isinstance(actual_h, str) or actual_h.upper() != expected_h:
            raise ValueError(f"Pre-audit Hashes.{hkey} mismatch: {actual_h!r} != {expected_h!r}")

    _require_int(audit["SysId"], "SysId", min_val=0)
    _require_int(audit["AppId"], "AppId", min_val=0)

    phys = _require_finite_number(audit["PhysAvailGiB"], "PhysAvailGiB", non_negative=True)
    if phys < MIN_PHYS_AVAIL_GIB:
        raise ValueError(f"Pre-audit PhysAvailGiB < {MIN_PHYS_AVAIL_GIB}: {phys}")
    commit = _require_finite_number(audit["CommitGiB"], "CommitGiB", non_negative=True)
    clim = _require_finite_number(audit["CommitLimitGiB"], "CommitLimitGiB", non_negative=True)
    if clim <= 0 or commit > clim:
        raise ValueError(f"Invalid pre-audit Commit/Limit: {commit}/{clim}")
    _require_finite_number(audit["DedicatedGiB"], "DedicatedGiB", non_negative=True)
    _require_finite_number(audit["SharedGiB"], "SharedGiB", non_negative=True)
    return audit


def _validate_mem_block(mem: Any, prefix: str) -> Tuple[float, float, float]:
    if not isinstance(mem, dict):
        raise ValueError(f"{prefix}.Mem must be an object")
    phys = _require_finite_number(mem.get("PhysAvailGiB"), f"{prefix}.Mem.PhysAvailGiB", non_negative=True)
    commit = _require_finite_number(mem.get("CommitGiB"), f"{prefix}.Mem.CommitGiB", non_negative=True)
    lim_key = "CommitLimGiB" if "CommitLimGiB" in mem else "CommitLimitGiB"
    clim = _require_finite_number(mem.get(lim_key), f"{prefix}.Mem.{lim_key}", non_negative=True)
    if clim <= 0 or commit > clim:
        raise ValueError(f"{prefix}.Mem Commit exceeds Limit: {commit}/{clim}")
    return phys, commit, clim


def _validate_wddm_block(wddm: Any, prefix: str) -> Tuple[float, float]:
    if not isinstance(wddm, dict):
        raise ValueError(f"{prefix}.Wddm must be an object")
    ded = _require_finite_number(wddm.get("DedicatedGiB"), f"{prefix}.Wddm.DedicatedGiB", non_negative=True)
    shr = _require_finite_number(wddm.get("SharedGiB"), f"{prefix}.Wddm.SharedGiB", non_negative=True)
    return ded, shr


def parse_and_verify_route_stderr(case_id: str, stderr: str) -> Dict[str, Any]:
    exp = EXPECTED_ROUTE[case_id]
    is_numerical = case_id in NUMERICAL_CASES
    expected_prefix = "FP3_ROUTE " if is_numerical else "FP3_REJECT "

    route_lines = [line for line in stderr.splitlines() if line.startswith("FP3_ROUTE ")]
    reject_lines = [line for line in stderr.splitlines() if line.startswith("FP3_REJECT ")]

    if is_numerical:
        if len(route_lines) != 1 or len(reject_lines) != 0:
            raise ValueError(f"Expected 1 FP3_ROUTE and 0 FP3_REJECT for {case_id}, got {len(route_lines)}/{len(reject_lines)}")
        target_line = route_lines[0]
    else:
        if len(reject_lines) != 1 or len(route_lines) != 0:
            raise ValueError(f"Expected 1 FP3_REJECT and 0 FP3_ROUTE for {case_id}, got {len(reject_lines)}/{len(route_lines)}")
        target_line = reject_lines[0]

    tokens = target_line.split()
    if len(tokens) < 3 or tokens[1] != case_id:
        raise ValueError(f"Malformed {expected_prefix.strip()} line for {case_id}: {target_line!r}")

    parsed: Dict[str, Any] = {}
    for field in tokens[2:]:
        key, sep, value = field.partition("=")
        if not sep or key in parsed or key not in exp or value != str(exp[key]):
            raise ValueError(f"Route diagnostic mismatch for {case_id}: {field!r}")
        parsed[key] = int(value) if isinstance(exp[key], int) else value
    if parsed != exp:
        raise ValueError(f"Incomplete route diagnostic fields for {case_id}")
    return parsed


def evaluate_report_dict(
    case_id: str,
    rep: Dict[str, Any],
    suite_baseline: Dict[str, Any],
    run_id: Optional[str] = None,
) -> Dict[str, Any]:
    validate_case_id(case_id)
    required_keys = {
        "CaseId", "Pid", "ProcessStartUtc", "StartUtc", "EndUtc",
        "ElapsedSeconds", "TimedOut", "Unconfirmed", "ExitCode", "MonitorError",
        "Pre", "DuringSamples", "DuringSampleErrors", "DuringPeakNote", "Post",
        "Stdout", "Stderr", "LogStem",
    }
    missing = sorted(required_keys - set(rep.keys()))
    if missing:
        return {
            "case_id": case_id,
            "status": "FAIL",
            "reason": f"Report missing required fields: {missing}",
            "unconfirmed": True,
        }

    reasons: List[str] = []
    try:
        if rep["CaseId"] != case_id:
            reasons.append(f"CaseId mismatch: expected {case_id!r}, got {rep['CaseId']!r}")
        pid = _require_int(rep["Pid"], "Pid", min_val=1)
        proc_start = _require_nonempty_str(rep["ProcessStartUtc"], "ProcessStartUtc")
        _require_nonempty_str(rep["StartUtc"], "StartUtc")
        _require_nonempty_str(rep["EndUtc"], "EndUtc")
        elapsed = _require_finite_number(rep["ElapsedSeconds"], "ElapsedSeconds", non_negative=True)
        timed_out = _require_bool(rep["TimedOut"], "TimedOut")
        unconfirmed = _require_bool(rep["Unconfirmed"], "Unconfirmed")
        if rep["ExitCode"] is None:
            reasons.append("process exit code unavailable (null)")
            exit_code = -1
        else:
            exit_code = _require_int(rep["ExitCode"], "ExitCode")

        if "GpuEnv" in rep:
            validate_gpu_env_dict(rep["GpuEnv"])
        if "PythonExe" in rep and rep["PythonExe"] != suite_baseline["PythonExe"]:
            reasons.append(f"PythonExe mismatch: {rep['PythonExe']!r}")
        if "PythonSha256" in rep and str(rep["PythonSha256"]).lower() != str(suite_baseline["PythonSha256"]).lower():
            reasons.append(f"PythonSha256 mismatch: {rep['PythonSha256']!r}")

        if not isinstance(rep["DuringSamples"], list):
            raise ValueError("DuringSamples must be a list")
        if not isinstance(rep["DuringSampleErrors"], list):
            raise ValueError("DuringSampleErrors must be a list")
        if rep["DuringSampleErrors"]:
            reasons.append(f"during sample error: {rep['DuringSampleErrors']}")
        if rep["MonitorError"] is not None and rep["MonitorError"] != "":
            reasons.append(f"monitor error: {rep['MonitorError']}")
        _require_nonempty_str(rep["DuringPeakNote"], "DuringPeakNote")

        log_stem = _require_nonempty_str(rep["LogStem"], "LogStem")
        if run_id is not None:
            exp_stem = expected_log_stem(run_id, case_id)
            if log_stem != exp_stem:
                reasons.append(f"LogStem mismatch: expected {exp_stem!r}, got {log_stem!r}")

        if not isinstance(rep["Stdout"], str) or not isinstance(rep["Stderr"], str):
            raise ValueError("Stdout/Stderr must be strings")

        if not isinstance(rep["Pre"], dict) or not isinstance(rep["Post"], dict):
            raise ValueError("Pre/Post must be objects")

        pre = rep["Pre"]
        pre_required = {"Mem", "Wddm", "PMode", "BootUtc", "SysId", "AppId"}
        pre_missing = sorted(pre_required - set(pre.keys()))
        if pre_missing:
            raise ValueError(f"Pre missing required fields: {pre_missing}")

        pre_phys, pre_commit, _ = _validate_mem_block(pre["Mem"], "Pre")
        pre_ded, _ = _validate_wddm_block(pre["Wddm"], "Pre")
        pre_sys_id = _require_int(pre["SysId"], "Pre.SysId", min_val=0)
        pre_app_id = _require_int(pre["AppId"], "Pre.AppId", min_val=0)
        _require_nonempty_str(pre["BootUtc"], "Pre.BootUtc")

        if pre_phys < MIN_PHYS_AVAIL_GIB:
            reasons.append(f"Pre PhysAvailGiB < {MIN_PHYS_AVAIL_GIB}: {pre_phys}")
        if pre["PMode"] != "Performance":
            reasons.append(f"Pre P-MODE != Performance: {pre['PMode']}")
        if pre["BootUtc"] != suite_baseline["BootUtc"]:
            reasons.append(f"Pre OS boot time mismatch: {pre['BootUtc']} != {suite_baseline['BootUtc']}")
        if (pre_commit - float(suite_baseline["CommitGiB"])) > MAX_DELTA_GIB:
            reasons.append(f"Pre suite Commit delta > {MAX_DELTA_GIB}: {pre_commit}")
        if (pre_ded - float(suite_baseline["DedicatedGiB"])) > MAX_DELTA_GIB:
            reasons.append(f"Pre suite Dedicated delta > {MAX_DELTA_GIB}: {pre_ded}")
        if pre_sys_id < int(suite_baseline["SysId"]) or pre_app_id < int(suite_baseline["AppId"]):
            reasons.append(f"Pre event cursor regressed vs baseline: Sys={pre_sys_id}, App={pre_app_id}")

        post = rep["Post"]
        post_required = {"Mem", "Wddm", "PMode", "BootUtc", "SysId", "AppId", "CommitDeltaGiB", "DedicatedDeltaGiB", "ResidualCount", "SysErrors", "AppErrors"}
        post_missing = sorted(post_required - set(post.keys()))
        if post_missing:
            raise ValueError(f"Post missing required fields: {post_missing}")

        phys, commit, _ = _validate_mem_block(post["Mem"], "Post")
        ded, _ = _validate_wddm_block(post["Wddm"], "Post")
        commit_delta = _require_finite_number(post["CommitDeltaGiB"], "Post.CommitDeltaGiB")
        ded_delta = _require_finite_number(post["DedicatedDeltaGiB"], "Post.DedicatedDeltaGiB")
        residual_count = _require_int(post["ResidualCount"], "Post.ResidualCount", min_val=0)
        post_sys_id = _require_int(post["SysId"], "Post.SysId", min_val=0)
        post_app_id = _require_int(post["AppId"], "Post.AppId", min_val=0)
        _require_nonempty_str(post["BootUtc"], "Post.BootUtc")
        if not isinstance(post["SysErrors"], list) or not isinstance(post["AppErrors"], list):
            raise ValueError("Post.SysErrors and Post.AppErrors must be lists")

        if post_sys_id < pre_sys_id or post_app_id < pre_app_id:
            reasons.append(f"Post event cursor regressed vs Pre: Sys {pre_sys_id}->{post_sys_id}, App {pre_app_id}->{post_app_id}")

        recomp_commit_delta = round(commit - pre_commit, 3)
        recomp_ded_delta = round(ded - pre_ded, 3)
        if abs(commit_delta - recomp_commit_delta) > 0.002:
            reasons.append(f"CommitDeltaGiB mismatch: reported {commit_delta}, recomputed {recomp_commit_delta}")
        if abs(ded_delta - recomp_ded_delta) > 0.002:
            reasons.append(f"DedicatedDeltaGiB mismatch: reported {ded_delta}, recomputed {recomp_ded_delta}")

        if timed_out:
            reasons.append("timeout (>60s)")
        if elapsed >= CASE_TIMEOUT_SEC:
            reasons.append(f"elapsed seconds >= {CASE_TIMEOUT_SEC}: {elapsed}")
        if unconfirmed:
            reasons.append("process stop or output unconfirmed")
        if rep["ExitCode"] is not None and exit_code != 0:
            reasons.append(f"process exit code {exit_code}")

        stdout = rep["Stdout"]
        stderr = rep["Stderr"]
        pass_lines = [line for line in stdout.splitlines() if line.startswith("PASS ")]
        if case_id in NUMERICAL_CASES:
            expected_sha = EXPECTED_REF_SHA256[case_id]
            expected_pass_line = f"PASS {case_id} reference SHA256 {expected_sha}"
            if pass_lines != [expected_pass_line] or "REFERENCE " in stdout:
                reasons.append(f"missing, duplicate, or mismatched PASS SHA256 line for {case_id}")
            if re.search(r"(?i)\b(skip|skipped|fallback)\b", stdout + "\n" + stderr):
                reasons.append("detected skip or CPU fallback marker in numerical case")
        else:
            expected_pass_line = f"PASS {case_id} allocation-only"
            if pass_lines != [expected_pass_line] or "reference SHA256" in stdout + stderr or "REFERENCE " in stdout:
                reasons.append(f"invalid allocation-only PASS for {case_id}")
            if re.search(r"(?i)\b(skip|skipped)\b", stdout + "\n" + stderr):
                reasons.append("detected skip marker in non-numerical case")

        route_diag: Optional[Dict[str, Any]] = None
        try:
            route_diag = parse_and_verify_route_stderr(case_id, stderr)
        except Exception as exc:
            reasons.append(str(exc))

        if phys < MIN_PHYS_AVAIL_GIB:
            reasons.append(f"post PhysAvailGiB < {MIN_PHYS_AVAIL_GIB}: {phys}")
        if commit_delta > MAX_DELTA_GIB:
            reasons.append(f"step CommitDeltaGiB > {MAX_DELTA_GIB}: {commit_delta}")
        if ded_delta > MAX_DELTA_GIB:
            reasons.append(f"step DedicatedDeltaGiB > {MAX_DELTA_GIB}: {ded_delta}")
        if (commit - float(suite_baseline["CommitGiB"])) > MAX_DELTA_GIB:
            reasons.append(f"suite Commit delta > {MAX_DELTA_GIB}: {commit} vs {suite_baseline['CommitGiB']}")
        if (ded - float(suite_baseline["DedicatedGiB"])) > MAX_DELTA_GIB:
            reasons.append(f"suite Dedicated delta > {MAX_DELTA_GIB}: {ded} vs {suite_baseline['DedicatedGiB']}")
        if post["PMode"] != "Performance":
            reasons.append(f"post P-MODE != Performance: {post['PMode']}")
        if post["BootUtc"] != suite_baseline["BootUtc"]:
            reasons.append(f"OS boot time changed: {post['BootUtc']} != {suite_baseline['BootUtc']}")
        if residual_count != 0:
            reasons.append(f"residual process count: {residual_count}")
        if post["SysErrors"]:
            reasons.append(f"new System error events: {len(post['SysErrors'])}")
        if post["AppErrors"]:
            reasons.append(f"new Application error events: {len(post['AppErrors'])}")

    except Exception as exc:
        return {
            "case_id": case_id,
            "status": "FAIL",
            "reason": f"Invalid report schema/values: {exc}",
            "unconfirmed": True,
        }

    status = "PASS" if not reasons else "FAIL"
    return {
        "case_id": case_id,
        "kind": "numerical" if case_id in NUMERICAL_CASES else "non_numerical",
        "status": status,
        "reason": "OK" if status == "PASS" else "; ".join(reasons),
        "pid": pid,
        "process_start_utc": proc_start,
        "elapsed_seconds": elapsed,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "unconfirmed": unconfirmed,
        "during_samples_count": len(rep["DuringSamples"]),
        "during_peak_note": rep["DuringPeakNote"],
        "expected_ref_sha256": EXPECTED_REF_SHA256.get(case_id),
        "route_diag": route_diag,
        "remote_log_hashes": rep.get("RemoteLogHashes"),
        "post_mem": post["Mem"],
        "post_wddm": post["Wddm"],
        "post_sys_id": post_sys_id,
        "post_app_id": post_app_id,
        "log_stem": log_stem,
    }


def evaluate_case_result(
    case_id: str,
    ssh_res: CommandResult,
    suite_baseline: Dict[str, Any],
    run_id: Optional[str] = None,
) -> Dict[str, Any]:
    validate_case_id(case_id)
    if ssh_res.returncode != 0:
        return {
            "case_id": case_id,
            "kind": "numerical" if case_id in NUMERICAL_CASES else "non_numerical",
            "status": "FAIL",
            "reason": f"SSH exited with code {ssh_res.returncode}: {ssh_res.stderr.strip()}",
            "ssh_exit": ssh_res.returncode,
            "unconfirmed": True,
        }
    try:
        rep = parse_json_marker(ssh_res.stdout, "REPORT_JSON=")
    except Exception as exc:
        return {
            "case_id": case_id,
            "kind": "numerical" if case_id in NUMERICAL_CASES else "non_numerical",
            "status": "FAIL",
            "reason": f"Audit/report JSON parse failure: {exc}",
            "ssh_exit": ssh_res.returncode,
            "unconfirmed": True,
        }
    return evaluate_report_dict(case_id, rep, suite_baseline, run_id=run_id)


def write_summary(summary_path: Path, summary: Dict[str, Any]) -> None:
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def collect_logs(
    run_id: str,
    dest_dir: Path,
    expected_cases: Sequence[str],
    case_results: Sequence[Dict[str, Any]],
    suite_baseline: Dict[str, Any],
    scp_runner: ScpRunner = default_scp_runner,
) -> Dict[str, Any]:
    if dest_dir.exists() and any(dest_dir.iterdir()):
        raise RuntimeError(f"Log destination already exists and is non-empty: {dest_dir}")
    remote_glob = f"{PINNED['remote_log_root'].replace(chr(92), '/')}/{run_id}-*"
    res = scp_runner(remote_glob, dest_dir, SSH_TIMEOUT_SEC)
    if res.returncode != 0:
        raise RuntimeError(f"scp log collection failed ({res.returncode}): {res.stderr}")

    expected_files: List[str] = []
    by_case = {c["case_id"]: c for c in case_results}
    re_evaluated: List[Dict[str, Any]] = []
    for cid in expected_cases:
        safe = safe_case_name(cid)
        prefix = f"{run_id}-{safe}"
        c_rec = by_case[cid]
        remote_hashes = c_rec.get("remote_log_hashes")
        if not isinstance(remote_hashes, dict):
            raise RuntimeError(f"Missing RemoteLogHashes for case {cid}")

        for ext in ("stdout.log", "stderr.log", "report.json", "state.json"):
            expected_files.append(f"{prefix}.{ext}")
            fpath = dest_dir / f"{prefix}.{ext}"
            if not fpath.is_file():
                raise RuntimeError(f"Missing collected log file: {fpath.name}")
            actual_hash = hashlib.sha256(fpath.read_bytes()).hexdigest().lower()
            expected_remote_hash = str(remote_hashes.get(ext, "")).lower()
            if not expected_remote_hash or actual_hash != expected_remote_hash:
                raise RuntimeError(
                    f"Remote vs collected SHA-256 mismatch for {fpath.name}: "
                    f"remote={expected_remote_hash!r}, collected={actual_hash!r}"
                )

        stdout_text = (dest_dir / f"{prefix}.stdout.log").read_bytes().decode("utf-8")
        stderr_text = (dest_dir / f"{prefix}.stderr.log").read_bytes().decode("utf-8")
        rep_data = json.loads((dest_dir / f"{prefix}.report.json").read_text(encoding="utf-8-sig"))
        st_data = json.loads((dest_dir / f"{prefix}.state.json").read_text(encoding="utf-8-sig"))
        exp_stem = expected_log_stem(run_id, cid)

        if (
            rep_data.get("CaseId") != cid
            or st_data.get("CaseId") != cid
            or rep_data.get("Pid") != c_rec.get("pid")
            or st_data.get("Pid") != c_rec.get("pid")
            or rep_data.get("ProcessStartUtc") != c_rec.get("process_start_utc")
            or st_data.get("ProcessStartUtc") != c_rec.get("process_start_utc")
            or rep_data.get("ExitCode") != 0
            or st_data.get("ExitCode") != 0
            or rep_data.get("TimedOut") is not False
            or st_data.get("TimedOut") is not False
            or rep_data.get("Unconfirmed") is not False
            or st_data.get("Unconfirmed") is not False
            or st_data.get("Status") != "Completed"
            or rep_data.get("LogStem") != exp_stem
            or st_data.get("LogStem") != exp_stem
        ):
            raise RuntimeError(f"Collected log metadata mismatch for case {cid}")

        if rep_data.get("Stdout") != stdout_text or rep_data.get("Stderr") != stderr_text:
            raise RuntimeError(f"Collected stdout/stderr content differs from report.json for case {cid}")

        re_eval = evaluate_report_dict(cid, rep_data, suite_baseline, run_id=run_id)
        if re_eval["status"] != "PASS":
            raise RuntimeError(f"Collected report re-evaluation failed for {cid}: {re_eval['reason']}")
        re_evaluated.append({"case_id": cid, "status": re_eval["status"]})

    actual_files = sorted(p.name for p in dest_dir.iterdir() if p.is_file() and p.name != "SHA256SUMS")
    if actual_files != sorted(expected_files):
        raise RuntimeError(f"Unexpected file set in {dest_dir}: expected {len(expected_files)}, got {len(actual_files)}")

    lines = []
    for fname in actual_files:
        h = hashlib.sha256((dest_dir / fname).read_bytes()).hexdigest()
        lines.append(f"{h}  {fname}")
    (dest_dir / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "collected_count": len(actual_files),
        "remote_hash_verified": True,
        "re_evaluation_passed": True,
        "re_evaluated_count": len(re_evaluated),
        "sha256sums_path": str(dest_dir / "SHA256SUMS"),
    }


def run_suite(
    output_dir: Path,
    cases: Sequence[str] = CASES,
    run_id: Optional[str] = None,
    ssh_runner: SshRunner = default_ssh_runner,
    scp_runner: ScpRunner = default_scp_runner,
    pre_audit_only: bool = False,
    handoff_path: Path = DEFAULT_HANDOFF_JSON_PATH,
) -> Dict[str, Any]:
    verify_pinned_configuration(handoff_path=handoff_path)
    validated_cases = validate_suite_cases(cases)
    if run_id is None:
        run_id = "hip3d-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    if not re.fullmatch(r"hip3d-[A-Za-z0-9_-]+", run_id):
        raise ValueError(f"Invalid run_id: {run_id!r}")

    summary_path = output_dir / f"{run_id}-summary.json"
    logs_dir = output_dir / f"{run_id}-logs"
    if summary_path.exists() or logs_dir.exists():
        raise FileExistsError(f"Run output already exists for run_id={run_id}; refuse to overwrite")

    summary: Dict[str, Any] = {
        "run_id": run_id,
        "pre_audit_only": pre_audit_only,
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "pinned": PINNED,
        "expected_artifacts_sha256": EXPECTED_ARTIFACTS_SHA256,
        "pre_audit": None,
        "cases": [
            {
                "case_id": c,
                "kind": "numerical" if c in NUMERICAL_CASES else "non_numerical",
                "status": "NOT RUN",
            }
            for c in validated_cases
        ],
        "numerical_passed": 0,
        "numerical_total": len(NUMERICAL_CASES),
        "non_numerical_passed": 0,
        "non_numerical_total": len(NON_NUMERICAL_CASES),
        "gpu_cases_passed": False,
        "overall_status": "RUNNING",
        "stop_reason": None,
        "collected_logs": None,
    }
    write_summary(summary_path, summary)

    remote_cmd = build_remote_ssh_command()

    try:
        pre_res = ssh_runner(build_pre_audit_ps(), remote_cmd, SSH_TIMEOUT_SEC)
    except Exception as exc:
        summary["overall_status"] = "FAIL"
        summary["stop_reason"] = f"Pre-suite audit exception ({type(exc).__name__}): {exc}"
        summary["ended_utc"] = datetime.now(timezone.utc).isoformat()
        write_summary(summary_path, summary)
        return summary

    if pre_res.returncode != 0:
        summary["overall_status"] = "FAIL"
        summary["stop_reason"] = f"Pre-suite audit failed (SSH/PS exit {pre_res.returncode}): {pre_res.stderr.strip()}"
        summary["ended_utc"] = datetime.now(timezone.utc).isoformat()
        write_summary(summary_path, summary)
        return summary

    try:
        baseline = validate_pre_audit_json(parse_json_marker(pre_res.stdout, "AUDIT_JSON="))
    except Exception as exc:
        summary["overall_status"] = "FAIL"
        summary["stop_reason"] = f"Pre-suite audit validation failed: {exc}"
        summary["ended_utc"] = datetime.now(timezone.utc).isoformat()
        write_summary(summary_path, summary)
        return summary

    summary["pre_audit"] = baseline
    write_summary(summary_path, summary)

    if pre_audit_only:
        summary["overall_status"] = "PRE_AUDIT_PASS"
        summary["ended_utc"] = datetime.now(timezone.utc).isoformat()
        write_summary(summary_path, summary)
        return summary

    prev_sys_id = int(baseline["SysId"])
    prev_app_id = int(baseline["AppId"])

    for idx, case_id in enumerate(validated_cases):
        try:
            case_ps = build_case_ps(case_id, run_id, prev_sys_id, prev_app_id, baseline)
            case_res = ssh_runner(case_ps, remote_cmd, SSH_TIMEOUT_SEC)
            evaluated = evaluate_case_result(case_id, case_res, baseline, run_id=run_id)
        except Exception as exc:
            evaluated = {
                "case_id": case_id,
                "kind": "numerical" if case_id in NUMERICAL_CASES else "non_numerical",
                "status": "FAIL",
                "reason": f"Controller SSH/supervision exception ({type(exc).__name__}): {exc}; remote process state Unconfirmed",
                "unconfirmed": True,
            }

        summary["cases"][idx] = evaluated
        if evaluated["status"] != "PASS":
            summary["overall_status"] = "FAIL"
            summary["stop_reason"] = f"Stopped at case {case_id}: {evaluated['reason']}"
            summary["ended_utc"] = datetime.now(timezone.utc).isoformat()
            write_summary(summary_path, summary)
            return summary

        if case_id in NUMERICAL_CASES:
            summary["numerical_passed"] += 1
        else:
            summary["non_numerical_passed"] += 1

        prev_sys_id = int(evaluated["post_sys_id"])
        prev_app_id = int(evaluated["post_app_id"])
        write_summary(summary_path, summary)

    if (
        summary["numerical_passed"] != len(NUMERICAL_CASES)
        or summary["non_numerical_passed"] != len(NON_NUMERICAL_CASES)
    ):
        summary["overall_status"] = "FAIL"
        summary["stop_reason"] = "Case counts did not reach 6 numerical and 3 non-numerical PASS"
        summary["ended_utc"] = datetime.now(timezone.utc).isoformat()
        write_summary(summary_path, summary)
        return summary

    summary["gpu_cases_passed"] = True
    try:
        summary["collected_logs"] = collect_logs(
            run_id, logs_dir, validated_cases, summary["cases"], baseline, scp_runner=scp_runner
        )
    except Exception as exc:
        summary["overall_status"] = "FAIL"
        summary["stop_reason"] = f"Cases passed but log collection/verification failed: {exc}"
        summary["ended_utc"] = datetime.now(timezone.utc).isoformat()
        write_summary(summary_path, summary)
        return summary

    summary["overall_status"] = "PASS"
    summary["ended_utc"] = datetime.now(timezone.utc).isoformat()
    write_summary(summary_path, summary)
    return summary


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="HIP-3D serial FP3 GPU validation supervisor")
    parser.add_argument("--output-dir", type=Path, required=True, help="Controller output directory")
    parser.add_argument("--run-id", default=None, help="Explicit run identifier (must start with hip3d-)")
    parser.add_argument("--pre-audit-only", action="store_true", help="Run only pre-suite audit without launching GPU cases")
    args = parser.parse_args(argv)
    summary = run_suite(
        args.output_dir,
        run_id=args.run_id,
        pre_audit_only=args.pre_audit_only,
    )
    print(f"OVERALL={summary['overall_status']} RUN_ID={summary['run_id']}")
    return 0 if summary["overall_status"] in ("PASS", "PRE_AUDIT_PASS") else 1


if __name__ == "__main__":
    sys.exit(main())
