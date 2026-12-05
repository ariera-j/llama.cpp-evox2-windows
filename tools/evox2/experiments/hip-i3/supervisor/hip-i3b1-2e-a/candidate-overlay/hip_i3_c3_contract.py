"""Scope and fixed operating limits for non-model C3."""
from pathlib import Path, PureWindowsPath
import re

from hip_i3_contract import (BASE_RAW, FILENAME, FULL, GIB, HEX, RUN, integer, keys, parse, pinned, raw_manifest,
                             require, validate_gpu_binding, validate_limits, windows_path)

MAIN = "93bab31cbd31f6338a5c9cbf1b90cad11776b557"
HIP2 = "04962bb45a0a933245404ae76311e7e4ee11e67d"
BASE = "ce6ce3646d7da98b028447b8f42697c78f26f897"
PRODUCT = "a650d641ee99198543697e1e3913c593059721f7"
SOURCE = {"main": MAIN, "hip2": HIP2, "base": BASE, "product": PRODUCT}
HERE = Path(__file__).resolve().parent
STAGING = PureWindowsPath("C:/llama-build/automation/hip-i3c3-b12ea")
ROOT = PureWindowsPath("C:/llama-build/_logs/codex/hip-i3c3-b12ea")
PYTHON = PureWindowsPath("C:/Python314/python.exe")
PYTHON_DLL = PYTHON.with_name("python314.dll")
LIVE_BASE = PureWindowsPath("C:/llama-build/automation/hip-i3c3-b3")
ADLX = LIVE_BASE / "standard/evox2-adlx-gpu-monitor.exe"
LEGACY_ADLX_SHA = "8c5da580c05d8f7c2477865a48aa1b2cd24cbabd926dc599a6f6a1580dbcc487"
BINDING = LIVE_BASE / "standard/adapter-binding.json"
LIMITED = "limited-gpu-64mib"
MODEL = "model-experiment"
PID_PROFILES = ("live-strict", LIMITED, MODEL)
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
MODEL_ADLX_SECONDS = 220
MODEL_RAM_SECONDS = 230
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

MODEL_CONTRACT = "evox2-uma96-load-only-v1"
MODEL_LIMITS = LIMITS | {"schema": 2, "wall_ms": 180000, "hip_runtime_version": 71526333}
MODEL_FILE = PureWindowsPath("C:/llama/models/agentionai/Qwen3.8-Flash-Next-ROCmFP4-FAST-v2-ple16.gguf")
MODEL_SIZE = 93484237760
MODEL_SHA = "552a7a162f6a620c3aa0850d070086bc2b95094e0a4e8b860694c7f212cb59d8"
MODEL_MTIME_FT = 134331204908906089
RO_PROBE_SHA = "e7fe46edec68437704e3ef1bc58ed8dec17d88bb1e243045130703420574ca49"
MODEL_BIN = STAGING / "model-bin"
MODEL_EXE = MODEL_BIN / "evox2-model-load-diag.exe"
MODEL_REF = STAGING / "fast-reference.json"
MODEL_REF_SHA = "a53e8ae607958076058aba882917d0d544f97250577a13678bc37329c2e3ec9b"
MODEL_AUDIT = "model_load_audit.py"
MODEL_BINDING = STAGING / "standard/adapter-binding.json"
MODEL_QUAL = STAGING / "boot-gpu-qualification.json"
ADLX_SHA = "485582503bd3d351c662a2219b39960ad17b432d122efe9a4d2dc8cdeadf3d78"
OLD_MODEL_EXE_SHA = "4366857b1bdcae30526a8cf4927652affb1d9523fb178cca03f8a6b0d182fc00"
MODEL_DLLS = {'amd_comgr.dll': '213db0bedaa07027ce136ba1797299a2b0cfa2c6bb33584ce3861be8be067937',
 'amdhip64_7.dll': '546fb3d6e2d2194a9526fb94ec2fd3aa5b92a48a7595f04efece80162047ef69',
 'ggml-base.dll': '4c0f55779541d31b00e6ea12025fd16ab5e09837e3d2a0637960bfb0e8268f41',
 'ggml-cpu.dll': 'b8466ce3b5920238f6849b487ef7e7ccafcec6cf671810c5f2d6f8e453e2dd7a',
 'ggml-hip.dll': '7c2a409af483a1959147cc138a528d313869f66bc31830bce1dea6a208da80d5',
 'ggml.dll': 'f36827e69339bb49129ec3778935cf1ca109e047d5d66b7e8673954e2baa0d1d',
 'hipblas.dll': '343bd57671dc96d035ff0e7591ecce926a102df1d52b50025f4a41a45cdf9581',
 'libhipblaslt.dll': '746fa2f7e037b3d03a0b904659bfc21bfbf0fe1a86f127564ac2dee38b85442e',
 'llama.dll': '7c7d784aa35dd51b1d4d46589eb8b79560d781bd6443e3ae9ca0f7caa60d07de',
 'origami.dll': 'f10a142efc441e90f4ba116f2f901a9433899d0f74860c20b58bf4f1381e2b56',
 'rocblas.dll': '8ecbe340d8052e5292a47b96f3c93c20767ced0032db47851b792da7039d1e0b',
 'rocm_kpack.dll': '97b59ca4e7b5edfcda72d66c5b6643f557168b3c60091cf5c6fe9bb226597bf1',
 'rocsolver.dll': '9eedf3904e548f6b9b049abb41728ce6dc25a3b26266a5e1e94af55be1e779bd'}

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
RAW_NAMES = COMMON_RAW | LIVE_FILES | {"resources.csv", "adapter-binding.json", "boot-gpu-qualification.json", "model-pin.json"} | {
    f"{role}.{stream}.log" for role in OBS_EXEC for stream in ("stdout", "stderr")
}
LUID = re.compile(r"luid_0x[0-9a-f]{8}_0x[0-9a-f]{8}\Z")

