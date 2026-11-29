import copy
import json
import os
import unittest
from pathlib import Path

from audit import HOST, MAX_U64, TARGETS, audit, budget_checks, load_json, placement, remaining
from make_reference import FILES, build


REFERENCE = json.loads((FILES / "fast-reference.json").read_text())
ENTRIES = REFERENCE["tensors"]
GIB = 1 << 30
LIMITS = {
    "schema": 1, "expected_effective_mode": "none",
    "start_ram_bytes": 16 * GIB, "end_ram_bytes": 16 * GIB, "ram_floor_bytes": 4 * GIB,
    "commit_floor_bytes": 4 * GIB, "budget_floor_bytes": 4 * GIB, "max_sample_ms": 100,
    "gpu_physical_bound_bytes": 3 * GIB, "gpu_nonlocal_bound_bytes": 0, "pinned_nonlocal_bound_bytes": 0,
}


def fixture_rows():
    result = []
    offset = 0
    for name, item in ENTRIES.items():
        host = name == HOST
        size = item["bytes"]
        if item["type"] in {"f32", "f16", "bf16"}:
            nb0, block = (4 if item["type"] == "f32" else 2), 1
        else:
            nb0, block = {"q4_k": (144, 256), "q6_k": (210, 256), "q8_0": (34, 32),
                          "q3_0_rocmfpx": (14, 32), "q4_0_rocmfp4_fast": (17, 32)}[item["type"]]
        ne = item["ne"]
        nb1 = ne[0] // block * nb0
        nb2 = nb1 * ne[1]
        nb = [nb0, nb1, nb2, nb2 * ne[2]]
        alloc = size if host or block == 1 else size + ((-ne[0]) % 512) // block * nb0
        buft = "CPU" if host else "ROCm0"
        result.append({
            "kind": "tensor", "name": name, "root": name, "type": item["type"],
            "type_id": item["type_id"], "ne": ne.copy(), "nb": nb, "span": size, "root_span": size,
            "root_offset": 0 if host else offset, "view_offset": 0, "allocation": alloc,
            "alignment": 32 if host else 128, "buffer_id": 1 if host else 2,
            "buffer_size": size if host else REFERENCE["device_static_bytes"],
            "range_ok": True, "data_present": True, "root_data_present": True, "base_present": True, "is_view": False, "buffer_name": buft, "buft": buft,
            "usage_weights": True, "host": host, "device": buft, "registry": "CPU" if host else "ROCm",
            "roc_default": not host, "cpu_default": host, "cpu_mapped": False,
            "hip": None if host else {"status": 0, "device_memory": True, "managed": False, "physical_device": 0},
        })
        if not host:
            offset += (alloc + 127) & ~127
    assert offset == REFERENCE["device_static_bytes"]
    return result


def sample(phase="pre_arena", label="ROCm0", request=90 * GIB, **extra):
    return {
        "kind": "sample", "phase": phase, "label": label, "request_bytes": request,
        "physical_ok": True, "physical_free": 24 * GIB, "commit_ok": True, "commit": 10 * GIB,
        "commit_limit": 128 * GIB, "hip_status": 0, "hip_free": 96 * GIB, "hip_total": 96 * GIB,
        "local_hresult": 0, "local_budget": 96 * GIB, "local_usage": 0, "nonlocal_hresult": 0,
        "nonlocal_budget": 0, "nonlocal_usage": 0, "sample_elapsed_ms": 5,
        "checks": {"lease": True}, **extra,
    }


def stamped_sample(phase, label="", request=0, **extra):
    row = sample(phase, label, request, **extra)
    checks, charges = budget_checks(row, LIMITS)
    return row | charges | {"checks": checks, "allow": all(checks.values())}


