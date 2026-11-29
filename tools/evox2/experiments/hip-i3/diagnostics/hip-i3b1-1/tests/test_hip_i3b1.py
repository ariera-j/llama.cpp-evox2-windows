import copy
import json
import os
import unittest
from pathlib import Path

from audit import (
    FILE_BYTES, HOST, MAX_U64, MODEL_PARAMS, MODULES, PINNED_BYTES, TARGETS,
    audit, budget_checks, f32, load_json, placement, remaining,
)
from make_reference import FILES, build


REFERENCE = json.loads((FILES / "fast-reference.json").read_text())
ENTRIES = REFERENCE["tensors"]
GIB = 1 << 30
MODEL = "C:/models/FAST.gguf"
MODULE_DIR = "C:/diagnostic/bin"
UTC = 134000000000000000
LIMITS = {
    "schema": 1, "expected_effective_mode": "none", "hip_runtime_version": 10000000,
    "wall_ms": 900000, "heartbeat_ms": 5000,
    "supervisor_pid": 888, "supervisor_start_100ns": UTC - 20000,
    "start_ram_bytes": 16 * GIB, "end_ram_bytes": 16 * GIB, "ram_floor_bytes": 4 * GIB,
    "commit_floor_bytes": 4 * GIB, "budget_floor_bytes": 4 * GIB, "max_sample_ms": 100,
    "gpu_physical_bound_bytes": 3 * GIB, "gpu_nonlocal_bound_bytes": 0, "pinned_nonlocal_bound_bytes": 0,
}


def fixture_rows(mode="none", split=False):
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
        buft = ("CPU_Mapped" if mode == "mmap" else "CPU") if host else "ROCm0"
        result.append({
            "kind": "tensor", "name": name, "root": name, "type": item["type"],
            "type_id": item["type_id"], "ne": ne.copy(), "nb": nb, "span": size, "root_span": size,
            "root_offset": 0 if host else offset, "view_offset": 0, "allocation": alloc,
            "alignment": 32 if host else 128, "buffer_id": 1 if host else 2,
            "buffer_size": size if host else REFERENCE["device_static_bytes"],
            "range_ok": True, "data_present": True, "root_data_present": True, "base_present": True, "is_view": False, "buffer_name": buft, "buft": buft,
            "usage_weights": True, "usage_id": 1, "host": host, "device": "CPU" if host else buft, "registry": "CPU" if host else "ROCm",
            "roc_default": not host, "cpu_default": host and mode == "none", "cpu_mapped": host and mode == "mmap", "native_ok": True,
            "hip": None if host else {"status": 0, "device_memory": True, "managed": False, "physical_device": 0},
        })
        if not host:
            offset += (alloc + 127) & ~127
    assert offset == REFERENCE["device_static_bytes"]
    result.sort(key=lambda row: (not row["host"], row["root_offset"]))
    if split:
        gpu = [row for row in result if not row["host"]]
        first = len(gpu) // 3
        boundary = gpu[first]["root_offset"]
        for index, row in enumerate(gpu):
            if index < first:
                row["buffer_size"] = boundary
            else:
                row["buffer_id"] = 3
                row["root_offset"] -= boundary
                row["buffer_size"] = offset - boundary
    return result


def sample(phase="pre_arena", label="ROCm0", request=90 * GIB, **extra):
    return {
        "kind": "sample", "phase": phase, "label": label, "request_bytes": request,
        "physical_ok": True, "physical_free": 24 * GIB, "commit_ok": True, "commit": 10 * GIB,
        "commit_limit": 128 * GIB, "hip_status": 0, "hip_device_status": 0, "hip_device": 0, "scope": "driver_process", "detail": None,
        "hip_free": 96 * GIB, "hip_total": 96 * GIB,
        "local_hresult": 0, "local_budget": 96 * GIB, "local_usage": 0, "nonlocal_hresult": 0,
        "nonlocal_budget": 0, "nonlocal_usage": 0, "sample_elapsed_ms": 5,
        "checks": {"lease": True}, **extra,
    }


def stamped_sample(phase, label="", request=0, *, config=LIMITS, **extra):
    row = sample(phase, label, request, **extra)
    checks, charges = budget_checks(row, config)
    return row | charges | {"checks": checks, "allow": all(checks.values())}


