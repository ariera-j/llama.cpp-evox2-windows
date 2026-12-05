"""Fixed Windows commands and asynchronous observation. No model or allocation route."""
import json
from pathlib import Path
import threading
import time
import xml.etree.ElementTree as ET

from audit_hip_i3_load import major_event
from hip_i3_c3_contract import ADLX, ADLX_SECONDS, HERE, MODEL, MODEL_ADLX_SECONDS, MODEL_RAM_SECONDS
from hip_i3_contract import FULL, integer, keys, parse, require
from hip_i3_events import now_ms
from hip_i3_live_adapter import ANCHOR_MAX_SPAN, CLOCK_MARGIN, CSV_NAMES, GAPS, Clock, Tail, check_adlx_identity, make_clock_reader, normalize
from hip_i3_monitor import filetime_roundtrip
from hip_i3_process_audit import CensusHold, validate_census

NS = "{http://schemas.microsoft.com/win/2004/08/events/event}"


def audit_env(snapshot):
    memory, startup, pmode = (snapshot[k] for k in ("Memory", "Startup", "PMode"))
    require(pmode["ProbeSucceeded"] is True and pmode["Mode"] == "Performance" and pmode["MethodId"] == 2
            and startup["UptimeSource"] == "GetTickCount64", "P-MODE or startup unavailable")
    for key in ("Available", "Commit", "CommitLimit"):
        integer(memory[key], 0, FULL, "native host memory")
    require(memory["Available"] >= 16 * (1 << 30)
            and memory["CommitLimit"] - memory["Commit"] >= 4 * (1 << 30), "host RAM or commit floor")
    cursors = {}
    for channel in ("System", "Application"):
        cursor = snapshot["EventCursors"][channel]
        oldest = integer(cursor["Oldest"], 1, FULL, "oldest event ID")
        cursors[channel.lower()] = integer(cursor["Latest"], oldest, FULL, "latest event ID")
    uptime = startup["UptimeSeconds"]
    require(type(uptime) in (int, float) and 0 < uptime < FULL / 1000, "OS uptime unavailable")
    return {"boot_filetime": filetime_roundtrip(startup["LastBootUpTimeUtc"]),
            "uptime_ms": round(uptime * 1000), "cursors": cursors}


def validate_snapshot(snapshot, run_id, role, owner, auditor, event_worker=None, *, wrapper):
    if "C3Audit" not in snapshot:
        raise CensusHold("MISSING", "native census absent")
    collector = validate_census(snapshot["C3Audit"], run_id, role, auditor, owner=owner, wrapper=wrapper,
                                event_worker=event_worker)
    result = audit_env(snapshot)
    require(snapshot["Conflicts"] == [], "foreign workload or residual process")
    return result | {"memory": snapshot["Memory"], "wrapper": wrapper, "audit": auditor,
                     "collector": collector, "census_ended": snapshot["C3Audit"]["ended"]}


def compare_snapshots(pre, post):
    require(pre["boot_filetime"] == post["boot_filetime"] and pre["uptime_ms"] < post["uptime_ms"]
            and pre["wrapper"] == post["wrapper"], "OS startup or C3 wrapper changed")
    require(pre["census_ended"] < post["census_ended"]
            and pre["audit"][1] < post["audit"][1] and pre["collector"][1] < post["collector"][1],
            "pre/post census is stale or reused")
    require(all(post["cursors"][k] >= v for k, v in pre["cursors"].items()), "event cursor regressed")
    require(post["memory"]["Commit"] <= pre["memory"]["Commit"] + 4 * (1 << 30),
            "host commit recovery tolerance")


