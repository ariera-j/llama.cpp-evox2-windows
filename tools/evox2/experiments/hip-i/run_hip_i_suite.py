#!/usr/bin/env python3
"""Serial supervisor for the reviewed HIP-2/3 cumulative fixture suite.

Derived from tools/evox2/experiments/hip3d/run_hip3d_suite.py and
tools/evox2/experiments/hip2e4/run_hip2e4_suite.py at bfa34ee6d1a46a1ac193a09b68ea445d96132ccb.
"""
from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path, PureWindowsPath
import re
import subprocess
import sys
import uuid
from typing import Any, Dict, List, Optional, Tuple

SSH_HOST = "evox2-runner@192.168.240.38"
SSH_OPTIONS: List[str] = [
    "-F", "/dev/null",
    "-o", "BatchMode=yes",
    "-o", "ControlMaster=no",
    "-o", "ControlPath=none",
    "-o", "StrictHostKeyChecking=yes",
    "-o", "ForwardAgent=no",
    "-o", "ServerAliveInterval=10",
    "-o", "ServerAliveCountMax=2",
    "-o", "ConnectionAttempts=1",
]

HANDOFF_PATH = Path(__file__).with_name("hip-i-handoff-20261129.json")
HANDOFF_SHA256 = "e8480a1fd4022cf07ec8ce85ed20a698a4633e453ba59e7ba55318b9d9f406bb"

PLACEMENT_CASE = "S-HC-PIN-REJECT"

HIP2_CASES: List[str] = [
    "1", "1-NC", "2", "2-C",
    "5", "6",
    "7", "8", "9", "9-Z",
    "S-HC-CPU", "S-HC-PIN-COPY", "S-ID-PIN-COPY", PLACEMENT_CASE,
]
SCHED_CASES = {"S-HC-CPU", "S-HC-PIN-COPY", "S-ID-PIN-COPY"}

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
HIP3_CASES = NUMERICAL_CASES + NON_NUMERICAL_CASES

CASES = HIP2_CASES + HIP3_CASES
NON_NUMERICAL_CASES = [PLACEMENT_CASE, *NON_NUMERICAL_CASES]
NUMERICAL_CASES = [case for case in CASES if case not in NON_NUMERICAL_CASES]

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

SCHED_EXPECTED: Dict[str, Dict[str, Any]] = {
    "S-HC-CPU": {
        "backend": "ROCm0", "weight": "ROCm0", "activation": "CPU->ROCm0",
        "dst": "ROCm0", "ids": "-", "split_copy": 1, "stage_h2d": 0,
        "id_copy": 0, "observed_span": 0, "observed_pitch": 0,
        "stage_d2h": 0, "host_reads": 0, "span": 0, "pitch": 0, "ops": 1, "sgemms": 1,
    },
    "S-HC-PIN-COPY": {
        "backend": "ROCm0", "weight": "ROCm0", "activation": "ROCm_Host->ROCm0",
        "dst": "ROCm0", "ids": "-", "split_copy": 1, "stage_h2d": 0,
        "id_copy": 0, "observed_span": 0, "observed_pitch": 0,
        "stage_d2h": 0, "host_reads": 0, "span": 0, "pitch": 0, "ops": 1, "sgemms": 1,
    },
    "S-ID-PIN-COPY": {
        "backend": "ROCm0", "weight": "ROCm0", "activation": "ROCm0->ROCm0",
        "dst": "ROCm0", "ids": "ROCm0", "split_copy": 0, "stage_h2d": 0,
        "id_copy": 1, "observed_span": 4104, "observed_pitch": 2048,
        "stage_d2h": 0, "host_reads": 0, "span": 0, "pitch": 0, "ops": 1, "sgemms": 2,
    },
}

SCHED_EXPECTED[PLACEMENT_CASE] = {
    "backend": "CPU", "weight": "ROCm0", "activation": "ROCm_Host", "dst": "ROCm_Host",
    "hip_buft": 0, "hip_op": 0, "cpu_buft": 1, "cpu_op": 1, "alloc": 1,
    "split_copy": 0, "id_copy": 0, "observed_span": 0, "observed_pitch": 0,
    "compute": 0, "ops": 0, "sgemms": 0, "stage_h2d": 0, "stage_d2h": 0,
    "host_reads": 0, "span": 0, "pitch": 0,
}

# Preserve implicit defaults for these runtime and dispatch overrides.
GPU_ENV_UNSET = (
    "HIP_LAUNCH_BLOCKING", "AMD_SERIALIZE_COPY",
    "GGML_CUDA_CUBLAS_COMPUTE_TYPE", "GGML_CUDA_DEVICES", "GGML_BACKEND_PATH",
)
# These ggml flags enable behavior only when atoi(value) is nonzero.
GPU_ENV_ZERO_OR_UNSET = ("GGML_CUDA_REGISTER_HOST", "GGML_CUDA_DISABLE_FUSION")
GPU_ENV_VARS: List[str] = [
    "GGML_CUDA_ENABLE_UNIFIED_MEMORY",
    "GGML_CUDA_NO_PINNED",
    "GGML_CUDA_NO_VMM",
    "HIP_VISIBLE_DEVICES",
    "ROCR_VISIBLE_DEVICES",
    "CUDA_VISIBLE_DEVICES",
    "GPU_DEVICE_ORDINAL",
    "HSA_OVERRIDE_GFX_VERSION",
    *GPU_ENV_UNSET,
    *GPU_ENV_ZERO_OR_UNSET,
]

MIN_PHYS_AVAIL_GIB = 16.0
MAX_DELTA_GIB = 4.0
MIN_DURING_PHYS_GIB = 1.0
MIN_DURING_COMMIT_HEADROOM_GIB = 1.0
CASE_TIMEOUT_SEC = 60.0
SSH_TIMEOUT_SEC = 180
COMPETING_PROC_REGEX = r"^(llama|llama-cli|llama-server|llama-bench|test-backend-ops|cmake|ninja|clang|clang\+\+|cl|msbuild|python)$"

@dataclass
class CommandResult:
    returncode: int
    stdout: str
    stderr: str


def build_remote_ssh_command() -> str:
    return f"powershell -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -EncodedCommand {_PS_STDIN_BOOTSTRAP}"


def default_ssh_runner(ps_script: str, remote_cmd: str, timeout_sec: int = SSH_TIMEOUT_SEC) -> CommandResult:
    cmd = ["ssh", *SSH_OPTIONS, SSH_HOST, remote_cmd]
    payload = base64.b64encode(ps_script.encode("utf-8")) + b"\n"
    proc = subprocess.run(cmd, input=payload, capture_output=True, timeout=timeout_sec)
    return CommandResult(
        proc.returncode,
        proc.stdout.decode("utf-8"),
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


def utc_timestamp(value: Any, name: str) -> tuple[datetime, int]:
    text = _require_nonempty_str(value, name)
    match = re.fullmatch(
        r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})(?:\.([0-9]{1,7}))?(?:Z|\+00:00)",
        text,
    )
    if not match:
        raise ValueError(f"{name} must be an ISO 8601 UTC timestamp: {text!r}")
    # Keep the seventh fractional digit for Windows' 100 ns timestamp resolution.
    return datetime.fromisoformat(match[1]), int((match[2] or "").ljust(7, "0"))


def validate_gpu_env_dict(gpu_env: Any) -> Dict[str, Optional[str]]:
    if not isinstance(gpu_env, dict) or gpu_env.keys() != set(GPU_ENV_VARS):
        raise ValueError("GpuEnv must be an object")
    if any(value is not None and not isinstance(value, str) for value in gpu_env.values()):
        raise ValueError("GpuEnv values must be strings or null")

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

    for key in GPU_ENV_UNSET:
        if gpu_env[key] is not None:
            raise ValueError(f"GPU override must be unset: {key}={gpu_env[key]!r}")
    for key in GPU_ENV_ZERO_OR_UNSET:
        if gpu_env[key] not in (None, "0"):
            raise ValueError(f"GPU flag must be unset or 0: {key}={gpu_env[key]!r}")

    return {k: (None if gpu_env[k] is None else str(gpu_env[k])) for k in GPU_ENV_VARS}


def _ps_gpu_env_check_snippet() -> str:
    var_list = ", ".join(f"'{v}'" for v in GPU_ENV_VARS)
    return rf"""
$legacy = '(?i)[\\/]ROCm[\\/]7\.2(?:[\\/]|$)'
$env:Path = ($env:Path -split ';' | Where-Object {{ $_.Trim('"') -notmatch $legacy }}) -join ';'
$auditedGpuVars = @({var_list})
Get-ChildItem Env: | Where-Object {{
    $_.Name -notin $auditedGpuVars -and $_.Name -match '^(HIP|ROCM|HSA|LLVM|CMAKE)' -and $_.Value -match $legacy
}} | ForEach-Object {{ Remove-Item -LiteralPath "Env:$($_.Name)" }}
if (($env:Path -split ';' | Where-Object {{ $_.Trim('"') -match $legacy }}).Count -gt 0) {{ throw 'Failed to strip ROCm 7.2 from PATH' }}

$gpuEnv = [ordered]@{{}}
foreach ($vName in $auditedGpuVars) {{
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
foreach ($key in {ps_array(GPU_ENV_UNSET)}) {{
    if ($null -ne $gpuEnv[$key]) {{ throw "GPU override must be unset: $key=$($gpuEnv[$key])" }}
}}
foreach ($key in {ps_array(GPU_ENV_ZERO_OR_UNSET)}) {{
    if ($null -ne $gpuEnv[$key] -and $gpuEnv[$key] -cne '0') {{
        throw "GPU flag must be unset or 0: $key=$($gpuEnv[$key])"
    }}
}}
"""


