"""Offline verification for R11A internal module census (17 DLL-DESIGN mappings + additional tests)."""
import csv
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

WORK = Path(__file__).resolve().parents[1]
CANDIDATE = WORK / "candidate-source"
RULES = WORK.parents[1] / "rules-main"
DLL_DESIGN = RULES / "tools/evox2/experiments/hip-5/r10-qualification/design-investigations/dll-design"
R4_CHECKPOINT = RULES / "tools/evox2/experiments/hip-5/r10-qualification/r4-checkpoint"

sys.path.insert(0, str(CANDIDATE / "live"))
sys.path.insert(0, str(CANDIDATE / "r1"))

import connect
import run_pp as r1
from supervisor import Gate, Identity, PHASES


DLL_FIXTURE = json.loads((WORK / "tests/fixtures/dll.json").read_text(encoding="utf-8"))
BASE_CAPSULE = json.loads((WORK / "tests/fixtures/capsule.OFFLINE-ONLY.json").read_text(encoding="utf-8"))
CURSORS = {"System": 72608, "Application": 47630}
RUNTIME_DIR = PureWindowsPath(r"C:\Fixture\h3n")
RUNTIME_INV = r1.h3n_runtime_inventory(RUNTIME_DIR)
EXTERNAL_SPEC = {
    "msvcp140.dll": {
        "path": r"C:\Fixture\System32\msvcp140.dll",
        "origin": "synthetic-msvc-crt",
        "version": "14.44.35207.0",
        "bytes": 500000,
        "sha256": "1" * 64,
        "role": "crt",
    },
    "vcruntime140.dll": {
        "path": r"C:\Fixture\System32\vcruntime140.dll",
        "origin": "synthetic-msvc-crt",
        "version": "14.44.35207.0",
        "bytes": 120000,
        "sha256": "2" * 64,
        "role": "crt",
    },
    "vcruntime140_1.dll": {
        "path": r"C:\Fixture\System32\vcruntime140_1.dll",
        "origin": "synthetic-msvc-crt",
        "version": "14.44.35207.0",
        "bytes": 50000,
        "sha256": "3" * 64,
        "role": "crt",
    },
    "ucrtbase.dll": {
        "path": r"C:\Fixture\System32\ucrtbase.dll",
        "origin": "synthetic-windows-ucrt-host",
        "version": "10.0.26100.1",
        "bytes": 1100000,
        "sha256": "4" * 64,
        "role": "ucrt-host",
    },
    "libomp140.x86_64.dll": {
        "path": r"C:\Fixture\OpenMP\libomp140.x86_64.dll",
        "origin": "synthetic-openmp",
        "version": "14.44.35207.0",
        "bytes": 350000,
        "sha256": "5" * 64,
        "role": "openmp",
    },
}


def make_capsule(run_id="r11a-test-run"):
    cap = json.loads(json.dumps(BASE_CAPSULE))
    cap["run_id"] = run_id
    cap["executable"] = str(RUNTIME_DIR / "evox2-pp-a0.exe")
    cap["module_evidence_mode"] = r1.INTERNAL_CENSUS_MODE
    cap["module_closure"] = {
        "schema": r1.CLOSURE_SCHEMA,
        "h3n_required": sorted(r1.H3N_ALL),
        "external_required": json.loads(json.dumps(EXTERNAL_SPEC)),
        "optional_delay_imports": [],
    }
    return cap


def make_owned(pid=1024, filetime=134411983495000001, ppid=512):
    return SimpleNamespace(identity=Identity(pid, filetime, ppid))


def complete_module_paths():
    paths = [str(RUNTIME_DIR / "evox2-pp-a0.exe")]
    paths.extend(str(path) for path in RUNTIME_INV.values())
    paths.extend(entry["path"] for entry in EXTERNAL_SPEC.values())
    paths.append(r"C:\Windows\System32\kernel32.dll")
    return paths


def make_census_doc(capsule, owned, **overrides):
    modules = overrides.pop("modules", complete_module_paths())
    doc = {
        "schema": r1.CENSUS_SCHEMA,
        "run_id": capsule["run_id"],
        "process_index": capsule["process_index"],
        "pid": owned.identity.pid,
        "creation_filetime": str(owned.identity.filetime),
        "qpc_frequency_hz": "10000000",
        "validate_qpc": "200",
        "capture_begin_qpc": "220",
        "capture_end_qpc": "240",
        "teardown_qpc": "300",
        "capture_ms": 0.05,
        "enumeration_passes": 2,
        "module_count": len(modules),
        "modules": modules,
    }
    doc.update(overrides)
    return doc