PCI_INSTANCE = re.compile(r"PCI\\VEN_1002&DEV_[0-9A-F]{4}&SUBSYS_[0-9A-F]{8}&REV_[0-9A-F]{2}\\[A-Z0-9&]{1,128}", re.ASCII | re.IGNORECASE)
BDF = re.compile(r"0000:[0-9a-f]{2}:[01][0-9a-f]\.[0-7]")


def tools_for(profile):
    return (*TOOLS, MODEL_AUDIT) if profile == MODEL else TOOLS


def binding_path(profile):
    return MODEL_BINDING if profile == MODEL else BINDING


def fixed_paths(profile):
    paths = {STAGING / name for name in tools_for(profile)} | {PYTHON, PYTHON_DLL}
    paths |= {STAGING / "standard" / name for name in (
        "Evox2.Memory.psm1", "Evox2.OsStartup.psm1", "Evox2.Common.psm1", "Evox2.RuntimeDependencies.psm1")}
    if profile in LIVE_PROFILES:
        paths |= {STAGING / "standard" / name for name in STANDARD} | {ADLX, binding_path(profile)}
    if profile == LIMITED:
        paths |= {windows_path(p) for p in LIMITED_SETTINGS["pins"]}
    if profile == MODEL:
        paths |= {MODEL_FILE, MODEL_EXE, MODEL_REF, MODEL_QUAL} | {MODEL_BIN / dll for dll in MODEL_DLLS}
    return paths


def verify_local_source_pins(approval):
    pins = {windows_path(name): digest for name, digest in approval["pins"].items()}
    for relative in (*tools_for(approval["profile"]), *(f"standard/{name}" for name in STANDARD)):
        key = STAGING / relative
        if key in pins:
            pinned(HERE / relative, pins[key])
    if approval["profile"] == MODEL:
        pinned(HERE / MODEL_REF.name, MODEL_REF_SHA)


