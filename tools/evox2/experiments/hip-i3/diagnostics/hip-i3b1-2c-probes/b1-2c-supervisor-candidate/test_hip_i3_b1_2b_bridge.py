"""HIP-I3-B1-2B/C supervisor bridge tests (schema 2 GPU binding + independent live adapter-binding.json checks)."""
import copy
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

from hip_i3_b1_interface import check_b1_ready, driver_config, prepare_b1
from hip_i3_c3_contract import CAPSULE_SCHEMA
from hip_i3_contract import (
    B1_2,
    BASE,
    FULL,
    GIB,
    MAIN,
    MODULES,
    PRODUCT,
    capacity,
    validate_approval,
    validate_limits,
    validate_observed_gpu_binding,
)

# Real EVO-X2 current boot (record 71271) confirmed in R4B-2 adapter-binding.json
LIVE_BOOT_START_FT = 134408486585000000
LIVE_BOOT_TIMECREATED_FT = 134408486589425636
LIVE_ADAPTER_BINDING_RAW_OBJ = {
    "adapter_luid": "luid_0x00000000_0x0000d868",
    "gpu_index": 0,
    "gpu_name": "AMD Radeon(TM) 8060S Graphics",
    "method": "adlx-pnp-setupapi-hip-wddm-v1",
    "boot_filetime": LIVE_BOOT_START_FT,
    "pci_instance": "PCI\\VEN_1002&DEV_1586&SUBSYS_801D2014&REV_C1\\4&35FE04F8&0&0041",
    "adlx_sha256": "485582503bd3d351c662a2219b39960ad17b432d122efe9a4d2dc8cdeadf3d78",
    "hip_bdf": "0000:c5:00.0",
    "setupapi_bdf": "0000:c5:00.0",
    "wddm_bdf": "0000:c5:00.0",
}
LIVE_BINDING_BYTES = json.dumps(LIVE_ADAPTER_BINDING_RAW_OBJ, indent=2).encode("utf-8")
LIVE_BINDING_SHA = hashlib.sha256(LIVE_BINDING_BYTES).hexdigest()

LIVE_GPU_BINDING = {
    "hip_bdf": "0000:c5:00.0",
    "adapter_luid_high": 0,
    "adapter_luid_low": 0x0000D868,
    "node_index": 0,
    "node_mask": 1,
    "vendor_id": 0x1002,
    "boot_filetime": LIVE_BOOT_START_FT,
    "binding_sha256": LIVE_BINDING_SHA,
}


def make_b1_2_limits(physical_bound=FULL):
    return {
        "schema": 2,
        "expected_effective_mode": "none",
        "hip_runtime_version": 70253130,
        "start_ram_bytes": 16 * GIB,
        "end_ram_bytes": 16 * GIB,
        "ram_floor_bytes": 4 * GIB,
        "commit_floor_bytes": 4 * GIB,
        "budget_floor_bytes": 4 * GIB,
        "gpu_physical_bound_bytes": physical_bound,
        "gpu_nonlocal_bound_bytes": FULL,
        "pinned_nonlocal_bound_bytes": FULL,
        "wall_ms": 900000,
        "heartbeat_ms": 30000,
        "max_sample_ms": 5000,
        "gpu_binding": copy.deepcopy(LIVE_GPU_BINDING),
    }