def _validate_mem_block(mem: Any, prefix: str) -> Tuple[float, float, float]:
    if not isinstance(mem, dict):
        raise ValueError(f"{prefix}.Mem must be an object")
    phys = _require_finite_number(mem.get("PhysAvailGiB"), f"{prefix}.Mem.PhysAvailGiB", non_negative=True)
    commit = _require_finite_number(mem.get("CommitGiB"), f"{prefix}.Mem.CommitGiB", non_negative=True)
    lim_key = "CommitLimGiB" if "CommitLimGiB" in mem else "CommitLimitGiB"
    clim = _require_finite_number(mem.get(lim_key), f"{prefix}.Mem.{lim_key}", non_negative=True)
    if clim <= 0 or commit >= clim:
        raise ValueError(f"{prefix}.Mem has no commit headroom: {commit}/{clim}")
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


def parse_and_verify_sched_route(case_id: str, stderr: str) -> Dict[str, Any]:
    exp = SCHED_EXPECTED[case_id]
    lines = [line for line in stderr.splitlines() if line.startswith(case_id + " ")]
    if len(lines) != 1:
        raise ValueError(f"missing scheduler route diagnostic or duplicate for {case_id}")
    fields = lines[0].split()[1:]
    parsed = {}
    for field in fields:
        key, sep, value = field.partition("=")
        if not sep or key in parsed or key not in exp or value != str(exp[key]):
            raise ValueError(f"scheduler route mismatch: {field}")
        parsed[key] = int(value) if isinstance(exp[key], int) else value
    if parsed != exp:
        raise ValueError(f"scheduler route mismatch: incomplete fields for {case_id}")
    return parsed


def evaluate_report_dict(
    case_id: str,
    rep: Dict[str, Any],
    suite_baseline: Dict[str, Any],
    run_id: str,
    previous: tuple[int, int],
    handoff: dict,
) -> Dict[str, Any]:
    validate_case_id(case_id)
    required_keys = {
        "CaseId", "Pid", "ProcessStartUtc", "StartUtc", "EndUtc",
        "ElapsedSeconds", "TimedOut", "Unconfirmed", "ExitCode", "MonitorError",
        "Pre", "DuringSamples", "DuringSampleErrors", "DuringPeakNote", "Post",
        "Stdout", "Stderr", "LogStem", "GpuEnv", "PythonExe", "PythonSha256", "Command",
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
        if not (utc_timestamp(rep["StartUtc"], "StartUtc")
                <= utc_timestamp(proc_start, "ProcessStartUtc")
                <= utc_timestamp(rep["EndUtc"], "EndUtc")):
            reasons.append("UTC timestamps out of order: expected StartUtc <= ProcessStartUtc <= EndUtc")
        elapsed = _require_finite_number(rep["ElapsedSeconds"], "ElapsedSeconds", non_negative=True)
        timed_out = _require_bool(rep["TimedOut"], "TimedOut")
        unconfirmed = _require_bool(rep["Unconfirmed"], "Unconfirmed")
        if rep["ExitCode"] is None:
            reasons.append("process exit code unavailable (null)")
            exit_code = -1
        else:
            exit_code = _require_int(rep["ExitCode"], "ExitCode")

        if validate_gpu_env_dict(rep["GpuEnv"]) != suite_baseline["GpuEnv"]:
            reasons.append("GPU environment changed since pre-audit")
        if rep["Command"] != expected_command(case_id, handoff):
            reasons.append("Unexpected fixture command or DLL path")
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
        peak_note = _require_nonempty_str(rep["DuringPeakNote"], "DuringPeakNote")
        if not rep["DuringSamples"] and not peak_note.startswith("unmeasured"):
            reasons.append("No in-process sample, but peak is marked as measured")
        for index, sample in enumerate(rep["DuringSamples"]):
            prefix = f"DuringSamples[{index}]"
            for field in ("ElapsedSec", "ProcWsMiB", "ProcPrivMiB"):
                _require_finite_number(sample[field], f"{prefix}.{field}", non_negative=True)
            phys_sample = _require_finite_number(sample["PhysAvailGiB"], f"{prefix}.PhysAvailGiB", non_negative=True)
            commit_sample = _require_finite_number(sample["CommitGiB"], f"{prefix}.CommitGiB", non_negative=True)
            limit_sample = _require_finite_number(sample["CommitLimitGiB"], f"{prefix}.CommitLimitGiB", non_negative=True)
            if phys_sample <= MIN_DURING_PHYS_GIB or limit_sample - commit_sample <= MIN_DURING_COMMIT_HEADROOM_GIB:
                reasons.append(f"In-process resource exhaustion at {prefix}: physical {phys_sample} GiB, "
                               f"commit headroom {limit_sample - commit_sample} GiB")

        log_stem = _require_nonempty_str(rep["LogStem"], "LogStem")
        exp_stem = expected_log_stem(run_id, case_id, handoff)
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
        if abs(pre_commit - suite_baseline["CommitGiB"]) > MAX_DELTA_GIB:
            reasons.append(f"Pre suite Commit delta > {MAX_DELTA_GIB}: {pre_commit}")
        if abs(pre_ded - suite_baseline["DedicatedGiB"]) > MAX_DELTA_GIB:
            reasons.append(f"Pre suite Dedicated delta > {MAX_DELTA_GIB}: {pre_ded}")
        if pre_sys_id < previous[0] or pre_app_id < previous[1]:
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

        route_diag = validate_case_output(case_id, rep["Stdout"], rep["Stderr"], handoff)

        if phys < MIN_PHYS_AVAIL_GIB:
            reasons.append(f"post PhysAvailGiB < {MIN_PHYS_AVAIL_GIB}: {phys}")
        if abs(commit - pre_commit) > MAX_DELTA_GIB:
            reasons.append(f"step CommitDeltaGiB > {MAX_DELTA_GIB}: {commit_delta}")
        if abs(ded - pre_ded) > MAX_DELTA_GIB:
            reasons.append(f"step DedicatedDeltaGiB > {MAX_DELTA_GIB}: {ded_delta}")
        if abs(commit - suite_baseline["CommitGiB"]) > MAX_DELTA_GIB:
            reasons.append(f"suite Commit delta > {MAX_DELTA_GIB}: {commit} vs {suite_baseline['CommitGiB']}")
        if abs(ded - suite_baseline["DedicatedGiB"]) > MAX_DELTA_GIB:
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
        "expected_ref_sha256": handoff["suites"][case_group(case_id)]["reference_sha256"].get(case_id),
        "route_diag": route_diag,
        "remote_log_hashes": rep.get("RemoteLogHashes"),
        "post_mem": post["Mem"],
        "post_wddm": post["Wddm"],
        "post_sys_id": post_sys_id,
        "post_app_id": post_app_id,
        "log_stem": log_stem,
    }



LOG_SUFFIXES = ("stdout.log", "stderr.log", "report.json", "state.json")
CACHE_ON = ("GGML_HIP", "GGML_BACKEND_DL", "FETCHCONTENT_FULLY_DISCONNECTED")
CACHE_OFF = ("GGML_CPU_ALL_VARIANTS", "GGML_NATIVE", "LLAMA_BUILD_UI", "LLAMA_USE_PREBUILT_UI")
_PS_STDIN_BOOTSTRAP = base64.b64encode(
    ("try { $ErrorActionPreference='Stop'; $payload=[Console]::In.ReadLine(); "
     "$code=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($payload)); "
     "$mutex=[Threading.Mutex]::new($false,'Global\\Evox2-HipI1-SingleWorker'); "
     "try { if (!$mutex.WaitOne(0)) { throw 'Another HIP-I1 operation holds the worker' }; "
     "try { & ([scriptblock]::Create($code)) } finally { $mutex.ReleaseMutex() } } "
     "finally { $mutex.Dispose() }; exit 0 } "
     "catch { [Console]::Error.WriteLine($_.ToString()); exit 1 }").encode("utf-16le")
).decode("ascii")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def unique_json(data: str) -> dict:
    def checked_object(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"Duplicate JSON field: {key}")
            obj[key] = value
        return obj

    def invalid_constant(value):
        raise ValueError(f"Invalid JSON constant: {value}")

    result = json.loads(data, object_pairs_hook=checked_object, parse_constant=invalid_constant)
    if not isinstance(result, dict):
        raise ValueError("Expected JSON object")
    return result


def load_handoff() -> dict:
    raw = HANDOFF_PATH.read_bytes()
    if sha256(raw) != HANDOFF_SHA256:
        raise ValueError("Handoff SHA-256 mismatch")
    handoff = unique_json(raw.decode("utf-8"))
    for group, order in (("hip2", HIP2_CASES), ("hip3", HIP3_CASES)):
        suite = handoff["suites"][group]
        if suite["order"] != order or set(suite["reference_sha256"]) != set(order) - set(NON_NUMERICAL_CASES):
            raise ValueError(f"Handoff {group} catalog/reference coverage mismatch")
    return handoff


def case_group(case_id: str) -> str:
    validate_case_id(case_id)
    return "hip2" if case_id in HIP2_CASES else "hip3"