def write_worker_outputs(work_dir, capsule, owned, *, status="PASS"):
    plan_doc = capsule["plan"]
    schedules = plan_doc["schedules"]
    last = schedules[-1]
    run_id = capsule["run_id"]
    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "schedules.json").write_text(
        json.dumps({"schema": "pp-a0-schedules-v1", "run_id": run_id, "schedules": schedules}),
        encoding="utf-8",
    )
    with (work_dir / "ops.csv").open("w", encoding="ascii", newline="") as f:
        w = csv.writer(f)
        w.writerow(r1.pp.OPS_HEADER)
        w.writerow([run_id, capsule["process_index"], 0, "cold", last["step"], 1.25, 1000, 1002,
                    last["valid"], last["used"], last["ids_hash"], last["storage_hash"]])
    total = 2 * 10 * 2560
    failed = status == "FAIL"
    first_mm = {"token": 0, "slot": 0, "row": 0, "expert": last["ordered"][0]} if failed else None
    result = {
        "schema": "pp-a0-result-v1",
        "status": status,
        "run_id": run_id,
        "process_index": capsule["process_index"],
        "pid": owned.identity.pid,
        "creation_filetime": str(owned.identity.filetime),
        "plan": plan_doc["plan"],
        "placement": {
            "device": "ROCm0",
            "buffer": "ROCm0",
            "alignment": 128,
            "arena": plan_doc["plan"]["memory"]["arena"],
            "offsets": [0, 27853056, 27904256, 28109056],
        },
        "weights_hash": capsule["weights_hash"],
        "activation_hash": capsule["activation_hash"],
        "timing": {
            "backend_setup_ms": 1.0,
            "fixture_generation_ms": 1.0,
            "fixture_upload_ms": 1.0,
            "validation_prep_ms": 0.0,
            "readback_ms": 0.5,
            "cpu_reference_ms": 0.5,
            "files_ms": 0.2,
            "main_to_summary_ms": 5.0,
            "validation_replay_ms": None,
        },
        "steady": None,
        "numeric": {
            "step": last["step"],
            "finite_checked": total,
            "nonfinite": 0,
            "sentinel_checked": 0,
            "sentinel_mismatch": 0,
            "compared": total,
            "mismatch": 1 if failed else 0,
            "max_abs": 1.0 if failed else 0.0,
            "max_rel_nonzero_ref": 0.1 if failed else 0.0,
            "rms": 0.01 if failed else 0.0,
            "max_bound_fraction": 2.0 if failed else 0.0,
            "output_hash": "0123456789abcdef",
            "worst_abs_position": {"token": 0, "slot": 0, "row": 0, "expert": last["ordered"][0]},
            "first_mismatch": first_mm,
        },
    }
    (work_dir / "result.json").write_text(json.dumps(result), encoding="utf-8")


def run_internal_case(name, expected, fn):
    try:
        actual, detail = fn()
    except Exception as exc:
        actual, detail = "ERROR", str(exc)
    ok = actual == expected
    return {"name": name, "expected": expected, "actual": actual, "ok": ok, "detail": detail}


