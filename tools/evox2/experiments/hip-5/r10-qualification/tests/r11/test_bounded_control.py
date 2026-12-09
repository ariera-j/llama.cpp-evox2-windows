"""Prove controller group cleanup for two local child stalls."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "qualification"))
from bounded_control import run_driver


class ControlDeadline(unittest.TestCase):
    def test_read_and_wait_stalls(self):
        for stall in ("readline", "wait"):
            with self.subTest(stall=stall), TemporaryDirectory() as tmp:
                pid_path = Path(tmp) / "pid"
                child = (
                    "import os, signal, sys, time; "
                    "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
                    "open(sys.argv[1], 'w').write(str(os.getpid())); "
                    "os.close(1) if sys.argv[2] == 'wait' else None; "
                    "time.sleep(30)"
                )
                result = run_driver([sys.executable, "-c", child, str(pid_path), stall], deadline_seconds=1, grace_seconds=0.1)
                self.assertEqual(result, 124)
                pid = int(pid_path.read_text())
                status = Path(f"/proc/{pid}/stat")
                if status.exists():
                    self.assertEqual(status.read_text().rsplit(")", 1)[1].split()[0], "Z")


if __name__ == "__main__":
    unittest.main(verbosity=2)