def validate_case_id(case_id: str) -> None:
    if case_id not in CASES:
        raise ValueError(f"Unknown case: {case_id!r}")


def validate_run_id(run_id: str) -> None:
    if not re.fullmatch(r"hip-i1-[a-z0-9][a-z0-9-]{0,62}", run_id):
        raise ValueError(f"Invalid run ID: {run_id!r}")


def expected_log_stem(run_id: str, case_id: str, handoff: dict) -> str:
    validate_run_id(run_id)
    return str(PureWindowsPath(handoff["remote_log_root"], f"{run_id}-{case_group(case_id)}-{case_id}"))


def fixture_path(group: str, handoff: dict) -> str:
    return str(PureWindowsPath(handoff["worktree"], "tools", "evox2", group + "a", "fixtures.py"))


def fixture_args(case_id: str, handoff: dict) -> str:
    fixture = fixture_path(case_group(case_id), handoff)
    dll = PureWindowsPath(handoff["test_build"]["bin_dir"], "ggml-hip.dll")
    return f'-I -B -X utf8 "{fixture}" gpu --case {case_id} --dll "{dll}"'


def expected_command(case_id: str, handoff: dict) -> str:
    return f'{handoff["python_exe"]} {fixture_args(case_id, handoff)}'


def marker_lines(text: str, labels: str) -> list[str]:
    return [line for line in text.splitlines() if re.match(rf"^\s*(?:{labels})(?:\s|$)", line, re.I)]


def validate_case_output(case_id: str, stdout: str, stderr: str, handoff: dict) -> dict:
    group = case_group(case_id)
    ref = handoff["suites"][group]["reference_sha256"].get(case_id)
    verdict = f"PASS {case_id} reference SHA256 {ref}" if ref else f"PASS {case_id} allocation-only"
    if marker_lines(stdout, "PASS|REFERENCE|FAIL") != [verdict] or marker_lines(stderr, "PASS|REFERENCE|FAIL"):
        raise ValueError(f"Invalid, foreign or duplicate PASS for {case_id}")
    if not ref and re.search(r"reference SHA256", stdout + "\n" + stderr, re.I):
        raise ValueError("Numerical reference marker in allocation-only case")
    if re.search(r"(?i)\b(skip|skipped|fallback)\b", stdout + "\n" + stderr):
        raise ValueError("Skip or fallback marker")
    if re.search(r"(?i)\b(HIP|ROCm|rocBLAS|hipBLASLt|GPU|CUDA)[ \t]+(error|failure)\b|"
                 r"\b(device lost|launch failure|out of memory|assertion failed|GGML_ASSERT)\b", stdout + "\n" + stderr):
        raise ValueError("Backend error diagnostic")

    diagnostic = r"FP3_ROUTE|FP3_REJECT|placement probe|" + "|".join(
        re.escape(cid) + r"(?=\s+backend=)" for cid in SCHED_EXPECTED
    )
    if marker_lines(stdout, diagnostic):
        raise ValueError("Route diagnostic on stdout")
    diagnostic_lines = marker_lines(stderr, diagnostic)
    if group == "hip3":
        if len(diagnostic_lines) != 1:
            raise ValueError("Conflicting FP3 diagnostics")
        return parse_and_verify_route_stderr(case_id, stderr)
    if case_id in SCHED_EXPECTED:
        if len(diagnostic_lines) != (2 if case_id == PLACEMENT_CASE else 1):
            raise ValueError("Conflicting HIP-2 scheduler diagnostics")
        route = parse_and_verify_sched_route(case_id, stderr)
        if case_id == PLACEMENT_CASE:
            expected_probe = f"placement probe {case_id} hip_buft=0 hip_op=0 cpu_buft=1 cpu_op=1"
            if marker_lines(stderr, "placement probe") != [expected_probe]:
                raise ValueError("HIP-2 placement probe mismatch")
        else:
            error_lines = marker_lines(stdout, "max relative error")
            match = re.fullmatch(r"max relative error (\S+) max condition (\S+)", error_lines[0]) if len(error_lines) == 1 else None
            if not match:
                raise ValueError("Missing or duplicate scheduler error diagnostic")
            route["max_relative_error"] = _require_finite_number(float(match[1]), "max relative error", non_negative=True)
            route["max_condition"] = _require_finite_number(float(match[2]), "max condition", non_negative=True)
        return route
    if diagnostic_lines:
        raise ValueError("Unexpected scheduler or FP3 route in direct HIP-2 case")
    # The pinned fixture and C++ harness check direct-case tolerances and SGEMM counts.
    return {}


def ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def ps_array(values) -> str:
    return "@(" + ", ".join(ps_quote(value) for value in values) + ")"


def ps_hash_table(records: dict) -> str:
    rows = []
    for name, digests in records.items():
        allowed = [digests] if isinstance(digests, str) else digests
        rows.append(f"    {ps_quote(name)} = {ps_array(allowed)}")
    return "[ordered]@{\n" + "\n".join(rows) + "\n}"


def build_common_ps(handoff: dict) -> str:
    return rf"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$utf8 = [Text.UTF8Encoding]::new($false, $true)
$env:GIT_OPTIONAL_LOCKS = '0'
$work = {ps_quote(handoff["worktree"])}
$bin = {ps_quote(handoff["test_build"]["bin_dir"])}
$py = {ps_quote(handoff["python_exe"])}
$source = {ps_quote(handoff["source_commit"])}
Set-Location -LiteralPath $work

function Get-PinnedHashes($root, $pins) {{
    $result = [ordered]@{{}}
    foreach ($key in $pins.Keys) {{
        $path = Join-Path $root $key
        $item = Get-Item -LiteralPath $path
        if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {{
            throw "Invalid pinned file: $path"
        }}
        $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash.ToLowerInvariant()
        if ($pins[$key] -notcontains $hash) {{ throw "SHA-256 mismatch: $path ($hash)" }}
        $result[$key] = $hash
    }}
    return $result
}}

$head = @(& git.exe rev-parse HEAD)
if ($LASTEXITCODE -ne 0 -or $head.Count -ne 1 -or $head[0] -cne $source) {{ throw 'Unexpected worktree HEAD' }}
$branch = @(& git.exe symbolic-ref --quiet --short HEAD)
if ($LASTEXITCODE -eq 1 -and !$branch.Count) {{ $branch = @('(detached)') }}
elseif ($LASTEXITCODE -ne 0 -or $branch.Count -ne 1 -or $branch[0] -cne {ps_quote(handoff["branch"])}) {{
    throw 'Unexpected worktree branch'
}}
$status = @(& git.exe status --porcelain --untracked-files=all)
if ($LASTEXITCODE -ne 0 -or $status.Count -ne 0) {{ throw 'Worktree is dirty or git status failed' }}

$sourceHashes = Get-PinnedHashes $work ({ps_hash_table(handoff["sources_sha256"])})
$hashes = Get-PinnedHashes $bin ({ps_hash_table(handoff["test_build"]["artifacts_sha256"])})
$pyHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $py).Hash.ToLowerInvariant()
if ($pyHash -cne {ps_quote(handoff["python_sha256"])}) {{ throw 'Python SHA-256 mismatch' }}
$libomp = Join-Path $env:SystemRoot 'System32\libomp140.x86_64.dll'
$libompHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $libomp).Hash.ToLowerInvariant()
if ($libompHash -cne {ps_quote(handoff["libomp_sha256"])}) {{ throw 'System32 libomp SHA-256 mismatch' }}

{_ps_gpu_env_check_snippet()}

foreach ($key in @('ROCBLAS_TENSILE_LIBPATH','HIPBLASLT_TENSILE_LIBPATH','HSA_XNACK','HSA_ENABLE_SDMA','AMD_SERIALIZE_KERNEL')) {{
    if ([Environment]::GetEnvironmentVariable($key)) {{ throw "Unexpected execution override: $key" }}
}}
Import-Module (Join-Path $work 'tools\evox2\lib\Evox2.Common.psm1')

function Get-VerifiedManifest($binaryDir) {{
    $manifest = Get-Content -LiteralPath (Join-Path $binaryDir 'evox2-build.json') -Raw | ConvertFrom-Json
    $rt = Test-Evox2RuntimeArtifacts -Executable (Join-Path $binaryDir 'llama-cli.exe') -Manifest $manifest
    if ($manifest.BuildIdentity.Status -cne 'Verified' -or $manifest.Source.Commit -cne $source -or
        $manifest.Backend -cne 'ROCm' -or $rt.Status -cne 'Verified' -or $rt.Scope -cne 'RuntimeDependenciesV1') {{
        throw "Manifest identity/runtime verification failed: $binaryDir $($rt.Issues -join ', ')"
    }}
    $rp = $manifest.Runtime.RuntimePolicy
    if ($rp.Mode -cne 'TheRockUnified' -or $rp.ExpectedSdkVersion -cne '10.0.0' -or
        $rp.ObservedSdkVersion -cne '10.0.0' -or $rp.AmdGpuTarget -cne 'gfx1151' -or
        $rp.Verification -cne 'DllAndRuntimeDataHashesVerified' -or $rp.StagingPerformed -ne $true) {{
        throw "TheRock runtime provenance mismatch: $binaryDir"
    }}
    return $manifest
}}
$manifest = Get-VerifiedManifest $bin