def classify_event(xml, channel, record_id):
    require(type(xml) is str and 0 < len(xml) <= 65536 and "<!" not in xml, "invalid raw event XML")
    tree = ET.fromstring(xml)
    require(tree.tag == NS + "Event", "invalid event root")
    system = tree.find(NS + "System")
    require(system is not None, "event lacks System metadata")
    provider = system.find(NS + "Provider").attrib["Name"]
    require(system.findtext(NS + "Channel").casefold() == channel
            and int(system.findtext(NS + "EventRecordID")) == record_id, "event cursor sequence mismatch")
    created = system.find(NS + "TimeCreated").attrib["SystemTime"]
    filetime_roundtrip(created)
    level = system.findtext(NS + "Level")
    require(level is not None, "event level unavailable")
    event = {"provider": provider, "level": int(level), "event_id": int(system.findtext(NS + "EventID"))}
    data = tree.find(NS + "EventData")
    if "windows error reporting" in provider.casefold():
        values = {} if data is None else {item.attrib.get("Name"): item.text.strip()
                                         for item in data if item.text and item.text.strip()}
        name = values.get("EventName") or values.get("EventType")
        markers = {"livekernelevent": "LiveKernelEvent", "bluescreen": "BlueScreen"}
        event["problem"] = next((markers[v.casefold()] for v in values.values()
                                 if v.casefold() in markers), None)
        if event["problem"] is None and not name and event["event_id"] == 1001:
            return True
    # A WER candidate requires external proof before it can be classed as a historic replay.
    return major_event(channel, event)


def normalize_events(row, clock, cursors, received):
    keys(row, {"qpc_start", "qpc_end", "system", "application"}, "event batch")
    begin = integer(row["qpc_start"], 1, FULL, "event begin QPC")
    end = integer(row["qpc_end"], begin, FULL, "event end QPC")
    lo, _ = clock.bounds(begin, "qpc")
    _, hi = clock.bounds(end, "qpc")
    require(lo <= received and hi <= received + CLOCK_MARGIN + ANCHOR_MAX_SPAN and received - lo < GAPS["events"], "stale event audit")
    proof = event_interval(row, cursors)
    return {"capture_lo_ms": lo, "capture_hi_ms": min(hi, received), "values": {}, "proof": proof}


def event_interval(row, cursors):
    keys(row, {"qpc_start", "qpc_end", "system", "application"}, "event batch")
    begin = integer(row["qpc_start"], 1, FULL, "event begin QPC")
    integer(row["qpc_end"], begin, FULL, "event end QPC")
    observed, major = {}, []
    for channel, previous in cursors.items():
        batch = row[channel]
        keys(batch, {"oldest", "after", "latest", "xml"}, "event channel")
        require(type(batch["after"]) is int and batch["after"] == previous, "event cursor discontinuity")
        integer(batch["oldest"], 1, previous, "oldest event ID")
        last = integer(batch["latest"], previous, previous + 128, "latest event ID")
        require(type(batch["xml"]) is list and len(batch["xml"]) == last - previous, "event interval incomplete")
        for record_id, xml in enumerate(batch["xml"], previous + 1):
            if classify_event(xml, channel, record_id):
                major.append([channel, record_id])
        observed[channel] = last
    return {"cursors": observed, "major": major}


def ps_command(script, *args):
    import os
    system = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    return [str(system), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
            "-File", str(HERE / script), *map(str, args)]


def audit_command(owner, run_id, role, *, live, no_cim=False):
    return ps_command("Get-HipI3PreAudit.ps1", "-SupervisorId", owner[0],
                      "-RunId", run_id, "-AuditRole", role, *(() if live else ("-SkipPerfMon",)), *(("-NoCim",) if no_cim else ()))


def event_command(directory, owner, cursors, run_id, *, once=False):
    return ps_command("Watch-HipI3C3Events.ps1", "-RunDirectory", directory, "-ParentId", owner[0],
                      "-RunId", run_id, "-SystemAfter", cursors["system"], "-ApplicationAfter", cursors["application"],
                      *(("-Once",) if once else ()))


def audit_synthetic_events(rows, pre, post):
    require(len(rows) == 1, "synthetic Windows event interval must be captured once")
    evidence = event_interval(rows[0], pre["cursors"])
    require(not evidence["major"] and all(evidence["cursors"][k] >= v for k, v in post["cursors"].items()),
            "major GPU/OS event or incomplete synthetic audit range")
    return evidence["cursors"]