def resequence(events):
    result = []
    for seq, row in enumerate(events, 1):
        tick, utc = seq * 20, UTC + seq * 200000
        sample_stamp = ({"sample_start_ticks_ms": tick - 5, "sample_start_utc_100ns": utc - 50000}
                        if row["kind"] == "sample" else {})
        result.append(row | sample_stamp | {"schema": 1, "seq": seq, "ticks_ms": tick, "utc_filetime_100ns": utc})
    return result


def fixture_events(route="async", *, requested_mode=None, split=False):
    mode = "mmap" if route == "mapped" else "none"
    config = LIMITS | {"expected_effective_mode": mode}

    def gate(phase, label="", request=0, **extra):
        if mode == "mmap":
            # Hypothetical memory capacity for this positive fixture only.
            extra.setdefault("physical_free", 128 * GIB)
        return stamped_sample(phase, label, request, config=config, **extra)

    def pair(phase, label, size, pre_detail=None):
        return [gate("pre_" + phase, label, size, detail=pre_detail), gate("post_" + phase, label, size)]

    rows = fixture_rows(mode, split)
    result = [
        {"kind": "limits", "config": config, "process": 999},
        {"kind": "driver_ready", "pid": 999, "process_start_100ns": UTC},
        {"kind": "runtime", "backend_path": MODULE_DIR + "/ggml-hip.dll", "hip_path": MODULE_DIR + "/amdhip64_7.dll",
         "runtime_version": config["hip_runtime_version"], "device": "ROCm0", "arch": "gfx1151:sramecc-:xnack-",
         "hip_integrated": 0 if mode == "mmap" else 1, "mmap_capability": mode == "mmap",
         "hip_ordinal": 0, "adapter_luid_high": 0, "adapter_luid_low": 42, "node_index": 0, "node_mask": 1},
        *[{"kind": "module", "path": MODULE_DIR + "/" + module} for module in MODULES],
        {"kind": "model_params", "model": MODEL, "load_mode": requested_mode or mode, "expected_effective_mode": mode,
         **MODEL_PARAMS},
        gate("before_load", request=REFERENCE["device_static_bytes"]),
        {"kind": "gguf_count", "count": len(ENTRIES)},
    ]
    for name, item in ENTRIES.items():
        result.append({"kind": "gguf_tensor", "name": name, "type": item["type"].upper(),
                       "bytes": item["bytes"], "match": True})
    result.append(gate("before_mappings", detail=mode))
    for row in rows:
        name = row["name"]
        result.append({"kind": "planned_tensor", "name": name, "buft": "CPU" if name == HOST else "ROCm0",
                       "bytes": ENTRIES[name]["bytes"], "match": True})
    result.append(gate("planned_complete"))
    if mode == "mmap":
        result.extend(pair("mmap", "", FILE_BYTES, "prefetch_requested"))
        result.extend(pair("mapping_buffer", "CPU", ENTRIES[HOST]["bytes"]))
    else:
        result.extend(pair("arena", "CPU", ENTRIES[HOST]["bytes"]))
    for row in {row["buffer_id"]: row for row in rows if not row["host"]}.values():
        result.extend(pair("arena", "ROCm0", row["buffer_size"]))
    result.append(gate("before_upload"))
    if route == "async":
        for _ in range(4):
            result.extend(pair("staging", "ROCm_Host", PINNED_BYTES))
    ordered = rows if mode == "mmap" else sorted(rows, key=lambda row: (row["host"], -row["span"]))
    done = staging = 0
    total = sum(item["bytes"] for item in ENTRIES.values())
    for row in ordered:
        name, size = row["name"], row["span"]
        result.append(gate("progress", detail=format(f32(f32(done) / f32(total)), ".9g")))
        path = "host_read" if row["host"] and mode == "none" else route
        result.append(gate("pre_tensor_io", path, size, detail=name))
        if path == "sync" and (staging == 0 or size < staging / 2):
            result.extend(pair("staging", "CPU", size))
            staging = size
        done += size
    result += [gate("progress", detail="1"), gate("after_load_before_visit"), *rows,
               {"kind": "model_freed"}, {"kind": "backend_free"}, gate("after_backend_free"),
               {"kind": "driver_end", "exit_code": 0}]
    return resequence(result)