def fixture_events():
    result = [{"kind": "limits", "config": LIMITS}, {"kind": "driver_ready", "pid": 999},
              stamped_sample("before_load", request=REFERENCE["device_static_bytes"]),
              {"kind": "gguf_count", "count": len(ENTRIES)}]
    for name, item in ENTRIES.items():
        result.append({"kind": "gguf_tensor", "name": name, "type": item["type"].upper(),
                       "bytes": item["bytes"], "match": True})
    result.append(stamped_sample("before_mappings", detail="none"))
    for name, item in ENTRIES.items():
        result.append({"kind": "planned_tensor", "name": name, "buft": "CPU" if name == HOST else "ROCm0",
                       "bytes": item["bytes"], "match": True})
    result += [
        stamped_sample("planned_complete"), stamped_sample("pre_arena", "CPU", ENTRIES[HOST]["bytes"]),
        stamped_sample("post_arena", "CPU", ENTRIES[HOST]["bytes"]),
        stamped_sample("pre_arena", "ROCm0", REFERENCE["device_static_bytes"]),
        stamped_sample("post_arena", "ROCm0", REFERENCE["device_static_bytes"]),
        stamped_sample("before_upload"), stamped_sample("progress", detail="0"),
    ]
    for name, item in ENTRIES.items():
        result.append(stamped_sample("pre_tensor_io", "host_read" if name == HOST else "async", item["bytes"], detail=name))
    result += [stamped_sample("progress", detail="1"), stamped_sample("after_load_before_visit")]
    result += fixture_rows()
    result += [{"kind": "model_freed"}, {"kind": "backend_free"}, stamped_sample("after_backend_free"),
               {"kind": "driver_end", "exit_code": 0}]
    return [row | {"schema": 1, "seq": seq, "ticks_ms": seq, "utc_filetime_100ns": 134000000000000000 + seq}
            for seq, row in enumerate(result, 1)]


class PlacementTests(unittest.TestCase):
    def setUp(self):
        self.rows = fixture_rows()
        self.target = next(row for row in self.rows if "nb" in ENTRIES[row["name"]])

    def placement(self):
        return placement(self.rows, ENTRIES, "none")

    def test_fixed_reference_and_counts(self):
        self.assertEqual(build(FILES / "tensors.csv", FILES / "tensor-targets.csv"), REFERENCE)
        result = self.placement()
        self.assertFalse(result["errors"])
        self.assertEqual(result["target_matches"], TARGETS)
        self.assertEqual(result["model_tensor_count"], 1239)
        self.assertEqual(result["by_buft"]["CPU"]["payload_bytes"], 521472000)
        self.assertEqual(result["by_buft"]["ROCm0"]["unique_buffer_bytes"], 92951820544)
        self.assertEqual(result["unique_buffers"], 2)
        self.assertTrue(any("TENSOR_ALLOW_RESHAPE" in x["reason"][0] for x in result["correspondence"]))

    def test_target_missing_and_duplicate(self):
        self.rows.append(copy.copy(self.target))
        self.assertTrue(any("duplicate" in x for x in self.placement()["errors"]))
        self.rows = [row for row in self.rows if row["name"] != self.target["name"]]
        self.assertTrue(any("missing" in x for x in self.placement()["errors"]))

    def test_type_shape_stride_and_payload(self):
        for key, val in {"type_id": 3, "type": "q6_k", "ne": [3, 3, 1, 1], "nb": [8, 64, 128, 128],
                         "span": 1, "allocation": 1}.items():
            with self.subTest(key=key):
                old = self.target[key]
                self.target[key] = val
                self.assertTrue(self.placement()["errors"])
                self.target[key] = old

    def test_cpu_pinned_managed_split_other_device(self):
        changes = [
            {"buft": "CPU", "host": True, "roc_default": False, "hip": None},
            {"buft": "ROCm_Host", "host": True, "roc_default": False},
            {"hip": self.target["hip"] | {"managed": True}},
            {"buft": "ROCm_Split", "roc_default": False},
            {"device": "ROCm1", "hip": self.target["hip"] | {"physical_device": 1}},
            {"hip": None}, {"hip": {"status": 1}}, {"usage_weights": False},
        ]
        for update in changes:
            with self.subTest(update=update):
                old = self.target.copy()
                self.target.update(update)
                self.assertTrue(self.placement()["errors"])
                self.target.update(old)

    def test_range_view_alias_and_overlap(self):
        for update in [
            {"root_offset": MAX_U64}, {"root_offset": MAX_U64 + 1}, {"range_ok": False},
            {"is_view": True, "view_offset": self.target["span"], "root": "unrelated"},
            {"is_view": True, "root": "unexplained"},
            {"buffer_size": 0}, {"root_span": -1},
        ]:
            with self.subTest(update=update):
                old = self.target.copy()
                self.target.update(update)
                self.assertTrue(self.placement()["errors"])
                self.target.update(old)
        previous_root = next(row for row in self.rows if row["buffer_id"] == 2 and row is not self.target)
        self.target["root_offset"] = previous_root["root_offset"]
        self.assertTrue(any("overlaps" in x for x in self.placement()["errors"]))

    def test_shared_capacity_is_not_added_per_tensor(self):
        self.assertEqual(self.placement()["unique_buffers"], 2)
        self.target["buffer_size"] += 128
        self.assertTrue(any("inconsistent" in x for x in self.placement()["errors"]))

    def test_unexplained_extra_or_missing_non_target(self):
        self.rows[0]["name"] = "extra.weight"
        result = self.placement()
        self.assertTrue(any("unregistered" in x for x in result["errors"]))
        self.assertTrue(any("missing" in x for x in result["errors"]))

    def test_mapped_host_only_in_mmap(self):
        host = next(row for row in self.rows if row["name"] == HOST)
        host.update(buft="CPU_Mapped", buffer_name="CPU_Mapped", cpu_default=False, cpu_mapped=True)
        self.assertTrue(self.placement()["errors"])
        self.assertFalse(placement(self.rows, ENTRIES, "mmap")["errors"])