def monitor_commands(directory, approval, owner, cursors):
    run_id = approval["run_id"]
    experimental = approval["profile"] == MODEL
    return {
        "ram": ps_command("standard/Monitor-Evox2RamDetail.ps1", "-RunDirectory", directory, "-RunId", run_id,
                          "-ParentId", owner[0], "-IntervalMs", 250, "-PostSeconds", 6,
                          "-TimeoutSeconds", MODEL_RAM_SECONDS if experimental else 75,
                          "-FlushEachSample"),
        "host": ps_command("standard/Monitor-LlamaProcess.ps1", "-HostOnly", "-LogPath",
                           directory / "resources-host.csv", "-RunId", run_id, "-IntervalSeconds", 2,
                           "-BackgroundIntervalSeconds", 300, "-C3Capture", "-ParentId", owner[0], "-StopFile", directory / "host-stop",
                           *(("-SkipBackground",) if experimental else ())),
        "adlx": [str(ADLX), "--duration", str(MODEL_ADLX_SECONDS if experimental else ADLX_SECONDS), "--interval-ms", "2000", "--gpu-index",
                 str(approval["hardware"]["gpu_index"]), "--emit-pci-instance", "--output", str(directory / "adlx.csv")],
        "events": event_command(directory, owner, cursors, run_id),
    }


def pid_command(directory, approval, child):
    return ps_command("standard/Monitor-LlamaProcess.ps1", "-TargetProcessId", child[0], "-LogPath",
                      directory / "resources.csv", "-RunId", approval["run_id"], "-IntervalSeconds", 2,
                      "-BackgroundIntervalSeconds", 300, "-C3Capture", "-StopFile", directory / "pid-stop",
                      *(("-SkipBackground",) if approval["profile"] == MODEL else ()))


def atomic_marker(directory, name, content=b""):
    path = directory / name
    temp = path.with_suffix(".tmp")
    with temp.open("xb") as stream:
        stream.write(content)
    temp.rename(path)


def target_tickets(directory, child, name="python"):
    from datetime import datetime, timedelta, timezone
    sec, frac = divmod(child[1], 10_000_000)
    stamp = datetime(1601, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=sec)
    utc = stamp.strftime("%Y-%m-%dT%H:%M:%S") + f".{frac:07d}Z"
    row = dict(Id=child[0], Name=name, StartUtc=utc, StartUtcTicks=child[1] + 504911232000000000)
    atomic_marker(directory, "ram-attach.json", json.dumps(row).encode("ascii"))


def stamp(stream, row):
    stream.write(json.dumps(row, ensure_ascii=True, allow_nan=False, separators=(",", ":")) + "\n")
    stream.flush()


def observe(directory, approval, inbox, stop, drained, state):
    """All filesystem reads and log writes are off the supervisor deadline loop."""
    sources = {**CSV_NAMES, "events": "events.jsonl"}
    if approval["profile"] == "live-host-only":
        del sources["pid"]
    tails = {name: Tail(directory / file, csv_format=name != "events") for name, file in sources.items()}
    cursors = dict(state["cursors"])
    clock = Clock()
    next_anchor = make_clock_reader()
    anchor_index = 0
    try:
        with (directory / "clock.jsonl").open("x", encoding="ascii", newline="\n") as anchors, (
            directory / "monitor-evidence.jsonl").open("x", encoding="ascii", newline="\n") as proof:
            while True:
                final = drained.is_set()
                anchor = next_anchor()
                clock.add(anchor)
                stamp(anchors, anchor)
                anchor_index += 1
                for name, tail in tails.items():
                    if name not in state["workers"]:
                        continue
                    worker = state["workers"][name]
                    for row, origin in tail.poll(final=final):
                        raw = {"source": name, "producer": worker, "anchor": anchor_index, **origin}
                        try:
                            if name == "events":
                                metrics = normalize_events(row, clock, cursors, origin["received_ms"])
                                cursors = metrics["proof"]["cursors"]
                            else:
                                metrics = normalize(name, row, clock, approval, state.get("child"), origin["received_ms"])
                                if name == "adlx":
                                    check_adlx_identity(row, approval["hardware"])
                                    require(metrics["proof"]["windows_session_id"] == state["session"], "foreign ADLX session")
                            evidence = {**raw, **metrics, "missing": None}
                        except (ValueError, OSError, KeyError, TypeError, ArithmeticError, ET.ParseError) as exc:
                            evidence = {**raw, "capture_lo_ms": None, "capture_hi_ms": None,
                                        "values": None, "proof": None, "missing": str(exc)}
                        stamp(proof, evidence)
                        inbox.put_nowait(evidence)
                if final or stop.wait(0.05):
                    break
    finally:
        for tail in tails.values():
            tail.close()
