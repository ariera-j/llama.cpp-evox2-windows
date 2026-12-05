"""HIP-I3-B1-2C comprehensive offline tests for live adapter-binding.json parsing, ro-probe validation, and limited GPU probe contract."""
import copy
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

from hip_i3_b1_interface import (
    LIMITED_PROBE_MAX_BYTES,
    audit_limited_gpu_probe,
    audit_ro_gpu_qual_probe,
    prepare_b1,
    prepare_limited_gpu_probe,
)
from hip_i3_c3_contract import CAPSULE_SCHEMA
from hip_i3_contract import (
    B1_2,
    BASE,
    FULL,
    GIB,
    MAIN,
    MODULES,
    PRODUCT,
    parse_live_adapter_binding,
    validate_observed_gpu_binding,
)

# Real EVO-X2 R4B-2 adapter-binding.json exact payload (boot record 71271)
LIVE_ADAPTER_BINDING_OBJ = {
    "adapter_luid": "luid_0x00000000_0x0000d868",
    "gpu_index": 0,
    "gpu_name": "AMD Radeon(TM) 8060S Graphics",
    "method": "adlx-pnp-setupapi-hip-wddm-v1",
    "boot_filetime": 134408486585000000,
    "pci_instance": "PCI\\VEN_1002&DEV_1586&SUBSYS_801D2014&REV_C1\\4&35FE04F8&0&0041",
    "adlx_sha256": "485582503bd3d351c662a2219b39960ad17b432d122efe9a4d2dc8cdeadf3d78",
    "hip_bdf": "0000:c5:00.0",
    "setupapi_bdf": "0000:c5:00.0",
    "wddm_bdf": "0000:c5:00.0",
}
LIVE_BINDING_BYTES = json.dumps(LIVE_ADAPTER_BINDING_OBJ, indent=2).encode("utf-8")
LIVE_BINDING_SHA = hashlib.sha256(LIVE_BINDING_BYTES).hexdigest()
LIVE_BOOT_START_FT = 134408486585000000
LIVE_BOOT_TIMECREATED_FT = 134408486589425636


def make_approved_gb(binding_sha=LIVE_BINDING_SHA):
    return {
        "hip_bdf": "0000:c5:00.0",
        "adapter_luid_high": 0,
        "adapter_luid_low": 0x0000D868,
        "node_index": 0,
        "node_mask": 1,
        "vendor_id": 0x1002,
        "boot_filetime": LIVE_BOOT_START_FT,
        "binding_sha256": binding_sha,
    }


def make_limited_capsule(alloc_bytes=LIMITED_PROBE_MAX_BYTES, max_allocs=1):
    return {
        "schema": 1,
        "scope": "limited-gpu-probe",
        "profile": "limited-gpu-64mib",
        "run_id": "b" * 32,
        "alloc_bytes": alloc_bytes,
        "max_allocations": max_allocs,
        "hold_ms": 5000,
        "wall_ms": 30000,
        "heartbeat_ms": 5000,
        "ram_floor_bytes": 4 * GIB,
        "commit_floor_bytes": 4 * GIB,
        "budget_floor_bytes": 4 * GIB,
        "gpu_binding": make_approved_gb(),
        "pins": {
            r"C:\probe\evox2-limited-gpu-probe.exe": "1" * 64,
            r"C:\probe\amdhip64_7.dll": "2" * 64,
            r"C:\probe\amd_comgr.dll": "3" * 64,
            r"C:\probe\rocm_kpack.dll": "4" * 64,
        },
    }