class BudgetTests(unittest.TestCase):
    def checks(self, **extra):
        return budget_checks(sample(**extra), LIMITS)[0]

    def test_allow_with_four_distinct_capacity_inputs(self):
        self.assertTrue(all(self.checks().values()))

    def test_budget_limited_arena_is_rejected_before_mock_call(self):
        calls = []
        for current_usage in [0, 4 * GIB]:
            if all(self.checks(local_usage=current_usage).values()):
                calls.append("alloc")
        self.assertEqual(calls, ["alloc"])

    def test_insufficient_independent_budgets(self):
        for key, proposed in [
            ("physical", {"physical_free": 7 * GIB}), ("local", {"local_budget": 92 * GIB}),
            ("hip", {"hip_free": 93 * GIB}), ("commit", {"commit": 34 * GIB}),
            ("nonlocal", {"nonlocal_budget": 3 * GIB, "nonlocal_usage": 1}),
        ]:
            self.assertFalse(self.checks(**proposed)[key])

    def test_missing_apis_do_not_read_as_zero(self):
        for key, proposed in [
            ("local", {"local_hresult": -1, "local_budget": None, "local_usage": None}),
            ("nonlocal", {"nonlocal_hresult": -1, "nonlocal_budget": None, "nonlocal_usage": None}),
            ("commit", {"commit_ok": False, "commit": None, "commit_limit": None}),
            ("physical", {"physical_ok": False, "physical_free": None}),
            ("hip", {"hip_status": 1, "hip_free": None, "hip_total": None}),
        ]:
            self.assertFalse(self.checks(**proposed)[key])
        self.assertTrue(self.checks()["nonlocal"])

    def test_overflow_wrong_types_and_negative(self):
        self.assertFalse(remaining(MAX_U64, 0, MAX_U64, 1))
        self.assertTrue(remaining(MAX_U64, 0, MAX_U64 - 1, 1))
        for value in [MAX_U64 + 1, -1, True, None, 1.0, "1"]:
            with self.subTest(value=value):
                self.assertFalse(remaining(value, 0, 0, 1))
                self.assertFalse(self.checks(request=value)["request"])
        self.assertFalse(self.checks(label="ROCm_Split")["request"])

    def test_sync_io_charges_both_host_spans(self):
        row = sample("pre_tensor_io", "sync", 2 * GIB, physical_free=7 * GIB)
        checks, charges = budget_checks(row, LIMITS)
        self.assertEqual(charges["charge_phys"], 4 * GIB)
        self.assertFalse(checks["physical"])
        self.assertFalse(self.checks(phase="pre_tensor_io", label="sync", request=MAX_U64)["request"])
        self.assertFalse(self.checks(local_hresult=1)["local"])

    def test_timeout_delayed_sample_and_lost_lease(self):
        self.assertFalse(self.checks(sample_elapsed_ms=101)["timely"])
        self.assertFalse(self.checks(checks={"lease": False})["lease"])

    def test_prefetch_full_file_charge_and_breakpoint_end_floor(self):
        self.assertFalse(self.checks(phase="pre_mmap", request=93484237760)["physical"])
        self.assertTrue(self.checks(phase="after_backend_free", request=0, physical_free=16 * GIB)["physical"])
        self.assertFalse(self.checks(phase="after_backend_free", request=0, physical_free=16 * GIB - 1)["physical"])


