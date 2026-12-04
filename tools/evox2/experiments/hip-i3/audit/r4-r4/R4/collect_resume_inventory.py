"""Read-only supplemental R4 process and Local named-event collection on Windows."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path, PureWindowsPath
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))

import audit_old_c2b_residual as r2
from hip_i3_contract import RUN, require
from hip_i3_events import process_identity
from hip_i3_process_audit import NativeFault, collect, native_require


class Native(r2.ResidualNative):
    def inventory(self):
        self.last_inventory = super().inventory()
        return self.last_inventory


class CensusSource(r2.CensusSource):
    def __init__(self, native, run_id, wrapper_pid):
        super().__init__(native, {})
        self.wrapper_pid = wrapper_pid
        self.markers = (*r2.MARKERS, run_id, "evox2-r4-audit", "hip-i3c3", "evox2i3load")
        self.inventories = []
        self.commands_seen = {}
        self.system_cmd = PureWindowsPath(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/cmd.exe"

    def snapshot(self):
        selected, count = super().snapshot()
        inventory = self.native.last_inventory
        self.inventories.append([[pid, parent, image] for pid, (parent, image)
                                 in sorted(inventory.items())])
        transport_pid, _ = inventory.get(self.wrapper_pid, (0, ""))
        consoles = {}
        if inventory.get(transport_pid, (0, ""))[1] == "cmd.exe":
            consoles = {str(pid): self.console_identity(pid) for pid, desc in inventory.items()
                        if desc == (transport_pid, "conhost.exe")}
        self.snapshots[-1]["transport_conhosts"] = consoles
        return selected, count

    def console_identity(self, pid):
        try:
            with self.native.open(pid) as handle:
                actual_pid, creation = self.native.ident(handle)
                native_require(actual_pid == pid and self.native.alive(handle))
                queried_pid, parent = self.native.basic(handle)
                native_require(queried_pid == pid)
                image = self.native.image(handle)
                sid = r2.sid_string(self.native.owner(handle))
                session = self.native.session(pid)
                old_markers = r2.markers(self.native.argv(self.native.command(handle)))
                native_require(self.native.ident(handle) == [pid, creation] and self.native.alive(handle))
            return dict(pid=pid, parent=parent, creation=creation, image=image,
                        sid=sid, session=session, alive=True, old_markers=old_markers)
        except (NativeFault, OSError) as exc:
            return {"error": getattr(exc, "winerror", getattr(exc, "code", None))}

    def image(self, handle):
        path = self.native.image(handle)
        pid = self.opened[handle]
        self.commands_seen.setdefault(str(pid), {})["system_cmd"] = PureWindowsPath(path) == self.system_cmd
        return path

    def command(self, handle):
        value = self.native.command(handle)
        self.commands_seen.setdefault(str(self.opened[handle]), {})["sha256"] = sha256(
            value.encode("utf-16-le", "surrogatepass")).hexdigest()
        return value

    def argv(self, value):
        args = self.native.argv(value)
        self.commands_seen[str(self.inspected_pid)]["markers"] = [
            marker for marker in self.markers if any(marker in arg.casefold() for arg in args)]
        return args


def capture(api, run_id, wrapper_pid):
    own = process_identity()
    require(wrapper_pid == os.getppid(), "supplemental wrapper PID mismatch")
    with api.open(wrapper_pid) as handle:
        wrapper = api.ident(handle)
        native_require(wrapper[0] == wrapper_pid and api.alive(handle)
                       and api.owner(handle) == r2.EXPECTED_SID
                       and PureWindowsPath(api.image(handle)) == api.powershell
                       and api.session(wrapper_pid) == r2.EXPECTED_SESSION)
        deadline = time.monotonic() + 0.25
        while api.clock() <= own[1]:
            native_require(time.monotonic() < deadline)
            time.sleep(0.005)
        source = CensusSource(api, run_id, wrapper_pid)
        census = collect(source, run_id, "resume-supplement", wrapper_pid, own, r2.STAGING)
        began = api.clock()
        events = {r2.event_prefix(key) + "-" + suffix: api.event_code(r2.event_prefix(key) + "-" + suffix)
                  for key in (r2.OLD_RUN, run_id) for suffix in r2.SUFFIX}
        ended = api.clock()
        native_require(api.ident(handle) == wrapper and api.alive(handle))
    return {"schema": 1, "run_id": run_id, "wrapper": wrapper, "census": census,
            "inventories": source.inventories, "snapshots": source.snapshots,
            "commands": source.commands_seen, "events": events,
            "event_began": began, "event_ended": ended}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--audit-pid", type=int, required=True)
    args = parser.parse_args()
    require(os.name == "nt" and RUN.fullmatch(args.run_id) and args.run_id != r2.OLD_RUN,
            "invalid Windows supplemental invocation")
    print(json.dumps(capture(Native(), args.run_id, args.audit_pid), ensure_ascii=True, separators=(",", ":")))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError):
        print("HOLD: native supplemental collection failed", file=sys.stderr)
        sys.exit(2)