def make_valid_ro_probe_json():
    return {
        "pid": 12345,
        "creation_filetime": LIVE_BOOT_START_FT + 1000,
        "set_default_dll_dirs_ok": True,
        "host_memory_before": {"ok": True, "avail_phys": 27 * GIB, "total_phys": 32 * GIB, "avail_commit": 120 * GIB, "total_commit": 128 * GIB},
        "host_memory_after": {"ok": True, "avail_phys": 27 * GIB, "total_phys": 32 * GIB, "avail_commit": 120 * GIB, "total_commit": 128 * GIB},
        "dxgi": {
            "hr_factory": "0x00000000", "hr_enum": "0x00000000", "hr_desc": "0x00000000",
            "adapter_luid_high": 0, "adapter_luid_low": 0x0000D868,
            "vendor_id": 0x1002, "device_id": 0x1586, "flags": 0,
        },
        "d3d12": {"hr_create": "0x00000000", "node_count": 1},
        "hip": {
            "dll_loaded": True, "load_error": 0,
            "rc_runtime_version": 0, "runtime_version": 70253130,
            "rc_device_count": 0, "device_count": 1,
            "rc_get_device": 0, "active_device": 0,
            "rc_properties": 0, "gcn_arch_name": "gfx1151:sramecc-:xnack-",
            "rc_pci_bus_id": 0, "pci_bus_id_norm": "0000:c5:00.0",
            "rc_mem_info": 0, "mem_free": 90 * GIB, "mem_total": 96 * GIB,
        },
    }


def make_valid_limited_events(alloc_bytes=LIMITED_PROBE_MAX_BYTES):
    return [
        {"schema": 1, "seq": 1, "phase": "probe_ready", "pid": 4321, "creation_filetime": LIVE_BOOT_START_FT + 500},
        {"schema": 1, "seq": 2, "phase": "identified", "bdf": "0000:c5:00.0", "node_count": 1,
         "hip_path": r"C:\probe\amdhip64_7.dll"},
        {"schema": 1, "seq": 3, "phase": "pre_alloc", "avail_phys": 25 * GIB, "avail_commit": 119 * GIB},
        {"schema": 1, "seq": 4, "phase": "post_alloc", "alloc_bytes": alloc_bytes, "hip_malloc_rc": 0},
        {"schema": 1, "seq": 5, "phase": "post_free", "hip_free_rc": 0},
        {"schema": 1, "seq": 6, "phase": "probe_end", "reason": "normal_complete", "heartbeat_consumed": 9},
    ]


