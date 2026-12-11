"""One-off GPU-free exercise of the pinned P-MODE protocol and connector schedule."""

import json
import sys
import time
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace


root = Path(__file__).resolve().parent
stage = root / "candidate-source"
sys.path[:0] = [str(stage / "live"), str(stage / "r1")]
import connect
import run_pp as r1
from adapters import pmode
from transport import Child, close_owned, require


boot, boot_record, luid = sys.argv[1:]
binding = {"boot": boot, "adapter": luid, "pmode": "Performance", "segment": "local"}
log = root / "phase-b-r1"
log.mkdir()
power = Path(r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe")
children = {}
summary = {"state": "hold", "samples": [], "cleanup": []}
ws = object.__new__(connect.WindowsSources)
ws.capsule, ws.log, ws.active = {"binding": binding}, log, children
ws.mode = r1.INTERNAL_CENSUS_MODE
ws.pmode_capture = ws.pmode_state_write = ws.pmode_captured_at = None
ws.host_admission_capture = ws.host_data = ws.probe_data = None


def disallow_launch(*args, **kwargs):
    raise ValueError("Unexpected one-shot launch attempted by the diagnostic harness")


ws.one_shot = disallow_launch


class RecordingPMode(Child):
    def request(self, op, **data):
        if op == "sample":
            require(self.serial < 5, "P-MODE diagnostic sample limit exceeded")
        super().request(op, **data)

    def response(self, now, timeout, **options):
        issued = self.pending
        reply = super().response(now, timeout, **options)
        if reply and reply[0].get("kind") == "pmode_observation":
            raw, received = reply
            require(raw["boot_record"] == raw["boot_end_record"] == int(boot_record), "boot RecordID mismatch")
            report = raw["pmode_observation"]
            summary["samples"].append({
                "id": raw["id"], "issued": issued, "received": received,
                "response_ms": received-issued, "capture": raw["capture"], "end": raw["end"],
                "observation_ms": raw["end"]-raw["capture"],
                "boundary_wait_ms": report["boundary_wait_ms"], "method_ms": report["total_ms"],
                "ready_wait_ms": report["task_ready_ms"], "task_before": report["task_before"],
                "task_after": report["task_after"], "captured_at": report["mode"]["CapturedAt"],
                "state_after": report["state_after"], "capture_ok": report["capture_ok"],
                "write_ok": report["write_ok"],
            })
        return reply


def await_frame(child, timeout, **options):
    deadline = r1.tick() + timeout
    while r1.tick() <= deadline:
        frame = child.response(r1.tick(), timeout, **options)
        if frame:
            return frame
        time.sleep(.005)
    raise ValueError(f"{child.name}: test deadline")


def direct_sample(child):
    child.request("sample")
    raw, received = await_frame(child, connect.PMODE_RESPONSE_TIMEOUT_MS)
    normalized = pmode(raw, binding, received, previous=ws.pmode_capture,
                       previous_state_write=ws.pmode_state_write, previous_captured_at=ws.pmode_captured_at)
    ws.pmode_capture = normalized["capture"]
    ws.pmode_state_write = normalized["state_write_utc"]
    ws.pmode_captured_at = normalized["captured_at"]


try:
    live = stage / "live"
    children["pmode"] = RecordingPMode(
        connect.ps(power, live / "Read-PpPModeObserver.ps1", "-Standard", str(stage / "standard"),
                   "-PModeTaskLimit", "4", "-TaskTimeoutMs", str(connect.PMODE_RESPONSE_TIMEOUT_MS)),
        log, "pmode", owned=True)
    children["gpu-host"] = Child(
        connect.ps(power, live / "Read-PpGpuHost.ps1", "-PdhSource", str(live / "PpGpuPdh.cs")),
        log, "gpu-host", owned=True)
    children["presence"] = Child(connect.ps(power, live / "Observe-PpPresence.ps1"), log, "presence")
    p = children["pmode"]
    h = children["gpu-host"]
    p.request("ready")
    h.request("ready")
    children["presence"].request("configure", events=[])
    waiting = set(children)
    deadline = r1.tick() + 5000
    while waiting and r1.tick() < deadline:
        for name in sorted(waiting):
            response = children[name].response(r1.tick(), 5000)
            if not response:
                continue
            row, _ = response
            require(row["kind"] == "ready", f"{name}: startup response")
            waiting.remove(name)
            if name != "presence":
                audit = row["startup_audit"]
                summary[name + "_startup"] = audit
                require(audit["ok"] and audit["boot"] == {"record": int(boot_record), "filetime": boot},
                        f"{name}: startup audit")
        if waiting:
            time.sleep(.005)
    require(not waiting, "Observer startup deadline")
    direct = summary["pmode_startup"]["direct_probe_check"]
    require(direct["checked"] and not direct["probe_succeeded"] and direct["open_result"] == 5,
            "Unexpected direct WMI result")

    # One pair. Start just after a wall-clock second so the immediate follow-up
    # can exercise the reviewed same-second branch without extra task requests.
    deadline = r1.tick() + 2200
    while not .015 <= time.time() % 1 < .055:
        require(r1.tick() < deadline, "Could not position the first observation")
        time.sleep(.004)
    direct_sample(p)
    direct_sample(p)

    # Third observation goes through the actual patched admission refresh.
    time.sleep(connect.PMODE_POLL_INTERVAL_MS / 1000)
    now = r1.tick()
    ws.due = {"gpu": now + 12000, "events": now + 12000}
    ws.confirm_host_before_probe(checkpoint=lambda: None)
    third = summary["samples"][-1]
    due = ws.due["pmode"]
    link = SimpleNamespace(tail_after=None, captures={})
    immediate = r1.tick()
    require(immediate < due and not list(ws.poll(link, immediate)) and p.pending is None,
            "Admission refresh immediately reissued P-MODE")
    summary["admission_poll"] = {"poll_tick": immediate, "next_due": due,
                                 "wait_remaining_ms": due-immediate, "immediate_reissue": False}
    # Fourth request is issued by the unchanged production poll scheduling path.
    fourth = None
    while r1.tick() < due + 3000:
        with closing(ws.poll(link, r1.tick())) as replies:
            for frame in replies:
                require(frame["kind"] == "pmode", "Unexpected diagnostic poll frame")
                fourth = frame
                break
        if fourth:
            break
        time.sleep(.005)
    require(fourth is not None and len(summary["samples"]) == 4 and p.serial == 5, "Incomplete sample sequence")
    samples = summary["samples"]
    require(samples[1]["boundary_wait_ms"] > 0, "The same-second boundary path was not exercised")
    require(all(s["boundary_wait_ms"] == 0 for s in samples[2:]), "Unexpected boundary wait at normal cadence")
    for previous, current in zip(samples, samples[1:]):
        current["request_interval_ms"] = current["issued"] - previous["issued"]
        current["capture_gap_ms"] = current["capture"] - previous["capture"]
        require(0 < current["capture_gap_ms"] < connect.GAPS["pmode"], "P-MODE freshness gap")
    require(samples[-1]["issued"] - third["issued"] >= connect.PMODE_POLL_INTERVAL_MS, "Early admission reissue")
    for name in ("pmode", "gpu-host"):
        child = children[name]
        child.request("shutdown")
        closed, _ = await_frame(child, 2000, allow_exit=True)
        audit = closed["shutdown_audit"]
        require(closed["kind"] == "closed" and audit["ok"] and audit["matched_startup"] and
                audit["boot"] == {"record": int(boot_record), "filetime": boot}, f"{name}: shutdown audit")
        summary[name + "_shutdown"] = audit
    presence_child = children["presence"]
    presence_child.request("shutdown")
    presence_closed, _ = await_frame(presence_child, 2000, allow_exit=True)
    require(presence_closed["kind"] == "closed", "Presence observer shutdown")
    summary["state"] = "pass"
except Exception as error:
    summary["reason"] = str(error)
finally:
    for child in children.values():
        try:
            result = close_owned(child, 2)
            summary["cleanup"].append(result)
            if not result["released"] or result["forced"] or result["exit"] != 0:
                summary["state"] = "hold"
        except Exception as error:
            summary["state"] = "hold"
            summary["cleanup"].append({"name": child.name, "error": str(error)})
    print(json.dumps(summary, ensure_ascii=True))
sys.exit(0 if summary["state"] == "pass" else 1)