def make_b1_2_approval(run_id="a" * 32, physical_bound=FULL):
    pins = {
        r"C:\diag\evox2-model-load-diag.exe": "4366857b1bdcae30526a8cf4927652affb1d9523fb178cca03f8a6b0d182fc00",
        r"C:\diag\evox2-build.json": "1" * 64,
        r"C:\diag\fast-reference.json": B1_2["reference/fast-reference.json"],
        r"C:\mon\monitor-llamaprocess.ps1": "2" * 64,
        r"C:\mon\monitor-evox2ramdetail.ps1": "3" * 64,
        r"C:\mon\evox2-adlx-gpu-monitor.exe": "4" * 64,
        r"C:\mon\evox2.memory.psm1": "5" * 64,
    }
    for mod in sorted(MODULES):
        pins[rf"C:\diag\{mod}"] = "6" * 64
    return {
        "schema": 1,
        "scope": "model",
        "run_id": run_id,
        "runs": 1,
        "expires_utc": LIVE_BOOT_START_FT + 10_000_000_000,
        "pins": pins,
        "deadlines": {
            "lease_ms": 15000,
            "renew_ms": 3000,
            "heartbeat_interval_ms": 1000,
            "ready_ms": 10000,
            "grace_ms": 5000,
            "exit_confirm_ms": 5000,
            "ram_gap_ms": 1000,
            "monitor_gap_ms": 4000,
            "adlx_gap_ms": 4000,
        },
        "limits": make_b1_2_limits(physical_bound=physical_bound),
        "model": {
            "path": r"C:\models\fast-ple16.gguf",
            "size": 93_484_237_760,
            "mtime_filetime_100ns": 134000000000000000,
            "change_control": "HOLD-TEST-ONLY",
        },
        "load_mode": "none",
        "expected_pmode": "Performance",
        "source": {
            "main": MAIN,
            "base": BASE,
            "product": PRODUCT,
            "build": "a" * 40,
            "sdk": "10.0.0",
            "arch": "gfx1151",
            "device": "ROCm0",
            "patch": B1_2["hip-i3b1-2.patch"],
            "driver": B1_2["driver/model-load-diag.cpp"],
            "reference": B1_2["reference/fast-reference.json"],
            "audit": B1_2["audit.py"],
        },
        "bound_evidence": {
            "gpu_physical_bound_bytes": None if physical_bound == FULL else "7" * 64,
            "gpu_nonlocal_bound_bytes": "8" * 64,
            "pinned_nonlocal_bound_bytes": "9" * 64,
            "stop_latency": "a" * 64,
        },
    }


