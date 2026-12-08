"""Run existing HIP-5B-2A/3A/R10 regression tests against the R3A candidate-source."""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

WORK = Path(__file__).resolve().parents[1]
REPO = WORK.parents[1] / "rules-main"
CANDIDATE = WORK / "candidate-source"
LIVE_TESTS = REPO / "tools/evox2/experiments/hip-5/live-adapter/tests"
SUP_R1 = REPO / "tools/evox2/experiments/hip-5/supervisor-r1"


def main():
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / "stage"
        shutil.copytree(CANDIDATE / "live", stage / "live")
        shutil.copytree(CANDIDATE / "r1", stage / "r1")
        # Copy test-only helpers from rules-main (never part of live candidate-source)
        for name in ("qualification_worker.py", "qualify_driver.py", "test_supervisor.py", "test_recovery_r1.py"):
            shutil.copy2(SUP_R1 / name, stage / "r1" / name)
        shutil.copytree(LIVE_TESTS, stage / "tests")
        # Compatibility shim for 3A-R1 test_closure_lock.py against R10B connect.run_connection(qualification=...)
        tcl = stage / "tests/test_closure_lock.py"
        tcl.write_text(
            tcl.read_text(encoding="utf-8").replace(
                "actual_drive(*a, qualify=True, **kw)",
                "actual_drive(*a, **{**kw, 'qualify': True})",
            ),
            encoding="utf-8",
        )

        sys.path[:0] = [str(stage / "live"), str(stage / "r1"), str(stage / "tests")]
        loader = unittest.TestLoader()
        suite = unittest.TestSuite()
        for mod in ("test_supervisor", "test_recovery_r1", "test_live", "test_closure_lock"):
            suite.addTests(loader.loadTestsFromName(mod))
        runner = unittest.TextTestRunner(verbosity=2)
        result = runner.run(suite)
        return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