function Get-CompetingProcesses {{
    Get-Process | Where-Object {{ $_.ProcessName -match '{COMPETING_PROC_REGEX}' }}
}}
"""


def build_pre_audit_ps(handoff: dict) -> str:
    normal = handoff["normal_build"]
    base_flags = [f"{name}:BOOL=ON" for name in CACHE_ON] + [f"{name}:BOOL=OFF" for name in CACHE_OFF]
    refs = {
        "main": handoff["main_sha"], handoff["branch"]: handoff["source_commit"],
        handoff["product_branch"]: handoff["product_sha"],
    }
    return build_common_ps(handoff) + HOST_SNAPSHOT_PS + rf"""
function Get-RemoteCommit($name) {{
    $ref = 'refs/heads/' + $name
    $rows = @(& git.exe ls-remote --exit-code origin $ref)
    if ($LASTEXITCODE -ne 0 -or $rows.Count -ne 1 -or $rows[0] -cnotmatch '^[0-9a-f]{{40}}\t') {{
        throw "Invalid GitHub ref result for $ref"
    }}
    $fields = $rows[0] -split '	'
    if ($fields.Count -ne 2 -or $fields[1] -cne $ref) {{ throw "GitHub ref name mismatch: $ref" }}
    return $fields[0]
}}
$refs = [ordered]@{{}}
$expectRefs = {ps_hash_table(refs)}
foreach ($name in $expectRefs.Keys) {{
    $refs[$name] = Get-RemoteCommit $name
    if ($refs[$name] -cne $expectRefs[$name][0]) {{ throw "GitHub SHA mismatch: $name" }}
}}
& git.exe merge-base --is-ancestor {ps_quote(handoff["hip2_final_sha"])} $source
if ($LASTEXITCODE -ne 0) {{ throw 'HIP-2 final SHA is not an ancestor of cumulative SHA' }}

$normalBin = {ps_quote(normal["bin_dir"])}
$normalHashes = Get-PinnedHashes $normalBin ({ps_hash_table(normal_build_pins(handoff))})
$normalManifest = Get-VerifiedManifest $normalBin
$flags = {ps_array(base_flags)}
$cacheResult = [ordered]@{{}}
foreach ($entry in @('normal', 'test')) {{
    $build = if ($entry -eq 'normal') {{ {ps_quote(normal["build_dir"])} }} else {{ {ps_quote(handoff["test_build"]["build_dir"])} }}
    $cache = @(Get-Content -LiteralPath (Join-Path $build 'CMakeCache.txt'))
    foreach ($flag in $flags) {{
        if (@($cache | Where-Object {{ $_ -ceq $flag }}).Count -ne 1) {{ throw "CMake flag mismatch: $entry $flag" }}
    }}
    $target = @($cache | Where-Object {{ $_ -cmatch '^AMDGPU_TARGETS:[^=]+=gfx1151$' }})
    $exp = @($cache | Where-Object {{ $_ -cmatch '^GGML_HIP_ROCMFP4_TEST:' }})
    $ninjaPath = Join-Path $build 'CMakeFiles\impl-Release.ninja'
    $ninja = (Get-Content -LiteralPath $ninjaPath -Raw).Replace('\', '/')
    $objects = @(@('hip2a', 'hip3a') | Where-Object {{ $ninja.Contains("tools/evox2/$_/harness.cpp.obj") }})
    $enabled = $ninja.Contains('-DGGML_HIP_ROCMFP4_TEST')
    if ($target.Count -ne 1 -or
        ($entry -eq 'test' -and ($exp.Count -ne 1 -or $exp[0] -cne 'GGML_HIP_ROCMFP4_TEST:BOOL=ON' -or !$enabled -or $objects.Count -ne 2)) -or
        ($entry -eq 'normal' -and ($enabled -or $objects.Count -ne 0 -or ($exp.Count -gt 0 -and ($exp.Count -ne 1 -or $exp[0] -cne 'GGML_HIP_ROCMFP4_TEST:BOOL=OFF'))))) {{
        throw "CMake target, test build flag or harness mismatch: $entry"
    }}
    $cacheResult[$entry] = [ordered]@{{ Flags = $flags; Target = 'gfx1151'; TestEnabled = $enabled; Harnesses = $objects }}
}}

$vs = Join-Path ([Environment]::GetEnvironmentVariable('ProgramFiles(x86)')) 'Microsoft Visual Studio\2022\BuildTools'
$vsDev = Join-Path $vs 'Common7\Tools\VsDevCmd.bat'
$vars = cmd.exe /d /c "`"$vsDev`" -arch=x64 -host_arch=x64 -no_logo >nul && set"
if ($LASTEXITCODE -ne 0) {{ throw 'VsDevCmd failed' }}
foreach ($line in $vars) {{
    if ($line -match '^([^=]+)=(.*)$' -and $Matches[1] -ieq 'Path') {{ $env:Path = $Matches[2] }}
}}
function Read-Exports($path) {{
    $rows = @(& dumpbin.exe /nologo /exports $path)
    if ($LASTEXITCODE -ne 0) {{ throw "dumpbin exports failed: $path" }}
    foreach ($row in $rows) {{
        if ($row -cmatch '^\s+\d+\s+[0-9A-Fa-f]+\s+[0-9A-Fa-f]+\s+([A-Za-z0-9_]+)\b') {{ $Matches[1] }}
    }}
}}
$normalExports = @(Read-Exports (Join-Path $normalBin 'ggml-hip.dll') | Where-Object {{ $_ -cmatch '^evox2_hip' }})
$testExports = @(Read-Exports (Join-Path $bin 'ggml-hip.dll') | Where-Object {{ $_ -cmatch '^evox2_hip' }} | Sort-Object)
$expectedExports = {ps_array(sorted(handoff["test_build"]["hip_evox2_exports"]))}
if ($normalExports.Count -ne 0 -or ($testExports -join ',') -cne ($expectedExports -join ',')) {{
    throw 'Normal/test PE exports mismatch'
}}
$baseDll = Join-Path $bin 'ggml-base.dll'
$baseExports = @(Read-Exports $baseDll)
foreach ($symbol in {ps_array(handoff["test_build"]["base_fp3_exports"])}) {{
    if (@($baseExports | Where-Object {{ $_ -ceq $symbol }}).Count -ne 1) {{ throw "Missing CPU codec export: $symbol" }}
}}
$deps = @(& dumpbin.exe /nologo /dependents $baseDll)
if ($LASTEXITCODE -ne 0 -or ($deps -match '^\s*(?:ggml-hip|amdhip\w*|rocblas|hipblas\w*|libhipblaslt)\.dll\s*$')) {{
    throw 'Failed to confirm CPU-only codec dependencies'
}}
foreach ($probe in @(@{{ File='ggml.dll'; Name='ggml_backend_load' }}, @{{ File='ggml-cpu.dll'; Name='ggml_backend_init' }})) {{
    if (@(Read-Exports (Join-Path $bin $probe.File)) -cnotcontains $probe.Name) {{ throw "Missing $($probe.Name)" }}
}}

# Keep other ROCm builds out of target lookup and use explicit fixture/DLL paths.
$env:Path = "$bin;$env:SystemRoot\System32;$env:SystemRoot"
Set-Location -LiteralPath $bin
$competing = @(Get-CompetingProcesses)
if ($competing.Count -gt 0) {{ throw 'Competing process present before audit probes' }}
$auditStartBoot = Get-BootUtc
$auditStartSys = [int64](Get-WinEvent -LogName System -MaxEvents 1).RecordId
$auditStartApp = [int64](Get-WinEvent -LogName Application -MaxEvents 1).RecordId
$auditStartPMode = Get-Evox2PModeMetadata
$auditStartMem = Get-MemSnapshot
$auditStartWddm = Get-WddmSnapshot
if (!$auditStartPMode.ProbeSucceeded -or $auditStartPMode.Mode -cne 'Performance' -or
    $auditStartMem.PhysAvailGiB -lt {MIN_PHYS_AVAIL_GIB} -or $auditStartMem.CommitGiB -ge $auditStartMem.CommitLimGiB) {{
    throw 'Host safety gate failed before audit probes'
}}
$devices = @(& (Join-Path $bin 'llama-cli.exe') --list-devices | ForEach-Object {{ $_.Trim() }} |
    Where-Object {{ $_ -ne '' -and $_ -ne 'Available devices:' }})
if ($LASTEXITCODE -ne 0 -or $devices.Count -ne 1 -or $devices[0] -cnotmatch '^ROCm0: AMD Radeon.*8060S\b') {{
    throw 'Device enumeration mismatch'
}}
$pyVersion = @(& $py --version)
if ($LASTEXITCODE -ne 0 -or $pyVersion.Count -ne 1 -or $pyVersion[0] -cne {ps_quote(handoff["python_version"])}) {{
    throw 'Python version mismatch'
}}
$pyIdentity = & $py -I -B -c "import json,sys; print(json.dumps(dict(executable=sys.executable,prefix=sys.prefix,base_prefix=sys.base_prefix)))"
if ($LASTEXITCODE -ne 0) {{ throw 'Failed to query Python identity' }}
$pyIdentity = $pyIdentity | ConvertFrom-Json
if ($pyIdentity.executable -ine $py -or !$pyIdentity.prefix -or $pyIdentity.prefix -ine $pyIdentity.base_prefix) {{
    throw 'Python interpreter identity mismatch'
}}

$fix2 = {ps_quote(fixture_path("hip2", handoff))}
$fix3 = {ps_quote(fixture_path("hip3", handoff))}
$catalogRows = @(Get-Content -LiteralPath (Join-Path $work 'tools\evox2\hip2a\cases.inc') | Where-Object {{ $_.StartsWith('CASE(') }})
$catalogHasher = [Security.Cryptography.SHA256]::Create()
try {{
    $catalogHash = [BitConverter]::ToString($catalogHasher.ComputeHash($utf8.GetBytes(($catalogRows -join "`n")))).Replace('-', '').ToLowerInvariant()
}} finally {{ $catalogHasher.Dispose() }}
if ($catalogHash -cne {ps_quote(handoff["hip2_catalog_rows_sha256"])}) {{ throw 'HIP-2 catalog row hash mismatch' }}
$enum2 = @(& $py -I -B $fix2 enumerate)
if ($LASTEXITCODE -ne 0) {{ throw 'HIP-2 enumerate failed' }}
$enum3 = @(& $py -I -B $fix3 enumerate)
if ($LASTEXITCODE -ne 0) {{ throw 'HIP-3 enumerate failed' }}
$ref2 = @(& $py -I -B $fix2 reference)
if ($LASTEXITCODE -ne 0) {{ throw 'HIP-2 reference failed' }}
foreach ($cid in {ps_array([case for case in HIP2_CASES if case in SCHED_CASES])}) {{
    $rows = @(& $py -I -B $fix2 reference --case $cid)
    if ($LASTEXITCODE -ne 0) {{ throw "HIP-2 reference failed: $cid" }}
    $ref2 += $rows
}}
$ref3 = @(& $py -I -B $fix3 reference --codec $baseDll)
if ($LASTEXITCODE -ne 0) {{ throw 'HIP-3 reference failed' }}

