"""Scope and fixed operating limits for non-model C3."""
from pathlib import Path, PureWindowsPath
import re

from hip_i3_contract import (BASE_RAW, FILENAME, FULL, GIB, HEX, RUN, integer, keys, pinned, raw_manifest,
                             require, validate_limits, windows_path)

MAIN = "93bab31cbd31f6338a5c9cbf1b90cad11776b557"
HIP2 = "04962bb45a0a933245404ae76311e7e4ee11e67d"
BASE = "ce6ce3646d7da98b028447b8f42697c78f26f897"
PRODUCT = "a650d641ee99198543697e1e3913c593059721f7"
SOURCE = {"main": MAIN, "hip2": HIP2, "base": BASE, "product": PRODUCT}
HERE = Path(__file__).resolve().parent
STAGING = PureWindowsPath("C:/llama-build/automation/hip-i3c3-b12da")
ROOT = PureWindowsPath("C:/llama-build/_logs/codex/hip-i3c3-b12da")
PYTHON = PureWindowsPath("C:/Python314/python.exe")
PYTHON_DLL = PYTHON.with_name("python314.dll")
LIVE_BASE = PureWindowsPath("C:/llama-build/automation/hip-i3c3-b3")
ADLX = LIVE_BASE / "standard/evox2-adlx-gpu-monitor.exe"
LEGACY_ADLX_SHA = "8c5da580c05d8f7c2477865a48aa1b2cd24cbabd926dc599a6f6a1580dbcc487"
BINDING = LIVE_BASE / "standard/adapter-binding.json"
LIMITED = "limited-gpu-64mib"
PID_PROFILES = ("live-strict", LIMITED)
PROFILES = ("synthetic-periodic", "live-host-only", *PID_PROFILES)
LIVE_PROFILES = PROFILES[1:]
CAPSULE_SCHEMA = 5
FAULT = "ram-update-stall"
PERIOD_MS = 30_000
PRE_MS = 3_000
POST_MS = 5_000
PREFLIGHT_MS = 30_000
PRE_WINDOW_MS = 20_000
POST_LIMIT_MS = 14_000
ADLX_SECONDS = 65
EVENT_GAP_MS = 4500
LIMITS = {"schema": 1, "expected_effective_mode": "none", "hip_runtime_version": 10000000,
          "start_ram_bytes": 16 * GIB, "end_ram_bytes": 16 * GIB, "ram_floor_bytes": 4 * GIB,
          "commit_floor_bytes": 4 * GIB, "budget_floor_bytes": 4 * GIB, "gpu_physical_bound_bytes": FULL,
          "gpu_nonlocal_bound_bytes": FULL, "pinned_nonlocal_bound_bytes": FULL,
          "wall_ms": 60000, "heartbeat_ms": 7500, "max_sample_ms": 1000}
DEADLINES = {"lease_ms": 5000, "renew_ms": 1000, "heartbeat_interval_ms": 250, "ready_ms": 5000,
             "ram_gap_ms": 1000, "monitor_gap_ms": 4500, "adlx_gap_ms": 4500,
             "grace_ms": 5000, "exit_confirm_ms": 5000}

LIMITED_SETTINGS = {'schema': 1,
 'scope': 'limited-gpu-probe',
 'profile': 'limited-gpu-64mib',
 'alloc_bytes': 67108864,
 'max_allocations': 1,
 'hold_ms': 5000,
 'wall_ms': 30000,
 'heartbeat_ms': 5000,
 'ram_floor_bytes': 4294967296,
 'commit_floor_bytes': 4294967296,
 'budget_floor_bytes': 4294967296,
 'hip_runtime_version': 71526333,
 'gpu_binding': {'hip_bdf': '0000:c5:00.0',
                 'adapter_luid_high': 0,
                 'adapter_luid_low': 55400,
                 'node_index': 0,
                 'node_mask': 1,
                 'vendor_id': 4098,
                 'boot_filetime': 134408486585000000,
                 'binding_sha256': 'bae3e6862047c48c74d70309e2fef247a1c532afca63648a7ad865e7d65e5ee8'},
 'pins': {'C:\\llama-build\\_logs\\codex\\b1-2c-limited-probe\\evox2-limited-gpu-probe.exe': '7bba9042027e3a814abfb8cf841a88591896beb3ab191fe7dc41532057944200',
          'C:\\llama-build\\_logs\\codex\\b1-2c-limited-probe\\amdhip64_7.dll': '546fb3d6e2d2194a9526fb94ec2fd3aa5b92a48a7595f04efece80162047ef69',
          'C:\\llama-build\\_logs\\codex\\b1-2c-limited-probe\\amd_comgr.dll': '213db0bedaa07027ce136ba1797299a2b0cfa2c6bb33584ce3861be8be067937',
          'C:\\llama-build\\_logs\\codex\\b1-2c-limited-probe\\rocm_kpack.dll': '97b59ca4e7b5edfcda72d66c5b6643f557168b3c60091cf5c6fe9bb226597bf1'}}
