"""Characterize expiry between the final poll and the terminal rename."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from test_r11c_r1_terminal_and_lease import (
    CURSORS, TerminalCommitAndLockTests, clean_sources, connect, r1, recover_cli,
)


def main():
    case = TerminalCommitAndLockTests()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        run_id = "r11d-commit-interval"
        lease = case._make_channel(root, run_id)
        cap = {"run_id": run_id, "wall_ms": 60000, "event_cursors": CURSORS}
        link = SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None)
        publish = connect.publish_exclusive_file
        observed = {}

        def delayed_publish(staging, target):
            observed["before_publish_tick"] = 5100
            observed["lease_active_at_publish"] = lease.controller.check(5100)[0]
            return publish(staging, target)

        with patch.object(connect, "drive", return_value=(link, None)), \
             patch.object(r1, "tick", return_value=5099), \
             patch.object(connect, "publish_exclusive_file", side_effect=delayed_publish):
            result = connect.run_connection(root, cap, lambda _log: clean_sources(),
                case._start_r1_candidate(root, run_id), external_lease=lease)
        observed.update(
            last_poll_tick=5099, expires_tick=5100, published=result["state"],
            admission_lock_exists=(root / r1.ADMISSION_LOCK).exists(),
            connection_lock_exists=(root / r1.CONNECTION_LOCK).exists(),
            recovered=recover_cli(root, run_id)[1]["state"],
        )
        assert observed["lease_active_at_publish"] is False
        assert observed["published"] == observed["recovered"] == "pass"
        assert not observed["admission_lock_exists"] and not observed["connection_lock_exists"]
        print(json.dumps(observed, indent=2))


if __name__ == "__main__":
    main()
