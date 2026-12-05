import copy
from pathlib import Path
import unittest

import audit as diag_audit
from test_hip_i3b1 import LIMITS, fixture_events, replay


APPROVED_BINDING = {
    "hip_bdf": "0000:c3:00.0",
    "adapter_luid_high": 0,
    "adapter_luid_low": 0x0000D868,
    "node_index": 0,
    "node_mask": 1,
    "vendor_id": 0x1002,
    "boot_filetime": 134408486585000000,
    "binding_sha256": "bae3e6862047c48c74d70309e2fef247a1c532afca63648a7ad865e7d65e5ee8",
}


def make_b1_2_fixture(binding=None, runtime_override=None):
    gb = copy.deepcopy(APPROVED_BINDING if binding is None else binding)
    config = copy.deepcopy(LIMITS) | {
        "schema": 2,
        "expected_effective_mode": "none",
        "gpu_binding": gb,
    }
    events = fixture_events("async")
    events[0]["config"] = copy.deepcopy(config)
    rt = events[2]
    rt.update({
        "hip_pci_bus_id": gb["hip_bdf"],
        "identity_source": "hip_pci_bus_id+approved_binding",
        "vendor_id": gb["vendor_id"],
        "boot_filetime": gb["boot_filetime"],
        "binding_sha256": gb["binding_sha256"],
        "adapter_luid_high": gb["adapter_luid_high"],
        "adapter_luid_low": gb["adapter_luid_low"],
        "node_index": gb["node_index"],
        "node_mask": gb["node_mask"],
    })
    if runtime_override:
        for k, v in runtime_override.items():
            if v is None:
                rt.pop(k, None)
            else:
                rt[k] = v
    return events, config


class HipI3B12Tests(unittest.TestCase):
    def assert_reject(self, events, config, expected_substr=None):
        result = replay(events, "async", config=config)
        self.assertEqual(result["status"], "REJECT", result)
        if expected_substr is not None:
            joined = " | ".join(result.get("errors", []))
            self.assertIn(expected_substr, joined, result)

    def test_valid_schema2_hip_bdf_and_approved_binding(self):
        events, config = make_b1_2_fixture()
        result = replay(events, "async", config=config)
        self.assertEqual(result["status"], "PLACEMENT_PASS", result)

    def test_reject_bdf_mismatch(self):
        events, config = make_b1_2_fixture(runtime_override={"hip_pci_bus_id": "0000:c4:00.0"})
        self.assert_reject(events, config, "gpu_binding")

    def test_reject_luid_mismatch(self):
        events, config = make_b1_2_fixture(runtime_override={"adapter_luid_low": 0x0000D869})
        self.assert_reject(events, config, "gpu_binding")

        events2, config2 = make_b1_2_fixture(runtime_override={"adapter_luid_high": 1})
        self.assert_reject(events2, config2, "gpu_binding")

    def test_reject_missing_or_malformed_pci_id(self):
        events, config = make_b1_2_fixture(runtime_override={"hip_pci_bus_id": None})
        self.assert_reject(events, config, "gpu_binding")

        for bad_bdf in ("0000:C3:00.0", "0000:c3:00.8", "c3:00.0", "0000:zz:00.0", ""):
            gb = copy.deepcopy(APPROVED_BINDING) | {"hip_bdf": bad_bdf}
            events_b, config_b = make_b1_2_fixture(binding=gb)
            self.assert_reject(events_b, config_b, "invalid gpu_binding values")

    def test_reject_old_boot_or_invalid_binding(self):
        # Old boot_filetime in runtime
        events, config = make_b1_2_fixture(runtime_override={"boot_filetime": 134408000000000000})
        self.assert_reject(events, config, "gpu_binding")

        # Mismatched binding_sha256 in runtime
        events2, config2 = make_b1_2_fixture(runtime_override={"binding_sha256": "0" * 64})
        self.assert_reject(events2, config2, "gpu_binding")

        # Malformed binding_sha256 in config
        gb = copy.deepcopy(APPROVED_BINDING) | {"binding_sha256": "not-a-sha256"}
        events3, config3 = make_b1_2_fixture(binding=gb)
        self.assert_reject(events3, config3, "invalid gpu_binding values")

        # Missing required key in gpu_binding
        events4, config4 = make_b1_2_fixture()
        del config4["gpu_binding"]["boot_filetime"]
        events4[0]["config"] = copy.deepcopy(config4)
        self.assert_reject(events4, config4, "invalid gpu_binding keys")

    def test_reject_non_amd_vendor(self):
        gb = copy.deepcopy(APPROVED_BINDING) | {"vendor_id": 0x10DE}
        events, config = make_b1_2_fixture(binding=gb)
        self.assert_reject(events, config, "invalid gpu_binding values")

        events2, config2 = make_b1_2_fixture(runtime_override={"vendor_id": 0x8086})
        self.assert_reject(events2, config2, "gpu_binding")

    def test_reject_node_mismatch(self):
        events, config = make_b1_2_fixture(runtime_override={"node_index": 1, "node_mask": 2})
        self.assert_reject(events, config, "gpu_binding")

        gb = copy.deepcopy(APPROVED_BINDING) | {"node_index": 0, "node_mask": 3}
        events2, config2 = make_b1_2_fixture(binding=gb)
        self.assert_reject(events2, config2, "invalid gpu_binding values")

    def test_reject_runtime_version_and_module_path_mismatch(self):
        events, config = make_b1_2_fixture(runtime_override={"runtime_version": 99999999})
        self.assert_reject(events, config, "runtime identity")

        events2, config2 = make_b1_2_fixture(runtime_override={"hip_path": "C:/Other/amdhip64_7.dll"})
        self.assert_reject(events2, config2, "runtime module path mismatch")

    def test_schema1_vs_schema2_separation_and_identity_source(self):
        # schema 1 must not include gpu_binding
        events1 = fixture_events("async")
        cfg1 = copy.deepcopy(LIMITS) | {"expected_effective_mode": "none", "gpu_binding": APPROVED_BINDING}
        events1[0]["config"] = copy.deepcopy(cfg1)
        self.assert_reject(events1, cfg1, "legacy schema 1")

        # schema 2 must include gpu_binding
        events2, config2 = make_b1_2_fixture()
        del config2["gpu_binding"]
        events2[0]["config"] = copy.deepcopy(config2)
        self.assert_reject(events2, config2, "invalid gpu_binding keys")

        # schema 2 must have exact identity_source
        events3, config3 = make_b1_2_fixture(runtime_override={"identity_source": "hip_luid"})
        self.assert_reject(events3, config3, "gpu_binding")

    def test_driver_source_b1_2_invariants(self):
        root = Path(__file__).resolve().parent.parent
        cpp = (root / "driver" / "model-load-diag.cpp").read_text(encoding="utf-8")
        self.assertNotIn("hipDeviceGetLuid", cpp)
        self.assertIn("hipDeviceGetPCIBusId", cpp)
        self.assertIn("EVOX2_HIP_GET(get_pci_bus_id, hipDeviceGetPCIBusId)", cpp)
        self.assertIn('state.config.at("schema") == 2', cpp)
        self.assertIn('config.at("gpu_binding")', cpp)
        # No hardcoded PCI BDF in driver source
        self.assertNotIn("0000:c3:00.0", cpp.lower())
        # Physical/nonlocal bounds remain governed by approved config (no relaxation)
        self.assertIn('u64(config, "gpu_physical_bound_bytes", true)', cpp)
        self.assertIn('u64(config, "gpu_nonlocal_bound_bytes", true)', cpp)


if __name__ == "__main__":
    unittest.main()