class HipI3B12BBridgeTests(unittest.TestCase):
    def test_schema_separation_and_valid_b1_2_bridge(self):
        # Distinct schema versions are preserved: C3 capsule=5, driver config=2, driver JSONL row=1
        self.assertEqual(CAPSULE_SCHEMA, 5)
        approval = make_b1_2_approval(physical_bound=FULL)
        validate_approval(approval, "model", "a" * 32)
        self.assertTrue(validate_observed_gpu_binding(
            approval["limits"]["gpu_binding"],
            LIVE_BINDING_BYTES,
            observed_boot_start_filetime=LIVE_BOOT_START_FT,
            observed_node_count=1,
        ))
        # Handshake check with driver JSONL schema=1 and config schema=2
        cfg = driver_config(approval["limits"], (1000, LIVE_BOOT_START_FT + 100))
        l1 = (json.dumps({"schema": 1, "seq": 1, "kind": "limits", "process": 2000, "ticks_ms": 100, "config": cfg}) + "\n").encode()
        l2 = (json.dumps({"schema": 1, "seq": 2, "kind": "driver_ready", "pid": 2000, "process_start_100ns": LIVE_BOOT_START_FT + 200, "ticks_ms": 120}) + "\n").encode()
        self.assertEqual(check_b1_ready(l1, l2, cfg, (2000, LIVE_BOOT_START_FT + 200)), [2000, LIVE_BOOT_START_FT + 200])

    def test_reject_bdf_c3_vs_c5_mismatch(self):
        approved_wrong_c3 = copy.deepcopy(LIVE_GPU_BINDING) | {"hip_bdf": "0000:c3:00.0"}
        with self.assertRaises(ValueError):
            validate_observed_gpu_binding(
                approved_wrong_c3,
                LIVE_BINDING_BYTES,
                observed_boot_start_filetime=LIVE_BOOT_START_FT,
                observed_node_count=1,
            )

    def test_reject_boot_starttime_vs_timecreated_confusion(self):
        approved_timecreated = copy.deepcopy(LIVE_GPU_BINDING) | {"boot_filetime": LIVE_BOOT_TIMECREATED_FT}
        with self.assertRaises(ValueError):
            validate_observed_gpu_binding(
                approved_timecreated,
                LIVE_BINDING_BYTES,
                observed_boot_start_filetime=LIVE_BOOT_START_FT,
                observed_node_count=1,
            )

    def test_reject_approved_vs_observed_binding_mismatch(self):
        bad_raw = json.dumps(copy.deepcopy(LIVE_ADAPTER_BINDING_RAW_OBJ) | {"adapter_luid": "luid_0x00000000_0x0000d869"}).encode("utf-8")
        with self.assertRaises(ValueError):
            validate_observed_gpu_binding(
                LIVE_GPU_BINDING, bad_raw,
                observed_boot_start_filetime=LIVE_BOOT_START_FT,
                observed_node_count=1,
            )
        approved_bad_sha = copy.deepcopy(LIVE_GPU_BINDING) | {"binding_sha256": "0" * 64}
        with self.assertRaises(ValueError):
            validate_observed_gpu_binding(
                approved_bad_sha, LIVE_BINDING_BYTES,
                observed_boot_start_filetime=LIVE_BOOT_START_FT,
                observed_node_count=1,
            )

    def test_reject_config_schema_mismatch(self):
        # schema 1 with gpu_binding must fail
        lim1 = make_b1_2_limits() | {"schema": 1}
        with self.assertRaises(ValueError):
            validate_limits(lim1)
        # schema 2 without gpu_binding must fail
        lim2 = make_b1_2_limits()
        del lim2["gpu_binding"]
        with self.assertRaises(ValueError):
            validate_limits(lim2)
        # schema 3 must fail
        lim3 = make_b1_2_limits() | {"schema": 3}
        with self.assertRaises(ValueError):
            validate_limits(lim3)

    def test_reject_missing_node_evidence(self):
        for bad_nodes in (None, 0):
            with self.assertRaises(ValueError):
                validate_observed_gpu_binding(
                    LIVE_GPU_BINDING, LIVE_BINDING_BYTES,
                    observed_boot_start_filetime=LIVE_BOOT_START_FT,
                    observed_node_count=bad_nodes,
                )

    def test_reject_old_boot_and_old_pin(self):
        with self.assertRaises(ValueError):
            validate_observed_gpu_binding(
                LIVE_GPU_BINDING, LIVE_BINDING_BYTES,
                observed_boot_start_filetime=LIVE_BOOT_START_FT + 10_000_000,
                observed_node_count=1,
            )
        approval = make_b1_2_approval()
        approval["source"]["patch"] = "f497c04b3dd85e853eddf40242296bfeca607c2ad5b50629e12ea68d34c826dd"  # old B1-1 patch
        with self.assertRaises(ValueError):
            validate_approval(approval, "model", "a" * 32)

    def test_full_charge_physical_bound_holds_on_25gib_host(self):
        approval = make_b1_2_approval(physical_bound=FULL)
        # 25.42 GiB free RAM cannot satisfy 92.95 GB arena full-charge + 4 GiB floor -> must HOLD
        self.assertFalse(capacity(approval["limits"], 27_294_801_920, 128_709_365_760))
        with self.assertRaises(ValueError):
            prepare_b1(
                approval, "1" * 64, "2" * 64, (1000, LIVE_BOOT_START_FT + 100),
                27_294_801_920, 128_709_365_760,
                r"C:\diag\evox2-model-load-diag.exe",
                rf"C:\run\{'a'*32}\driver.jsonl",
                rf"C:\run\{'a'*32}\driver-config.json",
                r"C:\diag\fast-reference.json",
                observed_binding_bytes=LIVE_BINDING_BYTES,
                observed_boot_start_filetime=LIVE_BOOT_START_FT,
                observed_node_count=1,
            )

    def test_model_command_remains_exit_3_hold(self):
        runner = Path(__file__).resolve().parent / "run_hip_i3_load.py"
        p = subprocess.run([sys.executable, str(runner), "model"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 3)
        self.assertIn("HOLD", p.stderr)


if __name__ == "__main__":
    unittest.main()