$competing = @(Get-CompetingProcesses)
if ($competing.Count -gt 0) {{ throw 'Competing or residual process after audit probes' }}
$pmode = Get-Evox2PModeMetadata
if (!$pmode.ProbeSucceeded -or $pmode.Mode -cne 'Performance') {{ throw 'P-MODE check failed' }}
$boot = Get-BootUtc
$sysAudit = Get-EventAudit 'System' $auditStartSys
$appAudit = Get-EventAudit 'Application' $auditStartApp
if ($boot -cne $auditStartBoot -or $sysAudit.Errors.Count -or $appAudit.Errors.Count) {{
    throw 'Boot or event audit failed during pre-audit'
}}
$mem = Get-MemSnapshot
$wddm = Get-WddmSnapshot
if ($mem.PhysAvailGiB -lt {MIN_PHYS_AVAIL_GIB} -or $mem.CommitGiB -ge $mem.CommitLimGiB -or
    [Math]::Abs($mem.CommitGiB - $auditStartMem.CommitGiB) -gt {MAX_DELTA_GIB} -or
    [Math]::Abs($wddm.DedicatedGiB - $auditStartWddm.DedicatedGiB) -gt {MAX_DELTA_GIB}) {{
    throw 'Host resources did not recover after audit probes'
}}
$audit = [ordered]@{{
    Head = $head[0]; Branch = $branch[0]; RemoteRefs = $refs; Clean = $true; Hip2Ancestor = $true
    Hashes = $hashes; NormalHashes = $normalHashes; SourceHashes = $sourceHashes
    NormalExports = $normalExports; TestExports = $testExports; CMake = $cacheResult
    BuildIdentity = $manifest.BuildIdentity.Status; SourceCommit = $manifest.Source.Commit; RuntimeScope = 'RuntimeDependenciesV1'
    NormalBuildIdentity = $normalManifest.BuildIdentity.Status; NormalSourceCommit = $normalManifest.Source.Commit
    LibompSystem32 = $libompHash; PythonExe = $py; PythonSha256 = $pyHash; PythonVersion = $pyVersion[0]
    PythonSysExecutable = $pyIdentity.executable; PythonPrefix = $pyIdentity.prefix; PythonBasePrefix = $pyIdentity.base_prefix
    GpuEnv = $gpuEnv; EnumeratedDevices = $devices
    RuntimeDetails = [ordered]@{{
        RuntimePolicy = $manifest.Runtime.RuntimePolicy; RuntimeDataTrees = $manifest.Runtime.RuntimeDataTrees
        RuntimeDependenciesDataTrees = $manifest.RuntimeDependencies.DataTrees
    }}
    Catalog = [ordered]@{{ hip2 = $enum2; hip3 = $enum3 }}
    ReferenceOutput = [ordered]@{{ hip2 = $ref2; hip3 = $ref3 }}
    ProbeStart = [ordered]@{{ Mem = $auditStartMem; Wddm = $auditStartWddm }}
    PMode = $pmode.Mode; BootUtc = $boot; SysId = $sysAudit.Cursor; AppId = $appAudit.Cursor
    PhysAvailGiB = $mem.PhysAvailGiB; CommitGiB = $mem.CommitGiB; CommitLimitGiB = $mem.CommitLimGiB
    DedicatedGiB = $wddm.DedicatedGiB; SharedGiB = $wddm.SharedGiB; ResidualCount = $competing.Count
}}
Write-Output ('AUDIT_JSON=' + ($audit | ConvertTo-Json -Depth 10 -Compress))
"""


HOST_SNAPSHOT_PS = r"""
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public struct PI3D {
    public uint cb;
    public UIntPtr CommitTotal, CommitLimit, CommitPeak, PhysicalTotal, PhysicalAvailable, SystemCache, KernelTotal, KernelPaged, KernelNonpaged, PageSize;
    public uint HandleCount, ProcessCount, ThreadCount;
}
public static class Mem3D {
    [DllImport("psapi.dll", SetLastError = true)]
    public static extern bool GetPerformanceInfo(out PI3D p, uint s);
}
'@

function Get-MemSnapshot {
    $pi = New-Object PI3D
    if (-not [Mem3D]::GetPerformanceInfo([ref]$pi, [Runtime.InteropServices.Marshal]::SizeOf($pi))) {
        throw 'GetPerformanceInfo failed'
    }
    $ps = [double]$pi.PageSize.ToUInt64()
    [ordered]@{
        PhysAvailGiB = $pi.PhysicalAvailable.ToUInt64()*$ps/1GB
        CommitGiB    = $pi.CommitTotal.ToUInt64()*$ps/1GB
        CommitLimGiB = $pi.CommitLimit.ToUInt64()*$ps/1GB
    }
}

function Get-WddmSnapshot {
    $dedSamples = @((Get-Counter '\GPU Adapter Memory(*)\Dedicated Usage' -ErrorAction Stop).CounterSamples)
    $shrSamples = @((Get-Counter '\GPU Adapter Memory(*)\Shared Usage' -ErrorAction Stop).CounterSamples)
    if ($dedSamples.Count -eq 0 -or $shrSamples.Count -eq 0) { throw 'WDDM CounterSamples empty' }
    foreach ($s in ($dedSamples + $shrSamples)) {
        if ($s.Status -ne 0 -or [double]::IsNaN($s.CookedValue) -or [double]::IsInfinity($s.CookedValue) -or $s.CookedValue -lt 0) {
            throw "Invalid WDDM counter sample: Status=$($s.Status) Value=$($s.CookedValue)"
        }
    }
    $ded = ($dedSamples | Measure-Object -Property CookedValue -Sum).Sum / 1GB
    $shr = ($shrSamples | Measure-Object -Property CookedValue -Sum).Sum / 1GB
    [ordered]@{ DedicatedGiB = $ded; SharedGiB = $shr }
}

function Get-BootUtc {
    $boot = Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='Microsoft-Windows-Kernel-General'; Id=12} -MaxEvents 1
    return $boot.TimeCreated.ToUniversalTime().ToString('o')
}

function Get-EventAudit($channel, [int64]$after) {
    $latest = (Get-WinEvent -LogName $channel -MaxEvents 1 -ErrorAction Stop).RecordId
    $oldest = (Get-WinEvent -LogName $channel -Oldest -MaxEvents 1 -ErrorAction Stop).RecordId
    if ($null -eq $latest -or $null -eq $oldest -or $latest -lt $after -or $oldest -gt $after) {
        throw "Event cursor regressed or unavailable: $channel $after"
    }
    $events = @()
    if ($latest -gt $after) {
        $query = "*[System[(EventRecordID > $after) and (EventRecordID <= $latest)]]"
        $rows = @(Get-WinEvent -LogName $channel -FilterXPath $query -ErrorAction Stop)
        if ($rows.Count -ne ($latest - $after)) { throw "Incomplete event interval: $channel" }
        $events = @($rows | Where-Object {
            if ($channel -eq 'System') {
                ($_.ProviderName -match 'Display|amd|WHEA|Kernel-Power|BugCheck|DxgKrnl|Resource-Exhaustion|WER-SystemErrorReporting' -and $_.Level -in 1,2,3) -or
                ($_.ProviderName -match 'WHEA|BugCheck|Resource-Exhaustion|WER-SystemErrorReporting')
            } else {
                ($_.ProviderName -match 'Application Error|Windows Error Reporting|amd|HIP|Resource-Exhaustion' -and $_.Level -in 1,2,3) -or
                ($_.ProviderName -eq 'Windows Error Reporting' -and $_.Message -match 'LiveKernelEvent|BlueScreen')
            }
        } | Select-Object RecordId,ProviderName,Id,Message)
    }
    return @{ Cursor = $latest; Errors = $events }
}
"""


def build_case_ps(case_id: str, run_id: str, previous: tuple[int, int], baseline: dict, handoff: dict) -> str:
    stem = expected_log_stem(run_id, case_id, handoff)
    boot = _require_nonempty_str(baseline["BootUtc"], "BootUtc")
    commit = _require_finite_number(baseline["CommitGiB"], "CommitGiB", non_negative=True)
    ded = _require_finite_number(baseline["DedicatedGiB"], "DedicatedGiB", non_negative=True)
    sys_id, app_id = (_require_int(value, "event cursor", min_val=1) for value in previous)
    gpu_lines = "\n".join(
        f"if ($gpuEnv['{key}'] -cne {ps_quote(value) if value is not None else '$null'}) {{ throw 'GPU environment changed: {key}' }}"
        for key, value in validate_gpu_env_dict(baseline["GpuEnv"]).items()
    )
    return build_common_ps(handoff) + HOST_SNAPSHOT_PS + rf"""
{gpu_lines}
$caseId = {ps_quote(case_id)}
$stem = {ps_quote(stem)}
$suiteBoot = {ps_quote(boot)}
$suiteCommit = [double]{commit}
$suiteDed = [double]{ded}
$existing = @(Get-ChildItem -LiteralPath (Split-Path -Parent $stem) -Filter ([IO.Path]::GetFileName($stem) + '.*'))
if ($existing.Count) {{ throw "Existing log stem: $stem" }}
$env:Path = "$bin;$env:SystemRoot\System32;$env:SystemRoot"
Set-Location -LiteralPath $bin