def test_17_dll_design_mappings():
    results = []
    for case in DLL_FIXTURE["cases"]:
        cname = case["name"]
        expected = case["design"]

        def exercise(cname=cname, case=case):
            with TemporaryDirectory() as tmp:
                work = Path(tmp) / "r11a-test-run"
                cap = make_capsule()
                owned = make_owned()
                write_worker_outputs(work, cap, owned)
                phase_qpc = {"validate": 200, "backend_teardown": 300}
                if not case.get("teardown_known", True):
                    del phase_qpc["backend_teardown"]

                snaps = case["snapshots"]
                snap = snaps[0]
                if snap is None:
                    # incomplete_capture_at_exit: sidecar missing
                    pass
                elif snap.get("kind") == "missing":
                    # observer_reports_missing equivalent: unrenamed .tmp sidecar
                    (work / r1.CENSUS_TMP_FILENAME).write_text("{}", encoding="utf-8")
                else:
                    paths = complete_module_paths()
                    for omit in snap.get("omit", []):
                        paths = [p for p in paths if PureWindowsPath(p).name.casefold() != omit.casefold()]
                    if wrong := snap.get("wrong_path"):
                        paths = [
                            str(PureWindowsPath(r"C:\Fixture\unapproved") / wrong)
                            if PureWindowsPath(p).name.casefold() == wrong.casefold() else p
                            for p in paths
                        ]
                    overrides = {"modules": paths}
                    if "pid" in snap:
                        overrides["pid"] = snap["pid"]
                    if "filetime" in snap:
                        overrides["creation_filetime"] = snap["filetime"]
                    if "capture" in snap:
                        overrides["capture_begin_qpc"] = str(snap["capture"])
                    if "end" in snap:
                        overrides["capture_end_qpc"] = str(snap["end"])
                    doc = make_census_doc(cap, owned, **overrides)
                    (work / r1.CENSUS_FILENAME).write_text(json.dumps(doc), encoding="utf-8")

                passed, detail = r1.audit_worker_detailed(cap, work, owned, None, phase_qpc=phase_qpc)
                return ("ACCEPT" if passed else "HOLD"), detail.get("error")

        results.append(run_internal_case(f"dll17:{cname}", expected, exercise))
    return results