def replay(events, route="async", requested_mode=None, config=None):
    mode = "mmap" if route == "mapped" else "none"
    return audit(events, REFERENCE, config or LIMITS | {"expected_effective_mode": mode}, MODEL, requested_mode or mode)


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
        result = replay(fixture_events())
        self.assertEqual(result["status"], "PLACEMENT_PASS", result["errors"])
        self.assertEqual(result["gguf_tensor_count"], 1239)
        self.assertEqual(result["planned_tensor_count"], 1239)

    def test_replay_rejects_a_dropped_request(self):
        rows = fixture_events()
        next(row for row in rows if row.get("phase") == "pre_arena")["kind"] = "dropped"
        result = replay(rows)
        self.assertEqual(result["status"], "REJECT")
        self.assertTrue(any("expected sample" in reason for reason in result["errors"]))

    def test_replay_rejects_incomplete_process_and_forged_gate(self):
        rows = fixture_events()
        next(row for row in rows if row.get("phase") == "pre_arena")["local_hresult"] = -1
        result = replay(rows[:-1])
        self.assertEqual(result["status"], "REJECT")
        self.assertTrue(any("replay disagreed" in reason for reason in result["errors"]))
        self.assertTrue(any("expected driver_end" in reason for reason in replay(fixture_events()[:-1])["errors"]))

    def test_duplicate_json_keys(self):
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            load_json('{"status":0,"status":1}')