class ReplayTests(unittest.TestCase):
    def test_full_synthetic_event_replay(self):
        result = audit(fixture_events(), REFERENCE)
        self.assertEqual(result["status"], "PLACEMENT_PASS", result["errors"])
        self.assertEqual(result["gguf_tensor_count"], 1239)
        self.assertEqual(result["planned_tensor_count"], 1239)

    def test_replay_rejects_a_dropped_request(self):
        rows = fixture_events()
        next(row for row in rows if row.get("phase") == "pre_arena")["kind"] = "dropped"
        result = audit(rows, REFERENCE)
        self.assertEqual(result["status"], "REJECT")
        self.assertTrue(any("does not match" in reason for reason in result["errors"]))

    def test_replay_rejects_incomplete_process_and_forged_gate(self):
        rows = fixture_events()
        next(row for row in rows if row.get("phase") == "pre_arena")["local_hresult"] = -1
        result = audit(rows[:-1], REFERENCE)
        self.assertEqual(result["status"], "REJECT")
        self.assertTrue(any("replay disagreed" in reason for reason in result["errors"]))
        self.assertTrue(any("success record missing" in reason for reason in result["errors"]))

    def test_duplicate_json_keys(self):
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            load_json('{"status":0,"status":1}')


@unittest.skipUnless(os.environ.get("HIP_I3B1_SOURCE"), "provide patched source via HIP_I3B1_SOURCE")
class StaticTests(unittest.TestCase):
    def source(self, path):
        return (Path(os.environ["HIP_I3B1_SOURCE"]) / path).read_text()

    def test_preallocation_is_before_original_allocator(self):
        code = self.source("ggml/src/ggml-backend.cpp").split("for (const ggml_backend_buft_alloc_buffer_n_plan_item & item : plan)")[1]
        pre = code.index("gate(user, 0, item.size)")
        alloc = code.index("ggml_backend_buft_alloc_buffer(buft, item.size)")
        post = code.index("gate(user, 1, item.size)")
        self.assertLess(pre, alloc)
        self.assertLess(alloc, post)
        self.assertIn("ggml_backend_buffer_free(previous)", code[pre:alloc])
        self.assertIn("ggml_backend_buffer_free(buffer)", code[post:])

    def test_disabled_and_partial_cleanup_static(self):
        model = self.source("src/llama-model.cpp")
        loader = self.source("src/llama-model-loader.cpp")
        self.assertIn("buf = ggml_backend_alloc_ctx_tensors_from_buft(ctx, buft);", model)
        self.assertIn('option(LLAMA_EVOX2_LOAD_DIAG "Build the isolated EVO-X2 model load diagnostic" OFF)', self.source("CMakeLists.txt"))
        self.assertIn("if (armed) { release(); }", loader)
        self.assertIn("cleanup{release_on_abort, diagnostic}", loader)
        partial = loader.split("const auto release_on_abort")[1].split("struct abort_cleanup")[0]
        for operation in ["ggml_backend_synchronize", "ggml_backend_event_free", "ggml_backend_buffer_free", "ggml_backend_free(upload_backend)"]:
            self.assertIn(operation, partial)
        self.assertLess(loader.index("ggml_backend_free(upload_backend);\n#ifdef"), loader.index("cleanup.armed = false"))

    def test_driver_load_only_and_metadata_only(self):
        code = self.source("tools/evox2/hip-i3b1/model-load-diag.cpp")
        order = ["before_load", "model.reset(llama_model_load_from_file", "after_load_before_visit",
                 "require(llama_evox2_visit_v1", "model.reset()", "session.close()", 'state.sample("after_backend_free")']
        positions = [code.index(item, code.index("static void load_once")) for item in order]
        self.assertEqual(positions, sorted(positions))
        for forbidden in ("llama_decode(", "llama_encode(", "llama_init_from_model(", "hipMemcpy(", "hipMalloc("):
            self.assertNotIn(forbidden, code)
        self.assertNotIn("ggml_backend_tensor_get(", self.source("src/llama-evox2-diag.cpp"))


if __name__ == "__main__":
    unittest.main()
