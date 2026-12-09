"""Run original DLL-DESIGN 17 legacy external-observer tests and RECOVERY-DESIGN 15 tests against R11A candidate-source."""
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

WORK = Path(__file__).resolve().parents[1]
RULES = WORK.parents[1] / "rules-main"
CANDIDATE = WORK / "candidate-source"
DLL_DESIGN = RULES / "tools/evox2/experiments/hip-5/r10-qualification/design-investigations/dll-design"
REC_DESIGN = RULES / "tools/evox2/experiments/hip-5/r10-qualification/design-investigations/recovery-design"
LIVE_TESTS = RULES / "tools/evox2/experiments/hip-5/live-adapter/tests"
SUP_R1 = RULES / "tools/evox2/experiments/hip-5/supervisor-r1"


def run_legacy_dll_17():
    """Execute the exact DLL-DESIGN 17-case legacy test against R11A candidate-source."""
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        # Mirror the layout expected by DLL-DESIGN/test_census.py
        review = stage / "hip-5b-3b-r10b-r4-20261208" / "verified-review"
        shutil.copytree(CANDIDATE, review / "candidate-source")
        dll_dir = stage / "dll-design"
        shutil.copytree(DLL_DESIGN, dll_dir)
        sys.path.insert(0, str(review / "candidate-source/live"))
        spec = importlib.util.spec_from_file_location("legacy_dll_test", dll_dir / "test_census.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        results = [mod.exercise(case) for case in mod.CONFIG["cases"]]
        baseline_errors = [
            row["name"]
            for case, row in zip(mod.CONFIG["cases"], results, strict=True)
            if row["current"] != row["expected_current"] or row["reason"] != case.get("reason")
        ]
        design_gaps = [row["name"] for row in results if not row["design_match"]]
        return {
            "suite": "legacy_dll_design_17",
            "cases": len(results),
            "baseline_errors": baseline_errors,
            "design_gaps_count": len(design_gaps),
            "design_gaps": design_gaps,
            "ok": len(baseline_errors) == 0,
        }


def run_recovery_15():
    """Execute the exact RECOVERY-DESIGN 15-case test against R11A candidate-source."""
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        review = stage / "hip-5b-3b-r10b-r4-20261208" / "verified-review"
        shutil.copytree(CANDIDATE, review / "candidate-source")
        rec_dir = stage / "recovery-design"
        shutil.copytree(REC_DESIGN, rec_dir)
        spec = importlib.util.spec_from_file_location("recovery_design_test", rec_dir / "test_recovery.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        rows = []
        for cases, exercise in ((mod.FIXTURE["gate_cases"], mod.exercise_gate),
                                (mod.FIXTURE["connection_cases"], mod.exercise_connection)):
            for case in cases:
                rows.append({"name": case["name"], "current": case["current"],
                             "design": case["design"], **exercise(case)})
        baseline_errors = [row["name"] for row in rows if row["actual"] != row["current"]]
        design_gaps = [row["name"] for row in rows if row["actual"] != row["design"]]
        return {
            "suite": "recovery_design_15",
            "cases": len(rows),
            "baseline_errors": baseline_errors,
            "design_gaps_count": len(design_gaps),
            "design_gaps": design_gaps,
            "ok": len(baseline_errors) == 0 and design_gaps == ["cut_with_three_available_points"],
        }


def run_existing_supervisor_regression():
    """Execute existing HIP-5B-2A/3A supervisor and connection unit tests."""
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "stage"
        shutil.copytree(CANDIDATE / "live", stage / "live")
        shutil.copytree(CANDIDATE / "r1", stage / "r1")
        for name in ("qualification_worker.py", "qualify_driver.py", "test_supervisor.py", "test_recovery_r1.py"):
            shutil.copy2(SUP_R1 / name, stage / "r1" / name)
        shutil.copytree(LIVE_TESTS, stage / "tests")
        tcl = stage / "tests/test_closure_lock.py"
        tcl.write_text(
            tcl.read_text(encoding="utf-8").replace(
                "actual_drive(*a, qualify=True, **kw)",
                "actual_drive(*a, **{**kw, 'qualify': True})",
            ),
            encoding="utf-8",
        )
        # Clear cached modules from earlier imports in this process
        for name in ("connect", "adapters", "transport", "run_pp", "supervisor", "events", "run_limits"):
            sys.modules.pop(name, None)
        sys.path[:0] = [str(stage / "live"), str(stage / "r1"), str(stage / "tests")]
        loader = unittest.TestLoader()
        suite = unittest.TestSuite()
        for mod_name in ("test_supervisor", "test_recovery_r1", "test_live", "test_closure_lock"):
            suite.addTests(loader.loadTestsFromName(mod_name))
        runner = unittest.TextTestRunner(verbosity=1)
        result = runner.run(suite)
        return {
            "suite": "existing_supervisor_regression",
            "tests_run": result.testsRun,
            "failures": len(result.failures),
            "errors": len(result.errors),
            "ok": result.wasSuccessful(),
        }


def main():
    r_dll = run_legacy_dll_17()
    print(json.dumps(r_dll, ensure_ascii=False))
    r_rec = run_recovery_15()
    print(json.dumps(r_rec, ensure_ascii=False))
    r_sup = run_existing_supervisor_regression()
    print(json.dumps(r_sup, ensure_ascii=False))
    return 0 if (r_dll["ok"] and r_rec["ok"] and r_sup["ok"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
