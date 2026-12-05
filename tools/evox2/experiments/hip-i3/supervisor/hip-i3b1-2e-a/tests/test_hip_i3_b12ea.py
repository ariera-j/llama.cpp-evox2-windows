from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch

from audit_hip_i3_c3 import audit_model_driver, replay_ledger
from hip_i3_contract import ARENA, FULL, GIB, parse
from hip_i3_c3_contract import (ADLX, ADLX_SHA, DEADLINES, LIMITED_SETTINGS, MODEL, MODEL_BIN, MODEL_BINDING,
    MODEL_CONTRACT, MODEL_DLLS, MODEL_EXE, MODEL_FILE, MODEL_LIMITS, MODEL_MTIME_FT, MODEL_QUAL, MODEL_REF,
    MODEL_REF_SHA, MODEL_SHA, MODEL_SIZE, OLD_MODEL_EXE_SHA, RO_PROBE_SHA, ROOT, SOURCE, capsule, fixed_paths)
from hip_i3_supervisor import Gate, await_model_arena, check_model_pin, model_argv, model_capacity, model_qualification
from model_load_audit import audit, budget_checks, validate_config
from test_hip_i3_c3 import CHILD, ID

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"


def experiment():
    binding_raw = (EVIDENCE / "adapter-binding.json").read_bytes()
    binding = parse(binding_raw)
    qual = {"boot_filetime": binding["boot_filetime"], "probe_sha256": RO_PROBE_SHA, "probe_exit": 0,
            "hip_pins": {n: MODEL_DLLS[n] for n in ("amdhip64_7.dll", "amd_comgr.dll", "rocm_kpack.dll")},
            "phase1": parse((EVIDENCE / "ro_gpu_qual_probe_r2.stdout.json").read_bytes())}
    qual_raw = json.dumps(qual).encode()
    hardware = {k: binding[k] for k in ("gpu_index", "gpu_name", "adapter_luid", "pci_instance", "adlx_sha256")}
    hardware["binding_sha256"] = sha256(binding_raw).hexdigest()
    gpu = LIMITED_SETTINGS["gpu_binding"]
    pins = {str(p): "1" * 64 for p in fixed_paths(MODEL)}
    pins.update({str(MODEL_BINDING): hardware["binding_sha256"], str(ADLX): ADLX_SHA,
                 str(MODEL_QUAL): sha256(qual_raw).hexdigest(), str(MODEL_REF): MODEL_REF_SHA,
                 str(MODEL_FILE): MODEL_SHA})
    pins.update({str(MODEL_BIN / dll): digest for dll, digest in MODEL_DLLS.items()})
    pins.update({str(MODEL_BIN / f"rocblas/library/file{i}.co"): "2" * 64 for i in range(150)})
    limits = MODEL_LIMITS | {"memory_contract": MODEL_CONTRACT, "gpu_binding": gpu}
    approved = dict(schema=5, scope="model-load-experiment", profile=MODEL, run_id=ID, runs=1,
        expires_utc=1796390342, source=SOURCE | {"c3e": "9789d94975fea9dc849b97366a1d8f1004d13a95"},
        pins=pins, limits=limits, deadlines=DEADLINES, hardware=hardware, fault="none",
        experiment=dict(approved=True, operator_present=True, review_ref="offline example",
                        operator_ref="offline example", physical_upper_bound_bytes=None,
                        runtime_upper_bound_bytes=None, shards=[str(MODEL_FILE)]))
    return approved, binding_raw, qual_raw


