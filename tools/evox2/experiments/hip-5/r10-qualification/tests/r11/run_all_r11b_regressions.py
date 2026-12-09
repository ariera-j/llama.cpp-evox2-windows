"""Run all R11A + RECOVERY-DESIGN + Legacy DLL + Existing Supervisor regressions against R11B candidate-source."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

WORK = Path(__file__).resolve().parents[1]
R11A = WORK.parent / "hip-5b-3b-r11a-20261209"
RULES = WORK.parents[1] / "rules-main"
CANDIDATE = WORK / "candidate-source"
DLL_DESIGN = RULES / "tools/evox2/experiments/hip-5/r10-qualification/design-investigations/dll-design"
REC_DESIGN = RULES / "tools/evox2/experiments/hip-5/r10-qualification/design-investigations/recovery-design"
LIVE_TESTS = RULES / "tools/evox2/experiments/hip-5/live-adapter/tests"
SUP_R1 = RULES / "tools/evox2/experiments/hip-5/supervisor-r1"


def check_pp_source_identical():
    r11a_files = sorted(p.relative_to(R11A / "pp-source").as_posix() for p in (R11A / "pp-source").rglob("*") if p.is_file())
    r11b_files = sorted(p.relative_to(WORK / "pp-source").as_posix() for p in (WORK / "pp-source").rglob("*") if p.is_file())
    mismatches = []
    if r11a_files != r11b_files:
        mismatches.append("file_list_mismatch")
    else:
        for rel in r11a_files:
            h1 = hashlib.sha256((R11A / "pp-source" / rel).read_bytes()).hexdigest()
            h2 = hashlib.sha256((WORK / "pp-source" / rel).read_bytes()).hexdigest()
            if h1 != h2:
                mismatches.append(rel)
    return {"suite": "r11a_pp_source_identity", "files": len(r11a_files), "mismatches": mismatches, "ok": not mismatches}


def run_r11a_internal_census_43():
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "hip-5b-3b-r11b-check"
        shutil.copytree(CANDIDATE, stage / "candidate-source")
        (stage / "tests").mkdir()
        test_copy = stage / "tests" / "test_internal_census.py"
        # Point RULES to the real rules-main directory
        src = (R11A / "tests" / "test_internal_census.py").read_text(encoding="utf-8")
        src = src.replace('RULES = WORK.parents[1] / "rules-main"', f'RULES = Path({str(RULES)!r})')
        test_copy.write_text(src, encoding="utf-8")
        res = subprocess.run([sys.executable, "-B", str(test_copy)], capture_output=True, text=True)
        last_line = res.stdout.strip().splitlines()[-1] if res.stdout.strip() else "{}"
        summary = json.loads(last_line)
        return {"suite": "r11a_internal_census_43", "exit_code": res.returncode, **summary, "ok": res.returncode == 0 and summary.get("passed") == 43}


def run_legacy_dll_17():
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        review = stage / "hip-5b-3b-r10b-r4-20261208" / "verified-review"
        shutil.copytree(CANDIDATE, review / "candidate-source")
        dll_dir = stage / "dll-design"
        shutil.copytree(DLL_DESIGN, dll_dir)
        for name in ("connect", "adapters", "external_lease", "transport", "run_pp", "supervisor", "events", "run_limits"):
            sys.modules.pop(name, None)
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
            "ok": len(baseline_errors) == 0,
        }


def run_recovery_15():
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        review = stage / "hip-5b-3b-r10b-r4-20261208" / "verified-review"
        shutil.copytree(CANDIDATE, review / "candidate-source")
        rec_dir = stage / "recovery-design"
        shutil.copytree(REC_DESIGN, rec_dir)
        for name in ("connect", "adapters", "external_lease", "transport", "run_pp", "supervisor", "events", "run_limits"):
            sys.modules.pop(name, None)
        sys.path.insert(0, str(review / "candidate-source/live"))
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
            "suite": "recovery_design_15_original_eof_baseline",
            "cases": len(rows),
            "baseline_errors": baseline_errors,
            "design_gaps_count": len(design_gaps),
            "design_gaps": design_gaps,
            "ok": len(baseline_errors) == 0 and design_gaps == ["cut_with_three_available_points"],
        }


def run_existing_supervisor_regression():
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
        for name in ("connect", "adapters", "external_lease", "transport", "run_pp", "supervisor", "events", "run_limits"):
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
    results = [
        check_pp_source_identical(),
        run_r11a_internal_census_43(),
        run_legacy_dll_17(),
        run_recovery_15(),
        run_existing_supervisor_regression(),
    ]
    for row in results:
        print(json.dumps(row, ensure_ascii=False))
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