def test_additional_cases():
    results = []

    def check_audit(name, expected, mutate_fn):
        def run():
            with TemporaryDirectory() as tmp:
                work = Path(tmp) / "r11a-test-run"
                cap = make_capsule()
                owned = make_owned()
                write_worker_outputs(work, cap, owned)
                phase_qpc = {"validate": 200, "backend_teardown": 300}
                doc = make_census_doc(cap, owned)
                raw_text = mutate_fn(work, cap, owned, phase_qpc, doc)
                if raw_text is not None:
                    (work / r1.CENSUS_FILENAME).write_text(raw_text, encoding="utf-8")
                elif not (work / r1.CENSUS_FILENAME).exists():
                    (work / r1.CENSUS_FILENAME).write_text(json.dumps(doc), encoding="utf-8")
                passed, detail = r1.audit_worker_detailed(cap, work, owned, None, phase_qpc=phase_qpc)
                return ("ACCEPT" if passed else "HOLD"), detail
        results.append(run_internal_case(name, expected, run))

    check_audit("extra:run_id_mismatch", "HOLD", lambda w, c, o, q, d: d.update(run_id="other-run") or None)
    check_audit("extra:process_index_mismatch", "HOLD", lambda w, c, o, q, d: d.update(process_index=2) or None)
    check_audit("extra:corrupt_json", "HOLD", lambda w, c, o, q, d: "{not valid json")
    check_audit("extra:duplicate_json_key", "HOLD",
                lambda w, c, o, q, d: json.dumps(d)[:-1] + ',"pid":1024}')
    check_audit("extra:unknown_json_field", "HOLD", lambda w, c, o, q, d: d.update(extra_key=1) or None)
    check_audit("extra:oversized_sidecar_256kib", "HOLD",
                lambda w, c, o, q, d: " " * (r1.CENSUS_MAX_BYTES + 1))
    check_audit("extra:module_count_exceeds_512", "HOLD",
                lambda w, c, o, q, d: d.update(
                    modules=d["modules"] + [f"C:\\Extra\\m{i}.dll" for i in range(513)],
                    module_count=len(d["modules"]) + 513,
                ) or None)
    check_audit("extra:path_length_exceeds_32768", "HOLD",
                lambda w, c, o, q, d: d.update(
                    modules=d["modules"] + ["C:\\" + "a" * 32768 + ".dll"],
                    module_count=len(d["modules"]) + 1,
                ) or None)
    check_audit("extra:qpc_frequency_zero", "HOLD", lambda w, c, o, q, d: d.update(qpc_frequency_hz="0") or None)
    check_audit("extra:qpc_integer_type_rejected", "HOLD", lambda w, c, o, q, d: d.update(validate_qpc=200) or None)

    # Large uint64 > 2^53 precision test
    def large_uint64(w, c, o, q, d):
        q["validate"] = 90071992547409931
        q["backend_teardown"] = 90071992547409939
        d.update(
            validate_qpc="90071992547409931",
            capture_begin_qpc="90071992547409933",
            capture_end_qpc="90071992547409935",
            teardown_qpc="90071992547409939",
        )
        return None
    check_audit("extra:uint64_precision_above_2pow53", "ACCEPT", large_uint64)

    check_audit("extra:validate_qpc_marker_mismatch", "HOLD", lambda w, c, o, q, d: q.update(validate=201) or None)
    check_audit("extra:teardown_qpc_marker_mismatch", "HOLD",
                lambda w, c, o, q, d: q.update(backend_teardown=301) or None)
    check_audit("extra:enumeration_passes_not_two", "HOLD",
                lambda w, c, o, q, d: d.update(enumeration_passes=1) or None)
    check_audit("extra:api_set_name_rejected_in_snapshot", "HOLD",
                lambda w, c, o, q, d: d.update(
                    modules=d["modules"] + [r"C:\Windows\System32\api-ms-win-crt-runtime-l1-1-0.dll"],
                    module_count=len(d["modules"]) + 1,
                ) or None)
    check_audit("extra:duplicate_basename_different_path", "HOLD",
                lambda w, c, o, q, d: d.update(
                    modules=d["modules"] + [r"C:\Shadow\kernel32.dll"],
                    module_count=len(d["modules"]) + 1,
                ) or None)
    check_audit("extra:device_alias_prefix_rejected", "HOLD",
                lambda w, c, o, q, d: d.update(
                    modules=d["modules"] + [r"\\?\C:\Windows\System32\ntdll.dll"],
                    module_count=len(d["modules"]) + 1,
                ) or None)

    # API-set rejected in closure spec itself
    def test_api_set_in_spec():
        spec = make_capsule()["module_closure"]
        spec["external_required"]["api-ms-win-crt-runtime-l1-1-0.dll"] = {
            "path": r"C:\Windows\System32\api-ms-win-crt-runtime-l1-1-0.dll",
            "origin": "invalid", "version": "1.0", "bytes": 100, "sha256": "a" * 64, "role": "ucrt-host",
        }
        try:
            r1.validate_closure_spec(spec, RUNTIME_INV)
            return "ACCEPT", None
        except ValueError as err:
            return "HOLD", str(err)
    results.append(run_internal_case("extra:api_set_rejected_in_closure_spec", "HOLD", test_api_set_in_spec))

    # TOCTOU: symlink rejected & file replacement detected by PinnedFileGuard
    def test_toctou_symlink():
        with TemporaryDirectory() as tmp:
            t = Path(tmp)
            real = t / "real.dll"
            real.write_bytes(b"real-dll-content")
            link = t / "link.dll"
            link.symlink_to(real)
            guard = r1.PinnedFileGuard()
            try:
                guard.pin(link, len(b"real-dll-content"), hashlib.sha256(b"real-dll-content").hexdigest())
                return "ACCEPT", None
            except ValueError as err:
                return "HOLD", str(err)
            finally:
                guard.close()
    results.append(run_internal_case("extra:toctou_symlink_reparse_rejected", "HOLD", test_toctou_symlink))

    def test_toctou_replacement():
        with TemporaryDirectory() as tmp:
            t = Path(tmp)
            target = t / "pinned.dll"
            payload = b"approved-dll-bytes"
            target.write_bytes(payload)
            guard = r1.PinnedFileGuard()
            try:
                guard.pin(target, len(payload), hashlib.sha256(payload).hexdigest())
                # Atomic replacement with a new inode of identical size
                repl = t / "replacement.dll"
                repl.write_bytes(b"replaced-dll-bytes")
                os.replace(repl, target)
                try:
                    guard.verify_unchanged()
                    return "ACCEPT", None
                except ValueError as err:
                    return "HOLD", str(err)
            finally:
                guard.close()
    results.append(run_internal_case("extra:toctou_file_replacement_detected", "HOLD", test_toctou_replacement))

    # Numeric FAIL preserves verified census and sets failure_class = numeric_fail
    def test_numeric_fail_preserves_census():
        with TemporaryDirectory() as tmp:
            work = Path(tmp) / "r11a-test-run"
            cap = make_capsule()
            owned = make_owned()
            write_worker_outputs(work, cap, owned, status="FAIL")
            phase_qpc = {"validate": 200, "backend_teardown": 300}
            doc = make_census_doc(cap, owned)
            (work / r1.CENSUS_FILENAME).write_text(json.dumps(doc), encoding="utf-8")
            passed, detail = r1.audit_worker_detailed(cap, work, owned, None, phase_qpc=phase_qpc)
            ok = (not passed and detail["failure_class"] == "numeric_fail"
                  and detail["census"] is not None and detail["census"]["verified"] is True)
            return ("PASS" if ok else "FAIL"), detail
    results.append(run_internal_case("extra:numeric_fail_preserves_census", "PASS", test_numeric_fail_preserves_census))

    # worker_output parses QPC markers and keeps supervisor.py phase machine intact
    def test_worker_output_qpc():
        cap = make_capsule()
        owned = make_owned()
        events = []
        gate = Gate(cap["plan"]["plan"]["memory"], cap["binding"], CURSORS, owned.identity.ppid, 60000,
                    lambda e, **f: events.append((e, f)))
        gate.state = "running"
        gate.bind(owned.identity, 100)
        phase_qpc = {}
        r1.worker_output(gate, f"PP-A0 start run_id={cap['run_id']} process_index=1 pid=1024 "
                         f"creation_filetime={owned.identity.filetime} utc_ms=1000", cap, 100, phase_qpc,
                         lambda e, **f: events.append((e, f)))
        for ph in PHASES:
            suffix = " qpc=200" if ph == "validate" else " qpc=300" if ph == "backend_teardown" else ""
            r1.worker_output(gate, f"PP-A0 phase={ph} utc_ms=1001{suffix}", cap, 101, phase_qpc,
                             lambda e, **f: events.append((e, f)))
        r1.worker_output(gate, "PP-A0 phase=complete utc_ms=1002", cap, 102, phase_qpc,
                         lambda e, **f: events.append((e, f)))
        ok = phase_qpc == {"validate": 200, "backend_teardown": 300} and gate.terminal == "complete"
        return ("PASS" if ok else "FAIL"), phase_qpc
    results.append(run_internal_case("extra:worker_output_qpc_markers", "PASS", test_worker_output_qpc))

    # Internal mode rejects external image_evidence in apply_frame and drive_loop
    def test_reject_image_evidence_in_internal():
        context = {"module_evidence_mode": r1.INTERNAL_CENSUS_MODE}
        try:
            r1.apply_frame(None, {"kind": "image_evidence"}, 100, context)
            return "ACCEPT", "apply_frame accepted image_evidence"
        except ValueError:
            pass
        # Also test connect.drive_loop rejecting image_evidence in internal mode
        owner = SimpleNamespace(
            process=SimpleNamespace(poll=lambda: None),
            healthy=lambda: None,
            send=lambda f: None,
            close_input=lambda: None,
        )
        journal_batches = iter([[{"event": "reserved"}], []])
        sources = SimpleNamespace(
            poll=lambda link, now: [{"kind": "image_evidence"}],
            schedule_presence=lambda now: None,
        )
        link = connect.Connection(CURSORS, modules_required=False, module_evidence_mode=r1.INTERNAL_CENSUS_MODE)
        with patch.object(connect.r1, "tick", return_value=100), patch.object(connect.time, "sleep"):
            _, reason = connect.drive_loop(
                owner, sources, WORK, link,
                SimpleNamespace(read=lambda: next(journal_batches, [])),
                SimpleNamespace(read=lambda: []),
                200, False, None, None, None,
            )
        return ("HOLD" if reason and "forbidden" in reason else "ACCEPT"), reason
    results.append(run_internal_case("extra:internal_rejects_external_image_evidence", "HOLD",
                                     test_reject_image_evidence_in_internal))

    # Connection rejects PASS if outcome.json lacks internal_census_verified=True, preserving locks
    def test_connection_requires_internal_census_verified():
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            cap = make_capsule("r11a-conn-unverified")
            admission = root / "pp-a0-admission.lock"
            conn_lock = root / r1.CONNECTION_LOCK
            sources = SimpleNamespace(
                start=lambda: None,
                close=lambda: [{"name": "gpu-host", "released": True, "exit": 0, "shutdown_audit_ok": True}],
            )

            def start_sup(log, token):
                with patch.object(r1.os, "getppid", return_value=r1.os.getpid()):
                    d = r1.reserve(root, cap["run_id"], token)
                # Simulate an outcome that says pass WITHOUT internal_census_verified
                r1.exclusive_json(d / "outcome.json", {
                    "state": "pass", "process_released": True,
                    "module_evidence_mode": r1.INTERNAL_CENSUS_MODE,
                    "internal_census_verified": False,
                    "census_sha256": None,
                })
                return SimpleNamespace(close_input=lambda: None, join=lambda t: 0,
                                       stdout_error=None, stderr=SimpleNamespace(error=None))

            with patch.object(connect, "drive", return_value=(SimpleNamespace(done=True, stop_handle=None), None)):
                res = connect.run_connection(root, cap, lambda log: sources, start_sup)
            ok = res["state"] == "hold" and conn_lock.exists() and admission.exists()
            return ("HOLD" if ok else "ACCEPT"), res["reason"]
    results.append(run_internal_case("extra:connection_blocks_pass_without_internal_census", "HOLD",
                                     test_connection_requires_internal_census_verified))

    # Connection passes only when internal_census_verified=True + valid sha256 + clean observers
    def test_connection_passes_with_verified_internal_census():
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            cap = make_capsule("r11a-conn-verified")
            admission = root / "pp-a0-admission.lock"
            conn_lock = root / r1.CONNECTION_LOCK
            sources = SimpleNamespace(
                start=lambda: None,
                close=lambda: [{"name": "gpu-host", "released": True, "exit": 0, "shutdown_audit_ok": True}],
            )

            def start_sup(log, token):
                with patch.object(r1.os, "getppid", return_value=r1.os.getpid()):
                    d = r1.reserve(root, cap["run_id"], token)
                r1.exclusive_json(d / "outcome.json", {
                    "state": "pass", "process_released": True,
                    "module_evidence_mode": r1.INTERNAL_CENSUS_MODE,
                    "audit_failure_class": None,
                    "internal_census_verified": True,
                    "census_sha256": "a" * 64,
                })
                admission.unlink()
                return SimpleNamespace(close_input=lambda: None, join=lambda t: 0,
                                       stdout_error=None, stderr=SimpleNamespace(error=None))

            with patch.object(connect, "drive", return_value=(SimpleNamespace(done=True, stop_handle=None), None)):
                res = connect.run_connection(root, cap, lambda log: sources, start_sup)
            ok = res["state"] == "pass" and not conn_lock.exists() and not admission.exists()
            return ("ACCEPT" if ok else "HOLD"), res["reason"]
    results.append(run_internal_case("extra:connection_accepts_verified_internal_census", "ACCEPT",
                                     test_connection_passes_with_verified_internal_census))

    # Internal mode in WindowsSources.poll skips external modules observer and rejects if present
    def test_internal_poll_skips_modules():
        obs = SimpleNamespace(healthy=lambda: None, response=lambda now, t: None, pending=None)
        sources = connect.WindowsSources.__new__(connect.WindowsSources)
        sources.mode = r1.INTERNAL_CENSUS_MODE
        sources.active = {"presence": obs, "gpu-host": obs}
        sources.host_data = None
        sources.probe_data = None
        sources.due = {"gpu": 9999, "events": 9999}
        link = connect.Connection(CURSORS, modules_required=False, module_evidence_mode=r1.INTERNAL_CENSUS_MODE)
        frames = list(sources.poll(link, 100))
        if frames:
            return "FAIL", f"unexpected frames: {frames}"
        # Now inject forbidden modules observer in internal mode
        sources.active["modules"] = obs
        try:
            list(sources.poll(link, 100))
            return "FAIL", "allowed modules observer in internal mode"
        except ValueError as err:
            return "PASS", str(err)
    results.append(run_internal_case("extra:internal_poll_skips_and_forbids_modules_observer", "PASS",
                                     test_internal_poll_skips_modules))

    return results


def main():
    all_results = test_17_dll_design_mappings() + test_additional_cases()
    for row in all_results:
        print(json.dumps(row, sort_keys=True, ensure_ascii=False))
    failed = [r["name"] for r in all_results if not r["ok"]]
    summary = {"total": len(all_results), "passed": len(all_results) - len(failed), "failed": failed}
    print(json.dumps(summary, ensure_ascii=False))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