LIMITED_EXE = PureWindowsPath("C:/llama-build/_logs/codex/b1-2c-limited-probe/evox2-limited-gpu-probe.exe")
LIMITED_EXE_BYTES = 186368
LIMITED_LIMITS = LIMITS | {"wall_ms": 30000, "heartbeat_ms": 5000, "hip_runtime_version": 71526333}
LIMITED_DEADLINES = DEADLINES | {"ready_ms": 4500}

TOOLS = ("Invoke-HipI3C3.ps1", "Get-HipI3PreAudit.ps1", "Watch-HipI3C3Events.ps1",
         "hip_i3_supervisor.py", "hip_i3_c3_contract.py", "hip_i3_contract.py", "hip_i3_events.py",
         "hip_i3_state.py", "hip_i3_b1_interface.py", "hip_i3_monitor.py", "hip_i3_live_adapter.py",
         "hip_i3_c3_windows.py", "hip_i3_c3_fixture.py", "audit_hip_i3_load.py", "audit_hip_i3_c3.py",
         "hip_i3_process_audit.py")
STANDARD = ("Monitor-Evox2RamDetail.ps1", "Monitor-LlamaProcess.ps1", "Evox2.Memory.psm1",
            "Evox2.OsStartup.psm1", "Evox2.Benchmark.psm1", "Evox2.Common.psm1",
            "Evox2.RuntimeDependencies.psm1")
WINDOWS_AUDIT_FILES = {"events.jsonl"} | {
    f"{role}.{stream}.log" for role in ("pre", "post", "events") for stream in ("stdout", "stderr")
}
LIVE_FILES = {"ram-detail.csv", "ram-monitor.json", "resources-host.csv", "adlx.csv",
              "events.jsonl", "pre.stdout.log", "post.stdout.log", "clock.jsonl", "monitor-evidence.jsonl"}
COMMON_RAW = BASE_RAW | {"lifecycle.json", "provenance.json"}
OBS_EXEC = {"ram", "host", "adlx", "events", "pid", "pre", "post"}
RAW_NAMES = COMMON_RAW | LIVE_FILES | {"resources.csv", "adapter-binding.json"} | {
    f"{role}.{stream}.log" for role in OBS_EXEC for stream in ("stdout", "stderr")
}
LUID = re.compile(r"luid_0x[0-9a-f]{8}_0x[0-9a-f]{8}\Z")

PCI_INSTANCE = re.compile(r"PCI\\VEN_1002&DEV_[0-9A-F]{4}&SUBSYS_[0-9A-F]{8}&REV_[0-9A-F]{2}\\[A-Z0-9&]{1,128}", re.ASCII | re.IGNORECASE)
BDF = re.compile(r"0000:[0-9a-f]{2}:[01][0-9a-f]\.[0-7]")


def fixed_paths(profile):
    paths = {STAGING / name for name in TOOLS} | {PYTHON, PYTHON_DLL}
    paths |= {STAGING / "standard" / name for name in (
        "Evox2.Memory.psm1", "Evox2.OsStartup.psm1", "Evox2.Common.psm1", "Evox2.RuntimeDependencies.psm1")}
    if profile in LIVE_PROFILES:
        paths |= {STAGING / "standard" / name for name in STANDARD} | {ADLX, BINDING}
    if profile == LIMITED:
        paths |= {windows_path(p) for p in LIMITED_SETTINGS["pins"]}
    return paths


def verify_local_source_pins(approval):
    pins = {windows_path(name): digest for name, digest in approval["pins"].items()}
    for relative in (*TOOLS, *(f"standard/{name}" for name in STANDARD)):
        key = STAGING / relative
        if key in pins:
            pinned(HERE / relative, pins[key])