def capsule(data, profile, run_id, *, offline=False):
    required = {"schema", "scope", "profile", "run_id", "runs", "expires_utc", "source", "pins",
                "limits", "deadlines", "hardware", "fault"}
    keys(data, required | ({"experiment"} if profile == MODEL else set()), "C3 approval")
    require(type(data["schema"]) is int and data["schema"] == CAPSULE_SCHEMA
            and data["scope"] == ("model-load-experiment" if profile == MODEL else
                                  "limited-gpu-probe" if profile == LIMITED else
                                  "c3-offline-mock" if offline else "c3-non-model")
            and (profile not in (LIMITED, MODEL) or not offline)
            and profile in PROFILES and data["profile"] == profile
            and type(run_id) is str and RUN.fullmatch(run_id) and data["run_id"] == run_id,
            "C3 scope, schema, profile or run mismatch")
    integer(data["runs"], 1, 1, "one-run approval")
    integer(data["expires_utc"], 1, FULL, "approval expiry")
    supplied_limits = dict(data["limits"])
    sources = SOURCE
    limits, deadlines = (LIMITED_LIMITS, LIMITED_DEADLINES) if profile == LIMITED else (LIMITS, DEADLINES)
    if profile == MODEL:
        experimental = supplied_limits.pop("memory_contract", None)
        require(experimental == MODEL_CONTRACT, "experiment memory policy required")
        validate_gpu_binding(supplied_limits["gpu_binding"])
        limits = MODEL_LIMITS | {"gpu_binding": supplied_limits["gpu_binding"]}
        sources = SOURCE | {"c3e": "9789d94975fea9dc849b97366a1d8f1004d13a95"}
        contract = data["experiment"]
        keys(contract, {"approved", "operator_present", "review_ref", "operator_ref", "physical_upper_bound_bytes",
                        "runtime_upper_bound_bytes", "shards"}, "experiment approval")
        require(contract["approved"] is True and contract["operator_present"] is True
                and all(type(contract[k]) is str and 0 < len(contract[k].strip()) <= 200
                        for k in ("review_ref", "operator_ref"))
                and contract["physical_upper_bound_bytes"] is None and contract["runtime_upper_bound_bytes"] is None
                and contract["shards"] == [str(MODEL_FILE)], "experiment acknowledgement or fixed shard inventory")
    validate_limits(supplied_limits)
    require(data["source"] == sources and supplied_limits == limits and data["deadlines"] == deadlines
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
    paths = set(pins)
    expected_paths = set() if offline else fixed_paths(profile)
    if profile == MODEL:
        library = MODEL_BIN / "rocblas/library"
        data_files = {path for path in paths if path.is_relative_to(library) and path != library}
        require(len(data_files) == 150, "rocBLAS per-file pin inventory must have 150 entries")
        expected_paths |= data_files
    require(len(pins) == len(data["pins"]) and paths == expected_paths
            and all(type(v) is str and HEX.fullmatch(v) for v in pins.values()), "C3 pin inventory mismatch")
    if not offline and profile in LIVE_PROFILES:
        require(pins[binding_path(profile)] == hardware["binding_sha256"], "adapter binding pin mismatch")
        require(pins[ADLX] == hardware["adlx_sha256"], "ADLX pin mismatch")
    if profile == LIMITED:
        expected = LIMITED_SETTINGS["gpu_binding"]
        require(hardware["binding_sha256"] == expected["binding_sha256"]
                and hardware["adapter_luid"] == "luid_0x00000000_0x0000d868"
                and hardware["adlx_sha256"] == "485582503bd3d351c662a2219b39960ad17b432d122efe9a4d2dc8cdeadf3d78"
                and all(pins[windows_path(name)] == digest for name, digest in LIMITED_SETTINGS["pins"].items()),
                "limited GPU binary or binding pin mismatch")
    if profile == MODEL:
        gpu = supplied_limits["gpu_binding"]
        require(gpu["node_index"] == 0 and gpu["node_mask"] == 1
                and gpu["binding_sha256"] == hardware["binding_sha256"]
                and hardware["adlx_sha256"] == ADLX_SHA
                and hardware["adapter_luid"] == f'luid_0x{gpu["adapter_luid_high"] & 0xffffffff:08x}_0x{gpu["adapter_luid_low"]:08x}'
                and pins[MODEL_FILE] == MODEL_SHA and pins[MODEL_REF] == MODEL_REF_SHA
                and pins[MODEL_EXE] not in {OLD_MODEL_EXE_SHA, "0" * 64}
                and all(pins[MODEL_BIN / dll] == digest for dll, digest in MODEL_DLLS.items()),
                "model, runtime, or experiment binding pin mismatch")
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