class ReviewRegressionTests(unittest.TestCase):
    def reject(self, rows, *, route="async", config=None):
        result = replay(resequence(rows), route, config=config)
        self.assertEqual(result["status"], "REJECT", result)

    def test_review_undersized_rocm_arena_despite_recomputed_gate(self):
        rows = fixture_events()
        for row in rows:
            if row.get("phase") in {"pre_arena", "post_arena"} and row["label"] == "ROCm0":
                row.update(stamped_sample(row["phase"], "ROCm0", 1))
        self.reject(rows)

    def test_review_cpu_arena_pair_missing(self):
        rows = [row for row in fixture_events()
                if not (row.get("phase") in {"pre_arena", "post_arena"} and row["label"] == "CPU")]
        self.reject(rows)

    def test_review_missing_driver_ready(self):
        self.reject([row for row in fixture_events() if row["kind"] != "driver_ready"])

    def test_review_hip_sample_device_wrong(self):
        rows = fixture_events()
        for row in rows:
            if row["kind"] == "sample":
                row.update(hip_device=1, hip_device_status=1)
        self.reject(rows)

    def test_async_sync_mmap_and_auto_success(self):
        for route, requested in [("async", None), ("sync", None), ("mapped", None),
                                 ("async", "auto"), ("mapped", "auto")]:
            with self.subTest(route=route, requested=requested):
                result = replay(fixture_events(route, requested_mode=requested), route, requested)
                self.assertEqual(result["status"], "PLACEMENT_PASS", result["errors"])

    def test_valid_split_and_bad_capacity_distribution(self):
        rows = fixture_events(split=True)
        parts = replay(rows)["allocation_parts"]["ROCm0"]
        self.assertEqual(len(parts), 2)
        allocations = replay(rows)
        self.assertEqual([part["buffer_id"] for part in allocations["observed_buffers"]["ROCm0"]], [2, 3])
        self.assertTrue(all(req["post_seq"] == req["pre_seq"] + 1 for req in allocations["allocation_requests"]["ROCm0"]))
        self.assertEqual(sum(parts), REFERENCE["device_static_bytes"])
        gpu = [row for row in rows if row.get("phase") in {"pre_arena", "post_arena"} and row["label"] == "ROCm0"]
        for index, row in enumerate(gpu):
            row.update(stamped_sample(row["phase"], "ROCm0", row["request_bytes"] + (128 if index < 2 else -128)))
        self.reject(rows)

    def test_zero_duplicated_out_of_order_and_wrong_static_request(self):
        for mutation in ("zero", "duplicate", "reverse", "static", "cpu_size"):
            with self.subTest(mutation=mutation):
                rows = fixture_events()
                index = next(i for i, row in enumerate(rows) if row.get("phase") == "pre_arena")
                if mutation == "duplicate":
                    rows[index:index] = copy.deepcopy(rows[index:index + 2])
                elif mutation == "reverse":
                    rows[index:index + 2] = reversed(rows[index:index + 2])
                elif mutation == "static":
                    row = next(row for row in rows if row.get("phase") == "before_load")
                    row.update(stamped_sample("before_load", request=REFERENCE["device_static_bytes"] - 128))
                else:
                    for row in rows[index:index + 2]:
                        row.update(stamped_sample(row["phase"], "CPU", 0 if mutation == "zero" else 128))
                self.reject(rows)

    def test_approval_and_runtime_identity(self):
        changes = [
            ("limits", "config", LIMITS | {"ram_floor_bytes": 1}),
            ("driver_ready", "process_start_100ns", UTC + 1_000_000),
            ("driver_ready", "pid", True),
            ("runtime", "runtime_version", 9000000),
            ("runtime", "hip_ordinal", 1),
            ("runtime", "arch", "gfx0000"),
            ("runtime", "node_mask", 3),
            ("runtime", "adapter_luid_low", 0),
            ("runtime", "mmap_capability", True),
            ("runtime", "hip_path", "D:/wrong/amdhip64_7.dll"),
            ("model_params", "no_host", False),
            ("model_params", "n_gpu_layers", 999.0),
            ("model_params", "load_mode", "auto"),
            ("model_params", "model", "C:/models/other.gguf"),
        ]
        for kind, key, value in changes:
            with self.subTest(kind=kind, key=key):
                rows = fixture_events()
                next(row for row in rows if row["kind"] == kind)[key] = value
                self.reject(rows)

    def test_missing_unknown_duplicate_and_misordered_events(self):
        cases = [
            ("module", "drop"), ("ready", "duplicate"), ("model_freed", "swap"),
            ("planned_tensor", "unknown"), ("gguf_count", "duplicate"),
            ("tensor", "swap"), ("after_backend_free", "drop"),
        ]
        for key, mutation in cases:
            with self.subTest(key=key):
                rows = fixture_events()
                actual = "driver_ready" if key == "ready" else key
                index = next(i for i, row in enumerate(rows) if row["kind"] == actual or row.get("phase") == actual)
                if mutation == "drop":
                    del rows[index]
                elif mutation == "duplicate":
                    rows.insert(index, rows[index].copy())
                elif mutation == "swap":
                    rows[index], rows[index - 1] = rows[index - 1], rows[index]
                else:
                    rows[index]["kind"] = "unknown"
                self.reject(rows)
        rows = fixture_events()
        next(row for row in rows if row.get("phase") == "before_upload")["phase"] = "unknown_phase"
        self.reject(rows)

    def test_staging_and_mapping_pairs_and_progress(self):
        for route, phase, mutation in [
            ("async", "post_staging", "drop"),
            ("async", "pre_staging", "size"),
            ("sync", "post_staging", "size"),
            ("mapped", "post_mmap", "drop"),
            ("mapped", "pre_mapping_buffer", "size"),
            ("async", "progress", "value"),
            ("mapped", "pre_tensor_io", "route"),
        ]:
            with self.subTest(route=route, phase=phase, mutation=mutation):
                rows = fixture_events(route)
                index = next(i for i, row in enumerate(rows) if row.get("phase") == phase)
                if mutation == "drop":
                    del rows[index]
                elif mutation == "size":
                    rows[index]["request_bytes"] += 1
                elif mutation == "value":
                    rows[index]["detail"] = "0.5"
                else:
                    rows[index]["label"] = "sync"
                self.reject(rows, route=route)

    def test_untrusted_sample_timing_and_malformed_inputs(self):
        for key, delta in [
            ("sample_start_ticks_ms", 10), ("sample_start_utc_100ns", 100000),
            ("sample_elapsed_ms", 1), ("utc_filetime_100ns", -500000),
        ]:
            with self.subTest(key=key):
                rows = fixture_events()
                row = next(row for row in rows if row["kind"] == "sample")
                row[key] += delta
                self.assertEqual(replay(rows)["status"], "REJECT")
        for text in ['{"v": NaN}', '{"v": 1', '{"v": 0, "v": 1}']:
            with self.assertRaises(ValueError):
                load_json(text)
        rows = fixture_events()
        del next(row for row in rows if row["kind"] == "sample")["hip_device_status"]
        self.reject(rows)

    def test_full_charge_rejects_at_prior_physical_ram(self):
        config = LIMITS | {"gpu_physical_bound_bytes": MAX_U64}
        row = sample(request=92951820544, physical_free=int(24.97 * GIB))
        checks, charges = budget_checks(row, config)
        self.assertEqual(charges["charge_phys"], 92951820544)
        self.assertFalse(checks["physical"])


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