def capsule(data, profile, run_id, *, offline=False):
    keys(data, {"schema", "scope", "profile", "run_id", "runs", "expires_utc", "source", "pins",
                "limits", "deadlines", "hardware", "fault"}, "C3 approval")
    require(type(data["schema"]) is int and data["schema"] == CAPSULE_SCHEMA
            and data["scope"] == ("limited-gpu-probe" if profile == LIMITED else
                                  "c3-offline-mock" if offline else "c3-non-model")
            and (profile != LIMITED or not offline)
            and profile in PROFILES and data["profile"] == profile
            and type(run_id) is str and RUN.fullmatch(run_id) and data["run_id"] == run_id,
            "C3 scope, schema, profile or run mismatch")
    integer(data["runs"], 1, 1, "one-run approval")
    integer(data["expires_utc"], 1, FULL, "approval expiry")
    validate_limits(data["limits"])
    limits, deadlines = (LIMITED_LIMITS, LIMITED_DEADLINES) if profile == LIMITED else (LIMITS, DEADLINES)
    require(data["source"] == SOURCE and data["limits"] == limits and data["deadlines"] == deadlines
            and all(type(v) is int for v in data["deadlines"].values()), "fixed inputs or C2-C bounds changed")
    hardware = data["hardware"]
    if profile in LIVE_PROFILES:
        keys(hardware, {"gpu_index", "gpu_name", "adapter_luid", "binding_sha256", "pci_instance", "adlx_sha256"}, "GPU identity")
        integer(hardware["gpu_index"], 0, 63, "ADLX GPU index")
        require(type(hardware["gpu_name"]) is str and 0 < len(hardware["gpu_name"]) <= 128
                and all(c.isprintable() for c in hardware["gpu_name"])
                and type(hardware["adapter_luid"]) is str and LUID.fullmatch(hardware["adapter_luid"])
                and type(hardware["binding_sha256"]) is str and HEX.fullmatch(hardware["binding_sha256"]),
                "unapproved adapter binding")
        require(type(hardware["pci_instance"]) is str and PCI_INSTANCE.fullmatch(hardware["pci_instance"])
                and type(hardware["adlx_sha256"]) is str and HEX.fullmatch(hardware["adlx_sha256"])
                and hardware["adlx_sha256"] != LEGACY_ADLX_SHA, "unapproved ADLX identity or executable")
    else:
        require(hardware is None, "synthetic profile cannot name live GPU")
    require(data["fault"] == "none" or (profile == "live-host-only" and data["fault"] == FAULT),
            "fault case is scoped to a separate host-only capsule")
    require(type(data["pins"]) is dict, "invalid pins")
    pins = {windows_path(name): value for name, value in data["pins"].items()}
    require(len(pins) == len(data["pins"]) and set(pins) == (set() if offline else fixed_paths(profile))
            and all(type(v) is str and HEX.fullmatch(v) for v in pins.values()), "C3 pin inventory mismatch")
    if not offline and profile in LIVE_PROFILES:
        require(pins[BINDING] == hardware["binding_sha256"], "adapter binding pin mismatch")
        require(pins[ADLX] == hardware["adlx_sha256"], "ADLX pin mismatch")
    if profile == LIMITED:
        expected = LIMITED_SETTINGS["gpu_binding"]
        require(hardware["binding_sha256"] == expected["binding_sha256"]
                and hardware["adapter_luid"] == "luid_0x00000000_0x0000d868"
                and hardware["adlx_sha256"] == "485582503bd3d351c662a2219b39960ad17b432d122efe9a4d2dc8cdeadf3d78"
                and all(pins[windows_path(name)] == digest for name, digest in LIMITED_SETTINGS["pins"].items()),
                "limited GPU binary or binding pin mismatch")
    return data


def verify_c3_raw(directory, manifest, required=COMMON_RAW):
    require(type(manifest) is dict and required <= set(manifest) <= RAW_NAMES, "C3 raw set mismatch")
    for name, entry in manifest.items():
        require(FILENAME.fullmatch(name), "invalid C3 raw name")
        keys(entry, {"bytes", "sha256"}, name)
        integer(entry["bytes"], 0, 64 * 1024 * 1024, "raw file size")
        require(type(entry["sha256"]) is str and HEX.fullmatch(entry["sha256"]), "invalid raw hash")
    if directory is not None:
        require({p.name for p in directory.iterdir()} == set(manifest)
                and raw_manifest(directory, set(manifest)) == manifest, "C3 recovered raw mismatch")