$preMem = Get-MemSnapshot
$preWddm = Get-WddmSnapshot
$prePMode = Get-Evox2PModeMetadata
$preBoot = Get-BootUtc
$gapSys = Get-EventAudit 'System' {sys_id}
$gapApp = Get-EventAudit 'Application' {app_id}
if ($gapSys.Errors.Count -or $gapApp.Errors.Count) {{ throw 'New critical inter-case events' }}
if (!$prePMode.ProbeSucceeded -or $prePMode.Mode -cne 'Performance' -or $preBoot -cne $suiteBoot) {{
    throw 'Pre-case P-MODE or OS boot mismatch'
}}
if ($preMem.PhysAvailGiB -lt {MIN_PHYS_AVAIL_GIB} -or $preMem.CommitGiB -ge $preMem.CommitLimGiB -or
    [Math]::Abs($preMem.CommitGiB - $suiteCommit) -gt {MAX_DELTA_GIB} -or
    [Math]::Abs($preWddm.DedicatedGiB - $suiteDed) -gt {MAX_DELTA_GIB}) {{ throw 'Pre-case resources outside limits' }}
if (@(Get-CompetingProcesses).Count) {{ throw 'Competing process before case' }}

$psi = New-Object Diagnostics.ProcessStartInfo
$psi.FileName = $py
$psi.Arguments = {ps_quote(fixture_args(case_id, handoff))}
$psi.WorkingDirectory = $bin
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
$exitCode = $null
$elapsed = 0.0
$timer = $null
$outFile = $null
$errFile = $null
$startedUtc = [datetime]::UtcNow.ToString('o')
try {{
    $outFile = [IO.File]::Open("$stem.stdout.log", [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
    $errFile = [IO.File]::Open("$stem.stderr.log", [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $proc = [Diagnostics.Process]::Start($psi)
    $null = $proc.Handle
    $childPid = $proc.Id
    $procStartUtc = $proc.StartTime.ToUniversalTime().ToString('o')
    $outTask = $proc.StandardOutput.BaseStream.CopyToAsync($outFile)
    $errTask = $proc.StandardError.BaseStream.CopyToAsync($errFile)
    $state = [ordered]@{{
        CaseId = $caseId; Status = 'Running'; Pid = $childPid; ProcessStartUtc = $procStartUtc
        StartedUtc = $startedUtc; Command = "$py $($psi.Arguments)"; LogStem = $stem
    }}
    [IO.File]::WriteAllText("$stem.state.json", ($state | ConvertTo-Json -Depth 5), $utf8)
    while ($true) {{
        $remaining = [Math]::Max(0, 1000 * ({CASE_TIMEOUT_SEC} - $timer.Elapsed.TotalSeconds))
        $waitMs = [int][Math]::Floor([Math]::Min(2000, $remaining))
        if ($waitMs -le 0) {{ $timedOut = $true; break }}
        if ($proc.WaitForExit($waitMs)) {{
            if ($timer.Elapsed.TotalSeconds -ge {CASE_TIMEOUT_SEC}) {{ $timedOut = $true }}
            break
        }}
        if ($timer.Elapsed.TotalSeconds -ge {CASE_TIMEOUT_SEC}) {{ $timedOut = $true; break }}
        try {{
            $m = Get-MemSnapshot
            $proc.Refresh()
            if (!$proc.HasExited) {{
                $samples += [ordered]@{{
                    ElapsedSec=$timer.Elapsed.TotalSeconds; PhysAvailGiB=$m.PhysAvailGiB; CommitGiB=$m.CommitGiB
                    CommitLimitGiB=$m.CommitLimGiB
                    ProcWsMiB=($proc.WorkingSet64 / 1MB); ProcPrivMiB=($proc.PrivateMemorySize64 / 1MB)
                }}
                $headroom = $m.CommitLimGiB - $m.CommitGiB
                if ($m.PhysAvailGiB -le {MIN_DURING_PHYS_GIB} -or $headroom -le {MIN_DURING_COMMIT_HEADROOM_GIB}) {{
                    throw "In-process resource exhaustion: physical $($m.PhysAvailGiB) GiB, commit headroom $headroom GiB"
                }}
            }}
        }} catch {{
            $sampleErrors += $_.Exception.Message
            throw
        }}
    }}
    $elapsed = $timer.Elapsed.TotalSeconds
    if (!$timedOut) {{ $exitCode = $proc.ExitCode }}
}} catch {{
    $unconfirmed = $true
    $monitorError = $_.Exception.Message
    if ($null -ne $timer) {{ $elapsed = $timer.Elapsed.TotalSeconds }}
}} finally {{
    if ($null -ne $proc) {{
        try {{
            # The retained process handle binds termination to the started process.
            if (!$proc.HasExited) {{ $proc.Kill() }}
            if (!$proc.WaitForExit(5000)) {{ $unconfirmed = $true }}
            if ($null -ne $outTask -and !$outTask.Wait(5000)) {{ $unconfirmed = $true }}
            if ($null -ne $errTask -and !$errTask.Wait(5000)) {{ $unconfirmed = $true }}
        }} catch {{
            $unconfirmed = $true
            $monitorError = $_.Exception.Message
        }} finally {{
            $proc.Dispose()
        }}
    }}
    if ($null -ne $outFile) {{ $outFile.Dispose() }}
    if ($null -ne $errFile) {{ $errFile.Dispose() }}
}}
$endedUtc = [datetime]::UtcNow.ToString('o')
$post = $null
$stdout = ''; $stderr = ''
try {{
    $stdout = $utf8.GetString([IO.File]::ReadAllBytes("$stem.stdout.log"))
    $stderr = $utf8.GetString([IO.File]::ReadAllBytes("$stem.stderr.log"))
    $postMem = Get-MemSnapshot
    $postWddm = Get-WddmSnapshot
    $postPMode = Get-Evox2PModeMetadata
    if (!$postPMode.ProbeSucceeded) {{ throw 'Post-case P-MODE probe failed' }}
    $postBoot = Get-BootUtc
    $postSys = Get-EventAudit 'System' $gapSys.Cursor
    $postApp = Get-EventAudit 'Application' $gapApp.Cursor
    $residual = @(Get-CompetingProcesses)
    if ($childPid) {{
        $sameProcess = @(Get-Process -Id $childPid -ErrorAction SilentlyContinue |
            Where-Object {{ $_.StartTime.ToUniversalTime().ToString('o') -ceq $procStartUtc }})
        if ($sameProcess.Count) {{ $unconfirmed = $true }}
    }}
    $post = [ordered]@{{
        Mem=$postMem; Wddm=$postWddm; PMode=$postPMode.Mode; BootUtc=$postBoot
        SysId=$postSys.Cursor; AppId=$postApp.Cursor; SysErrors=$postSys.Errors; AppErrors=$postApp.Errors
        CommitDeltaGiB=($postMem.CommitGiB - $preMem.CommitGiB)
        DedicatedDeltaGiB=($postWddm.DedicatedGiB - $preWddm.DedicatedGiB)
        ResidualCount=$residual.Count
    }}
}} catch {{
    $unconfirmed = $true
    $monitorError = "Post-case audit failed: $($_.Exception.Message)"
}}
$finalState = [ordered]@{{
    CaseId=$caseId; Pid=$childPid; ProcessStartUtc=$procStartUtc; StartedUtc=$startedUtc; EndedUtc=$endedUtc
    Status=if ($unconfirmed) {{ 'Unconfirmed' }} elseif ($timedOut -or $exitCode -ne 0) {{ 'Failed' }} else {{ 'Completed' }}
    ElapsedSeconds=$elapsed; TimedOut=$timedOut; Unconfirmed=$unconfirmed; ExitCode=$exitCode
    MonitorError=$monitorError; Command="$py $($psi.Arguments)"; LogStem=$stem
}}
[IO.File]::WriteAllText("$stem.state.json", ($finalState | ConvertTo-Json -Depth 5), $utf8)
$peakNote = if ($sampleErrors.Count) {{ 'sample_error' }} elseif (!$samples.Count) {{ 'unmeasured (no in-process sample)' }} else {{ 'sampled at approximately 2s intervals' }}
$report = [ordered]@{{
    CaseId=$caseId; Pid=$childPid; ProcessStartUtc=$procStartUtc; StartUtc=$startedUtc; EndUtc=$endedUtc
    ElapsedSeconds=$elapsed; TimedOut=$timedOut; Unconfirmed=$unconfirmed; ExitCode=$exitCode; MonitorError=$monitorError
    Command="$py $($psi.Arguments)"; PythonExe=$py; PythonSha256=$pyHash; GpuEnv=$gpuEnv
    Pre=[ordered]@{{ Mem=$preMem; Wddm=$preWddm; PMode=$prePMode.Mode; BootUtc=$preBoot; SysId=$gapSys.Cursor; AppId=$gapApp.Cursor }}
    DuringSamples=$samples; DuringSampleErrors=$sampleErrors; DuringPeakNote=$peakNote
    Post=$post; Stdout=$stdout; Stderr=$stderr; LogStem=$stem
}}
[IO.File]::WriteAllText("$stem.report.json", ($report | ConvertTo-Json -Depth 10), $utf8)
$remoteHashes = [ordered]@{{}}
foreach ($ext in {ps_array(LOG_SUFFIXES)}) {{
    $remoteHashes[$ext] = (Get-FileHash -Algorithm SHA256 -LiteralPath "$stem.$ext").Hash.ToLowerInvariant()
}}
$report['RemoteLogHashes'] = $remoteHashes
Write-Output ('REPORT_JSON=' + ($report | ConvertTo-Json -Depth 10 -Compress))
"""


def parse_marker(text: str, marker: str) -> dict:
    rows = [line[len(marker):] for line in text.splitlines() if line.startswith(marker)]
    if len(rows) != 1:
        raise ValueError(f"Expected one {marker} marker, got {len(rows)}")
    return unique_json(rows[0])


def checked_hashes(actual: dict, pins: dict, context: str) -> None:
    if not isinstance(actual, dict) or actual.keys() != pins.keys():
        raise ValueError(f"{context} file inventory mismatch")
    for name, allowed in pins.items():
        expected = [allowed] if isinstance(allowed, str) else allowed
        digest = actual[name]
        if not isinstance(digest, str) or digest.lower() not in [value.lower() for value in expected]:
            raise ValueError(f"{context} SHA-256 mismatch for {name}")


def normal_build_pins(handoff: dict) -> dict:
    normal = handoff["normal_build"]
    return {name: normal[key] for name, key in (
        ("evox2-build.json", "manifest_sha256"), ("ggml-hip.dll", "ggml_hip_dll_sha256"),
        ("ggml-base.dll", "ggml_base_dll_sha256"), ("ggml-cpu.dll", "ggml_cpu_dll_sha256"),
        ("llama-cli.exe", "llama_cli_exe_sha256"),
    )}


def validate_pre_audit_json(audit: dict, handoff: dict) -> dict:
    expected = {
        "Head": handoff["source_commit"], "Clean": True, "Hip2Ancestor": True,
        "RemoteRefs": {
            "main": handoff["main_sha"],
            handoff["branch"]: handoff["source_commit"],
            handoff["product_branch"]: handoff["product_sha"],
        },
        "BuildIdentity": "Verified", "SourceCommit": handoff["source_commit"],
        "NormalBuildIdentity": "Verified", "NormalSourceCommit": handoff["source_commit"],
        "RuntimeScope": "RuntimeDependenciesV1",
        "LibompSystem32": handoff["libomp_sha256"], "PythonExe": handoff["python_exe"],
        "PythonSha256": handoff["python_sha256"], "PythonVersion": handoff["python_version"],
        "NormalExports": [], "TestExports": sorted(handoff["test_build"]["hip_evox2_exports"]),
        "PMode": "Performance",
    }
    for name, value in expected.items():
        if type(audit.get(name)) is not type(value) or audit[name] != value:
            raise ValueError(f"Pre-audit mismatch: {name}")
    if audit["Branch"] not in (handoff["branch"], "(detached)"):
        raise ValueError("Unexpected worktree branch")
    if audit["PythonSysExecutable"].casefold() != handoff["python_exe"].casefold():
        raise ValueError("Interpreter redirect")
    if _require_nonempty_str(audit["PythonPrefix"], "PythonPrefix") != audit["PythonBasePrefix"]:
        raise ValueError("Interpreter is running inside a virtual environment")
    checked_hashes(audit["Hashes"], handoff["test_build"]["artifacts_sha256"], "test build")
    checked_hashes(audit["NormalHashes"], normal_build_pins(handoff), "normal build")
    checked_hashes(audit["SourceHashes"], handoff["sources_sha256"], "source")
    if audit["Hashes"]["ggml-hip.dll"].lower() in (
        normal_build_pins(handoff)["ggml-hip.dll"].lower(), handoff["retired_hip_dll_sha256"].lower()
    ):
        raise ValueError("Unexpected normal or retired HIP test DLL")
    if audit["RuntimeDetails"] != handoff["runtime_details"]:
        raise ValueError("TheRock provenance or data-tree identity mismatch")
    flags = [f"{name}:BOOL=ON" for name in CACHE_ON] + [f"{name}:BOOL=OFF" for name in CACHE_OFF]
    cache = {
        "normal": {"Flags": flags, "Target": "gfx1151", "TestEnabled": False, "Harnesses": []},
        "test": {"Flags": flags, "Target": "gfx1151", "TestEnabled": True, "Harnesses": ["hip2a", "hip3a"]},
    }
    if audit["CMake"] != cache:
        raise ValueError("CMake or harness mismatch")
    validate_gpu_env_dict(audit["GpuEnv"])
    dev = audit["EnumeratedDevices"]
    if not isinstance(dev, list) or len(dev) != 1 or not re.match(r"^ROCm0: AMD Radeon.*8060S\b", dev[0]):
        raise ValueError("Expected only ROCm0 Radeon 8060S")
    for group, suite in handoff["suites"].items():
        catalog = audit["Catalog"][group]
        if not isinstance(catalog, list) or not all(isinstance(row, str) and len(row.split()) > 1 for row in catalog):
            raise ValueError(f"Invalid {group} catalog rows")
        if [row.split()[0] for row in catalog] != suite["order"]:
            raise ValueError(f"{group} catalog count, identity or order mismatch")
        output = audit["ReferenceOutput"][group]
        if not isinstance(output, list) or not all(isinstance(row, str) for row in output):
            raise ValueError(f"Invalid {group} CPU reference output")
        # HIP-2's frozen CPU-only CLI prints PASS. Only the separately invoked GPU CLI contributes to execution passes.
        expected_rows = [
            f"PASS {cid} reference SHA256 {digest}" if group == "hip2" else f"REFERENCE {cid} SHA256 {digest}"
            for cid, digest in suite["reference_sha256"].items()
        ]
        if marker_lines("\n".join(output), "REFERENCE|PASS|FAIL") != expected_rows:
            raise ValueError(f"{group} CPU reference hash, marker or order mismatch")
    _require_nonempty_str(audit["BootUtc"], "BootUtc")
    for cursor in ("SysId", "AppId"):
        _require_int(audit[cursor], cursor, min_val=1)
    if _require_int(audit["ResidualCount"], "ResidualCount", min_val=0):
        raise ValueError("Residual processes at pre-audit")
    phys, commit, _ = _validate_mem_block(audit, "Audit")
    ded, _ = _validate_wddm_block(audit, "Audit")
    start = audit["ProbeStart"]
    start_phys, start_commit, _ = _validate_mem_block(start["Mem"], "ProbeStart")
    start_ded, _ = _validate_wddm_block(start["Wddm"], "ProbeStart")
    if min(phys, start_phys) < MIN_PHYS_AVAIL_GIB:
        raise ValueError("Pre-audit physical RAM gate failed")
    if abs(commit - start_commit) > MAX_DELTA_GIB or abs(ded - start_ded) > MAX_DELTA_GIB:
        raise ValueError("Pre-audit resource recovery gate failed")
    return audit


def write_json(path: Path, data: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def collect_case_logs(case_id: str, run_id: str, dest: Path, report: dict, baseline: dict,
                      previous: tuple[int, int], handoff: dict, scp_runner) -> tuple[dict, dict]:
    stem = expected_log_stem(run_id, case_id, handoff)
    remote = PureWindowsPath(stem).as_posix()
    prefix = PureWindowsPath(stem).name
    digests = report.get("RemoteLogHashes")
    if not isinstance(digests, dict) or set(digests) != set(LOG_SUFFIXES) or any(
        not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value) for value in digests.values()
    ):
        raise ValueError("Missing, extra or invalid remote log SHA-256")
    dest.mkdir(parents=True)
    result = scp_runner(remote + ".*", dest, SSH_TIMEOUT_SEC)
    if result.returncode:
        raise RuntimeError(f"SCP stopped ({result.returncode}): {result.stderr.strip()}")
    names = {f"{prefix}.{suffix}" for suffix in LOG_SUFFIXES}
    if {path.name for path in dest.iterdir()} != names:
        raise ValueError("Missing, duplicate or unexpected raw log")
    raw = {}
    verified = {}
    for suffix in LOG_SUFFIXES:
        path = dest / f"{prefix}.{suffix}"
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Invalid raw log file: {path.name}")
        raw[suffix] = path.read_bytes()
        digest = sha256(raw[suffix])
        if digest != digests[suffix]:
            raise ValueError(f"Raw log SHA-256 mismatch: {path.name}")
        verified[path.name] = digest

    recovered = unique_json(raw["report.json"].decode("utf-8-sig"))
    state = unique_json(raw["state.json"].decode("utf-8-sig"))
    repeated = evaluate_report_dict(case_id, recovered, baseline, run_id, previous, handoff)
    if recovered != {k: v for k, v in report.items() if k != "RemoteLogHashes"}:
        raise ValueError(f"Recovered report differs from SSH report ({repeated['status']})")
    for label, suffix in (("Stdout", "stdout.log"), ("Stderr", "stderr.log")):
        if recovered.get(label) != raw[suffix].decode("utf-8", errors="strict"):
            raise ValueError(f"Recovered {label} differs from report")
    for state_key, report_key in (
        ("CaseId", "CaseId"), ("LogStem", "LogStem"), ("Pid", "Pid"), ("ProcessStartUtc", "ProcessStartUtc"),
        ("StartedUtc", "StartUtc"), ("EndedUtc", "EndUtc"), ("ElapsedSeconds", "ElapsedSeconds"),
        ("TimedOut", "TimedOut"), ("Unconfirmed", "Unconfirmed"), ("ExitCode", "ExitCode"),
        ("MonitorError", "MonitorError"), ("Command", "Command"),
    ):
        if state_key not in state or report_key not in recovered or state[state_key] != recovered[report_key]:
            raise ValueError(f"Recovered state/report mismatch: {state_key}")
    if repeated["status"] == "PASS" and state.get("Status") != "Completed":
        raise ValueError("Recovered state is not Completed")
    return verified, repeated


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def run_suite(out_root: Path, pre_audit_only: bool, uma_confirmed_gb: int, *,
              ssh_runner=default_ssh_runner, scp_runner=default_scp_runner, run_id: Optional[str] = None) -> dict:
    handoff = load_handoff()
    if uma_confirmed_gb != handoff["uma_gb_operator_confirmation"]:
        raise ValueError("Operator confirmation of the 96 GB BIOS UMA configuration is required")
    run_id = run_id or f"hip-i1-{uuid.uuid4().hex}"
    validate_run_id(run_id)
    run_dir = out_root / run_id
    run_dir.mkdir(parents=True)
    summary = {
        "run_id": run_id, "started_utc": utc_now(), "pre_audit_only": pre_audit_only,
        "source_commit": handoff["source_commit"], "test_bin_dir": handoff["test_build"]["bin_dir"],
        "overall_status": "RUNNING", "cases": [], "stop_reason": None,
        "counts": {"hip2": 0, "hip3": 0, "numerical": 0, "non_numerical": 0},
        "raw_logs_verified": 0, "reports_revalidated": 0,
        "ssh_calls": 0, "scp_calls": 0,
    }
    write_json(run_dir / "conditions.json", {
        "mode": "pre-audit-only" if pre_audit_only else "full", "workers": 1, "cases_per_process": 1,
        "case_order": CASES, "device": "ROCm0", "case_timeout_sec": CASE_TIMEOUT_SEC,
        "min_physical_available_gib": MIN_PHYS_AVAIL_GIB, "max_recovery_delta_gib": MAX_DELTA_GIB,
        "stop_during_at_or_below_phys_gib": MIN_DURING_PHYS_GIB,
        "stop_during_at_or_below_commit_headroom_gib": MIN_DURING_COMMIT_HEADROOM_GIB,
        "uma_gb_operator_confirmed": uma_confirmed_gb, "handoff_sha256": HANDOFF_SHA256,
        "supervisor_sha256": sha256(Path(__file__).read_bytes()),
    })
    (run_dir / HANDOFF_PATH.name).write_bytes(HANDOFF_PATH.read_bytes())
    write_json(run_dir / "summary-progress.json", summary)
    hashes = {}
    attempted = set()

    def invoke(ps, transcript):
        summary["ssh_calls"] += 1
        result = ssh_runner(ps, build_remote_ssh_command(), SSH_TIMEOUT_SEC)
        write_json(run_dir / transcript, vars(result))
        if result.returncode != 0:
            raise RuntimeError(f"SSH/remote command stopped ({result.returncode}): {result.stderr.strip()}")
        return result.stdout

    def pull(remote, dest, timeout):
        summary["scp_calls"] += 1
        return scp_runner(remote, dest, timeout)

    try:
        baseline = parse_marker(invoke(build_pre_audit_ps(handoff), "audit-ssh.json"), "AUDIT_JSON=")
        validate_pre_audit_json(baseline, handoff)
        write_json(run_dir / "pre-audit.json", baseline)
        if pre_audit_only:
            summary["overall_status"] = "PRE_AUDIT_PASS"
        else:
            previous = baseline["SysId"], baseline["AppId"]
            for case_id in CASES:
                group = case_group(case_id)
                case_result = {"case_id": case_id, "group": group, "status": "UNCONFIRMED"}
                summary["cases"].append(case_result)
                write_json(run_dir / "summary-progress.json", summary)
                report = parse_marker(
                    invoke(build_case_ps(case_id, run_id, previous, baseline, handoff), f"{group}-{case_id}-ssh.json"),
                    "REPORT_JSON=",
                )
                live = evaluate_report_dict(case_id, report, baseline, run_id, previous, handoff)
                case_result.update({key: value for key, value in live.items() if key not in ("status", "reason")})
                case_result.update(live_status=live["status"], live_reason=live["reason"])
                write_json(run_dir / "summary-progress.json", summary)
                dest = run_dir / "raw" / group / case_id
                verified, recovered = collect_case_logs(case_id, run_id, dest, report, baseline, previous, handoff, pull)
                for name, digest in verified.items():
                    relative = (dest / name).relative_to(run_dir).as_posix()
                    if relative in hashes:
                        raise ValueError(f"Duplicate log path: {relative}")
                    hashes[relative] = digest
                summary["raw_logs_verified"] = len(hashes)
                case_result["recovered_status"] = recovered["status"]
                if live["status"] != "PASS" or recovered["status"] != "PASS":
                    case_result["status"] = "FAIL"
                    raise RuntimeError(f"{group} {case_id}: {live['reason']} / {recovered['reason']}")
                pid_identity = live["pid"], utc_timestamp(live["process_start_utc"], "ProcessStartUtc")
                if pid_identity in attempted:
                    case_result["status"] = "FAIL"
                    raise ValueError(f"Duplicate process identity: PID {live['pid']} at {live['process_start_utc']}")
                attempted.add(pid_identity)
                case_result.update(status="PASS", reason="OK", verified=True)
                summary["reports_revalidated"] += 1
                summary["counts"][group] += 1
                summary["counts"]["numerical" if case_id in NUMERICAL_CASES else "non_numerical"] += 1
                write_json(run_dir / "summary-progress.json", summary)
                previous = live["post_sys_id"], live["post_app_id"]
            raw_paths = {path.relative_to(run_dir).as_posix() for path in (run_dir / "raw").rglob("*") if path.is_file()}
            if raw_paths != hashes.keys() or len(hashes) != 92 or summary["reports_revalidated"] != 23 or summary["counts"] != {
                "hip2": 14, "hip3": 9, "numerical": 19, "non_numerical": 4
            }:
                raise ValueError("Incomplete cumulative result")
            for relative, digest in hashes.items():
                if sha256((run_dir / relative).read_bytes()) != digest:
                    raise ValueError(f"Verified raw log changed: {relative}")
            summary["overall_status"] = "PASS"
    except (Exception, KeyboardInterrupt) as exc:
        summary["overall_status"] = "STOP"
        summary["stop_reason"] = f"{type(exc).__name__}: {exc}"
        if summary["cases"] and summary["cases"][-1]["status"] != "PASS":
            summary["cases"][-1]["reason"] = summary["stop_reason"]
    finally:
        summary["ended_utc"] = utc_now()
        write_json(run_dir / "summary-progress.json", summary)
        write_json(run_dir / "summary-final.json", summary)
        artifacts = {
            path.relative_to(run_dir).as_posix(): sha256(path.read_bytes())
            for path in run_dir.iterdir() if path.is_file()
        }
        artifacts.update(hashes)
        (run_dir / "SHA256SUMS").write_text(
            "".join(f"{digest}  {name}\n" for name, digest in sorted(artifacts.items())), encoding="utf-8"
        )
    return summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pre-audit-only", action="store_true")
    mode.add_argument("--execute", action="store_true")
    parser.add_argument("--out-root", required=True, type=Path)
    parser.add_argument("--uma-confirmed-gb", required=True, type=int)
    args = parser.parse_args(argv)
    summary = run_suite(args.out_root, args.pre_audit_only, args.uma_confirmed_gb)
    print(f"{summary['overall_status']} {args.out_root / summary['run_id']}")
    if summary["stop_reason"]:
        print(summary["stop_reason"], file=sys.stderr)
    return 0 if summary["overall_status"] in {"PASS", "PRE_AUDIT_PASS"} else 1


if __name__ == "__main__":
    sys.exit(main())