class ModelContractTests(TestCase):
    def test_fixed_scope_and_acknowledgement(self):
        approved, *_ = experiment()
        self.assertIs(capsule(approved, MODEL, ID), approved)
        for key, value in (("approved", False), ("operator_present", False), ("review_ref", ""),
                           ("physical_upper_bound_bytes", 0), ("runtime_upper_bound_bytes", 1),
                           ("shards", [str(MODEL_FILE), "C:\\model-00002-of-00002.gguf"])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                capsule(approved | {"experiment": approved["experiment"] | {key: value}}, MODEL, ID)
        for invalid in ({"runs": 2}, {"expires_utc": 0}, {"scope": "c3-non-model"},
                        {"limits": approved["limits"] | {"gpu_physical_bound_bytes": 0}}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                capsule(approved | invalid, MODEL, ID)
        with self.assertRaises(ValueError):
            capsule(approved, MODEL, ID, offline=True)

    def test_pins_require_exact_runtime_model_and_rocblas_inventory(self):
        approved, *_ = experiment()
        for path, digest in ((MODEL_EXE, OLD_MODEL_EXE_SHA), (MODEL_FILE, "0" * 64),
                             (MODEL_BIN / "amdhip64_7.dll", "0" * 64), (MODEL_BINDING, "0" * 64)):
            with self.subTest(path=path), self.assertRaises(ValueError):
                capsule(approved | {"pins": approved["pins"] | {str(path): digest}}, MODEL, ID)
        pins = dict(approved["pins"])
        del pins[str(MODEL_BIN / "rocblas/library/file0.co")]
        with self.assertRaisesRegex(ValueError, "150"):
            capsule(approved | {"pins": pins}, MODEL, ID)
        with self.assertRaisesRegex(ValueError, "model pin"):
            check_model_pin({"path": str(MODEL_FILE), "size": MODEL_SIZE - 1,
                             "mtime_filetime": MODEL_MTIME_FT, "sha256": MODEL_SHA})

    def test_binding_boot_and_current_budget(self):
        approved, binding, qual = experiment()
        boot = parse(qual)["boot_filetime"]
        self.assertEqual(model_qualification(approved, binding, boot, qual)["node_count"], 1)
        with self.assertRaisesRegex(ValueError, "stale"):
            model_qualification(approved, binding, boot + 1, qual)
        with self.assertRaisesRegex(ValueError, "SHA"):
            model_qualification(approved, binding + b" ", boot, qual)
        bad = parse(qual)
        bad["phase1"]["dxgi"]["local_after"]["budget"] = ARENA
        raw = json.dumps(bad).encode()
        approved["pins"][str(MODEL_QUAL)] = sha256(raw).hexdigest()
        with self.assertRaisesRegex(ValueError, "insufficient"):
            model_qualification(approved, binding, boot, raw)

    def test_capacity_and_fixed_argv(self):
        approved, *_ = experiment()
        check = {"available": 16 * GIB, "limit": 128 * GIB, "commit": 8 * GIB}
        model_capacity(check)
        for bad in ({"available": 16 * GIB - 1}, {"commit": check["limit"] - ARENA - 4 * GIB}):
            with self.assertRaisesRegex(ValueError, "full commit"):
                model_capacity(check | bad)
        argv = model_argv(approved, ROOT / ID)
        self.assertEqual(argv[:2], [str(MODEL_EXE), str(MODEL_FILE)])
        self.assertEqual(argv[-2], "none")
        with self.assertRaisesRegex(ValueError, "output"):
            model_argv(approved, ROOT / "other")

    def test_deferred_pid_deadline_does_not_change_strict_gate(self):
        approved, *_ = experiment()
        gate = Gate(approved, lambda *_args, **_kwargs: None)
        gate.phase, gate.lease, gate.wall, gate.started, gate.beat = "running", 20000, 20000, 1000, 10000
        gate.samples = dict.fromkeys(gate.running_required - {"pid"}, 10000)
        self.assertIsNone(gate.violation(10000))
        gate.alloc_tick = 5500
        self.assertEqual(gate.violation(10000), "PID GPU qualification deadline")
        gate.alloc_tick = 9900
        self.assertIsNone(gate.violation(10000))
        self.assertEqual(gate.violation(10000, disconnect=True), "upstream disconnected")
        gate.wall = 10000
        self.assertEqual(gate.violation(10000), "wall timeout")
        gate.stop(10000, "wall timeout", lambda _: None)
        signals = []
        with self.assertRaises(ValueError):
            gate.heartbeat(10001, signals.append)
        self.assertEqual(signals, [])


    def test_model_ledger_requires_arena_binding_and_one_child(self):
        approved, *_ = experiment()
        rows = [parse(line) for line in (EVIDENCE / "b12db-supervisor.jsonl").read_bytes().splitlines()]
        activation = next(r for r in rows if r["kind"] == "supervisor")
        approved["run_id"] = activation["run_id"]
        activation.update(scope=approved["scope"], profile=MODEL)
        spawn = next(r for r in rows if r["kind"] == "spawn_requested")
        spawn["wall_deadline_ms"] = spawn["ticks_ms"] + approved["limits"]["wall_ms"]
        spawn["ready_deadline_ms"] = spawn["ticks_ms"] + approved["deadlines"]["ready_ms"]
        pid = next(r for r in rows if r.get("role") == "pid" and r["kind"] == "process_requested")
        edge = {"kind": "model_arena", "ticks_ms": pid["ticks_ms"], "driver_seq": 1,
                "capture_ms": pid["ticks_ms"] - 1, "received_ms": pid["ticks_ms"], "row_sha256": "1" * 64}
        session = next(r["session"] for r in rows if r["kind"] == "named_events")
        digest = activation["approval_sha256"]

        def replay(log):
            return replay_ledger([r | {"seq": seq} for seq, r in enumerate(log, 1)], approved, digest, session)

        with self.assertRaisesRegex(ValueError, "unapproved PID monitor"):
            replay(rows)
        rows.insert(rows.index(pid), edge)
        self.assertEqual(replay(rows)["model_arena"]["driver_seq"], 1)
        child_req = next(r for r in rows if r.get("role") == "child" and r["kind"] == "process_requested")
        rows.insert(rows.index(child_req) + 1, dict(child_req))
        with self.assertRaisesRegex(ValueError, "repeated process request"):
            replay(rows)


class ModelAuditTests(TestCase):
    def test_experiment_and_strict_accounting_diverge_only_for_named_categories(self):
        from test_hip_i3b1 import stamped_sample
        approved, *_ = experiment()
        config = approved["limits"]
        base = stamped_sample("pre_arena", "ROCm0", ARENA, physical_free=25 * GIB,
                              nonlocal_budget=0, nonlocal_usage=0)
        checks, charge = budget_checks(base, config)
        self.assertTrue(all(checks.values()), checks)
        self.assertEqual(charge, {"charge_phys": None, "charge_nonlocal": None,
                                  "charge_commit": ARENA, "charge_local": ARENA})
        strict = dict(config)
        del strict["memory_contract"]
        checks, charge = budget_checks(base, strict)
        self.assertFalse(checks["physical"] or checks["nonlocal"])
        self.assertEqual(charge["charge_phys"], ARENA)
        for key, changes in (("physical", {"physical_free": 16 * GIB - 1}),
                             ("commit", {"commit_limit": ARENA + 4 * GIB + base["commit"]}),
                             ("local", {"local_budget": ARENA}), ("hip", {"hip_free": ARENA}),
                             ("nonlocal", {"nonlocal_usage": 1}), ("nonlocal", {"nonlocal_hresult": -1}),
                             ("request", {"request_bytes": ARENA - 128}), ("request", {"label": "ROCm_Host"})):
            with self.subTest(key=key, changes=changes):
                self.assertFalse(budget_checks(base | changes, config)[0][key])
        pin = base | {"phase": "pre_staging", "label": "ROCm_Host", "request_bytes": 1 << 20}
        checks, charge = budget_checks(pin, config)
        self.assertTrue(all(checks.values()))
        self.assertEqual((charge["charge_phys"], charge["charge_commit"], charge["charge_nonlocal"]),
                         (1 << 20, 1 << 20, None))
        self.assertFalse(budget_checks(pin | {"physical_free": 4 * GIB + (1 << 20)}, config)[0]["physical"])
        self.assertFalse(budget_checks(pin | {"label": "CPU", "phase": "pre_mmap"}, config)[0]["request"])

    def test_full_placement_replay_and_raw_arena_attachment(self):
        from test_hip_i3b1_2 import make_b1_2_fixture
        from test_hip_i3b1 import REFERENCE
        approved, binding, qual = experiment()
        rows, base = make_b1_2_fixture(binding=approved["limits"]["gpu_binding"])
        config = base | approved["limits"]
        validate_config(config)
        with self.assertRaises(ValueError):
            validate_config(config | {"pinned_nonlocal_bound_bytes": 0})
        rows[0]["config"] = config
        rows[2].update(runtime_version=config["hip_runtime_version"], dedicated_video_memory=102895403008,
                       backend_path=str(MODEL_BIN / "ggml-hip.dll"), hip_path=str(MODEL_BIN / "amdhip64_7.dll"))
        for row in rows:
            if row["kind"] == "module":
                row["path"] = str(MODEL_BIN / row["path"].rsplit("/", 1)[-1])
            elif row["kind"] == "model_params":
                row["model"] = str(MODEL_FILE)
            elif row["kind"] == "sample":
                row["nonlocal_budget"] = row["nonlocal_usage"] = 0
                checks, charges = budget_checks(row, config)
                row.update(checks=checks, allow=all(checks.values()), **charges)
        result = audit(rows, REFERENCE, config, str(MODEL_FILE), "none")
        self.assertEqual(result["status"], "PLACEMENT_PASS", result)
        self.assertEqual(sorted(result["target_matches"].values()), [16, 50])
        changed = deepcopy(rows)
        next(r for r in changed if r.get("phase") == "pre_arena" and r["label"] == "ROCm0")["charge_phys"] = 0
        self.assertEqual(audit(changed, REFERENCE, config, str(MODEL_FILE), "none")["status"], "REJECT")
        arena = next(r for r in rows if r.get("phase") == "post_arena" and r["label"] == "ROCm0")
        raw = [json.dumps(r).encode() + b"\n" for r in rows]
        capture = arena["ticks_ms"]
        pid = rows[1]
        scope = {"child": [pid["pid"], pid["process_start_100ns"]],
                 "start_ms": rows[2]["ticks_ms"],
                 "spawn_ms": rows[0]["ticks_ms"], "ready_ms": pid["ticks_ms"],
                 "actual_exit": 0, "exit_ms": rows[-1]["ticks_ms"] + 1,
                 "lease_deadline_ms": rows[-1]["ticks_ms"] + 2, "wall_deadline_ms": rows[-1]["ticks_ms"] + 3,
                 "model_arena": {"driver_seq": arena["seq"], "capture_ms": capture, "ticks_ms": capture + 1,
                                 "row_sha256": sha256(raw[arena["seq"] - 1]).hexdigest()},
                 "process_requests": {"child": {"argv": model_argv(approved, ROOT / ID)},
                                      "pid": {"ticks_ms": capture + 2}},
                 "refs": {("pid", 1): {"capture_ms": capture + 3, "capture_hi_ms": capture + 4}}}
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "driver.jsonl").write_bytes(b"".join(raw))
            (directory / "adapter-binding.json").write_bytes(binding)
            (directory / MODEL_QUAL.name).write_bytes(qual)
            (directory / "model-pin.json").write_text(json.dumps({
                "path": str(MODEL_FILE), "size": MODEL_SIZE, "mtime_filetime": MODEL_MTIME_FT, "sha256": MODEL_SHA}))
            observed, _ = await_model_arena(directory / "driver.jsonl", Event())
            self.assertEqual(observed, arena)
            pre = {"boot_filetime": parse(qual)["boot_filetime"]}
            with patch("audit_hip_i3_c3.audit_windows", return_value=(pre, {})):
                self.assertEqual(audit_model_driver(directory, approved, scope, config)["status"], "PLACEMENT_PASS")
                with self.assertRaisesRegex(ValueError, "during model residency"):
                    audit_model_driver(directory, approved, scope | {"refs": {}}, config)
                scope["process_requests"]["child"]["argv"][1] = "C:\\wrong.gguf"
                with self.assertRaisesRegex(ValueError, "unapproved model argv"):
                    audit_model_driver(directory, approved, scope, config)