class HipI3B12CLimitedTests(unittest.TestCase):
    def test_parse_live_adapter_binding_and_raw_sha_mandatory(self):
        parsed = parse_live_adapter_binding(LIVE_BINDING_BYTES)
        self.assertEqual(parsed["hip_bdf"], "0000:c5:00.0")
        self.assertEqual(parsed["adapter_luid_high"], 0)
        self.assertEqual(parsed["adapter_luid_low"], 0x0000D868)
        self.assertEqual(parsed["vendor_id"], 0x1002)
        self.assertEqual(parsed["binding_sha256"], LIVE_BINDING_SHA)

        # Valid cross-check passes
        res = validate_observed_gpu_binding(
            make_approved_gb(), LIVE_BINDING_BYTES,
            observed_boot_start_filetime=LIVE_BOOT_START_FT,
            observed_node_count=1,
        )
        self.assertEqual(res["binding_sha256"], LIVE_BINDING_SHA)

        # Tampered raw bytes (even whitespace) fails SHA check — cannot bypass by omission
        tampered = LIVE_BINDING_BYTES + b" "
        with self.assertRaises(ValueError):
            validate_observed_gpu_binding(
                make_approved_gb(), tampered,
                observed_boot_start_filetime=LIVE_BOOT_START_FT,
                observed_node_count=1,
            )

        # Synthetic 8-key dict cannot be passed directly as raw live bytes
        with self.assertRaises(ValueError):
            validate_observed_gpu_binding(
                make_approved_gb(), make_approved_gb(),
                observed_boot_start_filetime=LIVE_BOOT_START_FT,
                observed_node_count=1,
            )

    def test_ro_probe_rejects_nonzero_exit_and_missing_hip_values(self):
        valid = make_valid_ro_probe_json()
        res = audit_ro_gpu_qual_probe(
            valid, exit_code=0, expected_bdf="0000:c5:00.0",
            expected_luid_high=0, expected_luid_low=0x0000D868,
        )
        self.assertEqual(res["status"], "RO_GPU_QUAL_PASS")

        # Non-zero exit rejected even if JSON looks ok
        with self.assertRaises(ValueError):
            audit_ro_gpu_qual_probe(valid, exit_code=1, expected_bdf="0000:c5:00.0",
                                    expected_luid_high=0, expected_luid_low=0x0000D868)

        # HIP DLL load error 126 rejected even if exit_code=0
        bad_hip = copy.deepcopy(valid)
        bad_hip["hip"]["dll_loaded"] = False
        bad_hip["hip"]["load_error"] = 126
        with self.assertRaises(ValueError):
            audit_ro_gpu_qual_probe(bad_hip, exit_code=0, expected_bdf="0000:c5:00.0",
                                    expected_luid_high=0, expected_luid_low=0x0000D868)

        # Missing runtime_version (0) rejected
        bad_ver = copy.deepcopy(valid)
        bad_ver["hip"]["runtime_version"] = 0
        with self.assertRaises(ValueError):
            audit_ro_gpu_qual_probe(bad_ver, exit_code=0, expected_bdf="0000:c5:00.0",
                                    expected_luid_high=0, expected_luid_low=0x0000D868)

        # free > total rejected
        bad_mem = copy.deepcopy(valid)
        bad_mem["hip"]["mem_free"] = 97 * GIB
        with self.assertRaises(ValueError):
            audit_ro_gpu_qual_probe(bad_mem, exit_code=0, expected_bdf="0000:c5:00.0",
                                    expected_luid_high=0, expected_luid_low=0x0000D868)

    def test_prepare_limited_gpu_probe_guards(self):
        cap = make_limited_capsule()
        prep = prepare_limited_gpu_probe(
            cap, r"C:\probe\evox2-limited-gpu-probe.exe",
            observed_binding_bytes=LIVE_BINDING_BYTES,
            observed_boot_start_filetime=LIVE_BOOT_START_FT,
            observed_node_count=1,
            available_ram_bytes=25 * GIB,
            available_commit_bytes=119 * GIB,
        )
        self.assertEqual(prep["max_allocations"], 1)

        # Reject > 64 MiB
        with self.assertRaises(ValueError):
            prepare_limited_gpu_probe(
                make_limited_capsule(alloc_bytes=LIMITED_PROBE_MAX_BYTES + 1),
                r"C:\probe\evox2-limited-gpu-probe.exe",
                observed_binding_bytes=LIVE_BINDING_BYTES,
                observed_boot_start_filetime=LIVE_BOOT_START_FT,
                observed_node_count=1,
                available_ram_bytes=25 * GIB,
                available_commit_bytes=119 * GIB,
            )

        # Reject > 1 allocation
        with self.assertRaises(ValueError):
            prepare_limited_gpu_probe(
                make_limited_capsule(max_allocs=2),
                r"C:\probe\evox2-limited-gpu-probe.exe",
                observed_binding_bytes=LIVE_BINDING_BYTES,
                observed_boot_start_filetime=LIVE_BOOT_START_FT,
                observed_node_count=1,
                available_ram_bytes=25 * GIB,
                available_commit_bytes=119 * GIB,
            )

        # Reject arbitrary EXE
        cap_arb = make_limited_capsule()
        cap_arb["pins"][r"C:\Windows\System32\cmd.exe"] = "9" * 64
        with self.assertRaises(ValueError):
            prepare_limited_gpu_probe(
                cap_arb, r"C:\Windows\System32\cmd.exe",
                observed_binding_bytes=LIVE_BINDING_BYTES,
                observed_boot_start_filetime=LIVE_BOOT_START_FT,
                observed_node_count=1,
                available_ram_bytes=25 * GIB,
                available_commit_bytes=119 * GIB,
            )

        # Reject insufficient RAM before allocation
        with self.assertRaises(ValueError):
            prepare_limited_gpu_probe(
                cap, r"C:\probe\evox2-limited-gpu-probe.exe",
                observed_binding_bytes=LIVE_BINDING_BYTES,
                observed_boot_start_filetime=LIVE_BOOT_START_FT,
                observed_node_count=1,
                available_ram_bytes=4 * GIB,  # < 4 GiB + 64 MiB
                available_commit_bytes=119 * GIB,
            )

    def test_audit_limited_probe_faults_and_pid_gpu_unverified(self):
        events = make_valid_limited_events()
        # Missing PID GPU samples -> unverified (NEVER coerced to zero)
        res = audit_limited_gpu_probe(
            events, expected_pid=4321, expected_creation_ft=LIVE_BOOT_START_FT + 500,
            expected_bdf="0000:c5:00.0", alloc_bytes=LIMITED_PROBE_MAX_BYTES,
            exit_code=0, pid_gpu_samples=[{"dedicated_bytes": None, "shared_bytes": None}],
        )
        self.assertEqual(res["status"], "LIMITED_GPU_PROBE_PASS")
        self.assertEqual(res["pid_gpu_status"], "unverified")

        # PID mismatch rejected
        with self.assertRaises(ValueError):
            audit_limited_gpu_probe(events, expected_pid=9999, expected_creation_ft=LIVE_BOOT_START_FT + 500,
                                    expected_bdf="0000:c5:00.0", alloc_bytes=LIMITED_PROBE_MAX_BYTES, exit_code=0)

        # hipMalloc failure rejected
        ev_mf = copy.deepcopy(events)
        ev_mf[3]["hip_malloc_rc"] = 2
        with self.assertRaises(ValueError):
            audit_limited_gpu_probe(ev_mf, expected_pid=4321, expected_creation_ft=LIVE_BOOT_START_FT + 500,
                                    expected_bdf="0000:c5:00.0", alloc_bytes=LIMITED_PROBE_MAX_BYTES, exit_code=0)

        # hipFree failure rejected
        ev_ff = copy.deepcopy(events)
        ev_ff[4]["hip_free_rc"] = 1
        with self.assertRaises(ValueError):
            audit_limited_gpu_probe(ev_ff, expected_pid=4321, expected_creation_ft=LIVE_BOOT_START_FT + 500,
                                    expected_bdf="0000:c5:00.0", alloc_bytes=LIMITED_PROBE_MAX_BYTES, exit_code=0)

        # Heartbeat timeout / wall timeout / stop_requested rejected as non-normal
        for bad_reason, bad_rc in (("heartbeat_timeout", 31), ("wall_timeout", 32), ("stop_requested", 30)):
            ev_s = copy.deepcopy(events)
            ev_s[5]["reason"] = bad_reason
            with self.assertRaises(ValueError):
                audit_limited_gpu_probe(ev_s, expected_pid=4321, expected_creation_ft=LIVE_BOOT_START_FT + 500,
                                        expected_bdf="0000:c5:00.0", alloc_bytes=LIMITED_PROBE_MAX_BYTES, exit_code=bad_rc)

        # Heartbeat never consumed rejected
        ev_hb0 = copy.deepcopy(events)
        ev_hb0[5]["heartbeat_consumed"] = 0
        with self.assertRaises(ValueError):
            audit_limited_gpu_probe(ev_hb0, expected_pid=4321, expected_creation_ft=LIVE_BOOT_START_FT + 500,
                                    expected_bdf="0000:c5:00.0", alloc_bytes=LIMITED_PROBE_MAX_BYTES, exit_code=0)

    def test_windows_path_json_escaping_and_model_exit_3(self):
        # Verify Windows backslash path round-trips cleanly through JSON
        row = json.dumps({"hip_path": r"C:\llama-build\_logs\codex\b1-2c-limited-probe\amdhip64_7.dll"})
        parsed = json.loads(row)
        self.assertTrue(parsed["hip_path"].endswith(r"\amdhip64_7.dll"))
        self.assertEqual(CAPSULE_SCHEMA, 5)
        runner = Path(__file__).resolve().parent / "run_hip_i3_load.py"
        p = subprocess.run([sys.executable, str(runner), "model"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 3)
        self.assertIn("HOLD", p.stderr)


if __name__ == "__main__":
    unittest.main()
