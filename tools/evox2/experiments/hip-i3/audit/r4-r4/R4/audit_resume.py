"""Offline review of R4 boot, deployed preflight, and separately reviewed GPU evidence."""

import argparse
import json
from pathlib import Path, PureWindowsPath
import re
import sys
import xml.etree.ElementTree as ET

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "R3"))
import audit_boot_boundary as prior
from hip_i3_supervisor import check_binding

r2 = prior.r2
require = prior.require
parse = prior.parse
NS = prior.NS
BOOT_SOURCE = "Microsoft-Windows-Kernel-Boot"
KERNEL_GENERAL_GUID = "a68ca8b7-004f-d7b6-a698-07e2de0f1f5d"
CLOCK_FIELDS = {"OldTime", "NewTime", "TimeDeltaInMs"}
BUNDLE = PureWindowsPath(r"C:\llama-build\automation\evox2-r4-audit")
DEPLOYED = r"C:\llama-build\automation\hip-i3c3"
FULL = {"FULL_RESTART", "FULL_SHUTDOWN_START"}
# Last old anchor UTC plus the ledger's remaining five seconds and a one-second margin.
OLD_LAST_LEDGER_BOUND = (1796216696630 + 5000 + 1000) * 10_000 + 116444736000000000
GPU_ROLES = {"dxgi_setupapi_pdh", "hip", "wddm_address", "wddm_physical", "adlx_csv", "clock", "arrivals",
             "probe_exit", "adlx_dll", "d3dkmt_dll", "hip_dll", "host_post", "event_interval"}


def event_fields(xml):
    require(type(xml) is str and 0 < len(xml) <= 65536 and "<!" not in xml, "invalid raw XML")
    event = ET.fromstring(xml)
    system = event.find(NS + "System")
    require(event.tag == NS + "Event" and system.findtext(NS + "Channel") == "System", "invalid event channel")
    # Unnamed Data elements are positional, such as in EventLog/6009.
    values = event.findall(f"{NS}EventData/{NS}Data[@Name]")
    fields = {item.get("Name"): item.text for item in values}
    require(len(fields) == len(values), "duplicate event fields")
    return system, fields


def transition_filter(after, through):
    return (f"*[System[EventRecordID >= {after} and EventRecordID <= {through} and "
            "((Provider[@Name='Microsoft-Windows-Kernel-General'] and (EventID=1 or EventID=12 or EventID=13)) or "
            "Provider[@Name='Microsoft-Windows-Kernel-Boot'] or Provider[@Name='Microsoft-Windows-Kernel-Power'] or "
            "Provider[@Name='Microsoft-Windows-Power-Troubleshooter'] or "
            "(Provider[@Name='User32'] and EventID=1074) or "
            "(Provider[@Name='EventLog'] and (EventID=6006 or EventID=6008 or EventID=6009)) or "
            "Provider[@Name='Microsoft-Windows-Eventlog'])]]")


def clock_changes(history, transition, first, last):
    check_transition_history(history, transition)
    after, through, oldest = (history[key] for key in ("after", "through", "oldest"))
    require(prior.bounded(after, 1, first["record"] - 1) and through == first["system_latest"]
            and prior.bounded(oldest, last["system_oldest"], after)
            and type(history["xml"]) is list and len(history["xml"]) <= 512
            and history["filter"] == transition_filter(after, through)
            and transition["coverage_reviewed"] is True and transition["startup_xml"] == first["startup_xml"],
            "System clock history coverage differs")

    correction = 0
    record_ids = []
    seen = set()
    latest_change = first["filetime"]
    previous_new = first["filetime"]
    startup_system, _ = event_fields(first["startup_xml"])
    computer = startup_system.findtext(NS + "Computer").casefold()
    for xml in history["xml"]:
        system, fields = event_fields(xml)
        record = int(system.findtext(NS + "EventRecordID"))
        if record <= first["record"]:
            continue
        provider = system.find(NS + "Provider")
        guid = provider.get("Guid", "").strip("{}").casefold()
        event_id = int(system.findtext(NS + "EventID"))
        if not (CLOCK_FIELDS & fields.keys() or event_id == 1
                and (provider.get("Name") == prior.BOOT_PROVIDER or guid == KERNEL_GENERAL_GUID)):
            continue
        require(provider.get("Name") == prior.BOOT_PROVIDER and guid == KERNEL_GENERAL_GUID
                and event_id == 1 and system.findtext(NS + "Version") == "4"
                and system.findtext(NS + "Computer").casefold() == computer,
                "unsupported clock-change event identity")
        require(CLOCK_FIELDS <= fields.keys() and all(fields[key] for key in CLOCK_FIELDS)
                and re.fullmatch(r"-?[0-9]{1,19}", fields["TimeDeltaInMs"]),
                "clock-change fields missing or invalid")
        old, new = (prior.filetime_roundtrip(fields[key]) for key in ("OldTime", "NewTime"))
        recorded = prior.filetime_roundtrip(system.find(NS + "TimeCreated").get("SystemTime"))
        delta = new - old
        require(prior.bounded(old, previous_new) and prior.bounded(new, 1)
                and prior.bounded(recorded, new) and (old, new) not in seen,
                "clock-change event order or duplicate differs")
        require(abs(delta - int(fields["TimeDeltaInMs"]) * 10_000) < 10_000,
                "clock-change delta differs from OldTime/NewTime")
        seen.add((old, new))
        correction += delta
        previous_new = new
        # Translate the event time to the unstepped clock before comparing it to audit start.
        latest_change = max(latest_change, recorded - correction)
        record_ids.append(record)
    require(not record_ids or latest_change < first["utc_before"] - correction,
            "clock-change event is not wholly before the audit")
    return correction, record_ids


def checked_bracket(bracket, transition=None, files=None, clock=None):
    first, last = bracket
    boot, record = first["filetime"], first["record"]
    require(re.fullmatch(r"[0-9]+\.[0-9]+", first["windows_build"]) and first["windows_build"] == last["windows_build"]
            and first["computer"].casefold() == last["computer"].casefold(), "Windows host or build changed")
    residuals = []
    for sample in bracket:
        current_boot, current_record, uptime, utc, oldest, latest = (sample[key] for key in (
            "filetime", "record", "uptime_ms", "utc", "system_oldest", "system_latest"))
        require(prior.bounded(current_boot, 1) and prior.bounded(current_record, 1)
                and prior.bounded(uptime, 1) and prior.bounded(utc, current_boot)
                and prior.bounded(oldest, 1, current_record) and prior.bounded(latest, current_record)
                and sample["uptime_source"] == "GetTickCount64"
                and sample["boot_source"] == "Kernel-General/12.StartTime", "boot sample invalid")
        actual = prior.system_event(sample["startup_xml"], prior.BOOT_PROVIDER, 12, "StartTime")
        system, _ = event_fields(sample["startup_xml"])
        require((current_record, current_boot) == actual == (record, boot)
                and system.findtext(NS + "Computer").split(".")[0].casefold() == sample["computer"].casefold()
                and prior.bounded(sample["utc_before"], current_boot, utc)
                and utc - sample["utc_before"] <= 1_000_000, "boot XML or clock differs")
        residuals.append(utc - uptime * 10_000 - boot)
    if clock is not None:
        clock["raw_residual_ticks"] = residuals
    elapsed = last["utc"] - first["utc"]
    ticks = (last["uptime_ms"] - first["uptime_ms"]) * 10_000
    if clock is not None:
        clock["elapsed_difference_ticks"] = elapsed - ticks
    require(first["system_oldest"] <= last["system_oldest"] <= first["system_latest"]
            and 0 < elapsed <= prior.MAX_WINDOW and ticks > 0
            and abs(elapsed - ticks) <= prior.CLOCK_TOLERANCE, "boot bracket changed or stale")
    require(first["system_latest"] == last["system_latest"], "System cursor changed during audit")
    correction, record_ids = 0, []
    if (files and "transition.raw.json" in files and transition
            and transition["mode"] in ("planned_shutdown", "planned_restart")):
        correction, record_ids = clock_changes(parse(files["transition.raw.json"]), transition, first, last)
    corrected = [residual - correction for residual in residuals]
    if clock is not None:
        clock.update(correction_ticks=correction, corrected_residual_ticks=corrected, record_ids=record_ids)
    require(all(abs(residual) <= prior.CLOCK_TOLERANCE for residual in corrected),
            "event and monotonic uptime disagree after clock evidence")
    if clock is not None:
        clock["reason"] = "verified pre-audit OS clock changes applied" if record_ids else "no clock adjustment applied"
    return boot, record


def boot_type(xml, mapping, metadata):
    system, data = event_fields(xml)
    provider = system.find(NS + "Provider")
    code = data[mapping["field"]]
    require(mapping["provider"] == provider.attrib["Name"] == BOOT_SOURCE
            and mapping["provider_guid"].strip("{}").casefold() == provider.attrib["Guid"].strip("{}").casefold()
            and type(mapping["event_id"]) is int and mapping["event_id"] == int(system.findtext(NS + "EventID"))
            and type(mapping["version"]) is int and mapping["version"] == int(system.findtext(NS + "Version"))
            and mapping["field"] == "BootType"
            and mapping["metadata_sha256"] == prior.digest(metadata)
            and mapping["mapping_reviewed"] is True
            and mapping["established_by"] in ("provider_value_map", "reviewed_full_shutdown_calibration"),
            "unqualified boot-type definition")
    raw = parse(metadata)
    templates = [entry["Template"] for entry in raw["events"]
                 if (entry["Id"], entry["Version"]) == (mapping["event_id"], mapping["version"])]
    require(raw["name"] == BOOT_SOURCE
            and raw["guid"].strip("{}").casefold() == mapping["provider_guid"].strip("{}").casefold()
            and len(templates) == 1 and type(templates[0]) is str and "<!" not in templates[0]
            and any(node.tag.rsplit("}", 1)[-1] == "data" and node.get("name") == "BootType"
                    for node in ET.fromstring(templates[0]).iter()),
            "installed provider template cannot corroborate BootType")
    require(code in mapping["values"], "unknown provider boot type")
    require(mapping["values"][code] in ("full", "hybrid", "hibernate", "sleep"), "unsupported boot type meaning")
    rec, utc = prior.system_event(xml, BOOT_SOURCE, mapping["event_id"])
    return mapping["values"][code], rec, utc


def transition_state(bracket, transition, mapping=None, metadata=None, *, files=None, clock=None):
    boot, record = checked_bracket(bracket, transition, files, clock)
    first, last = bracket
    if boot == r2.OLD_BOOT:
        return prior.transition_state(bracket, None)
    if transition is None:
        return "UNKNOWN"
    mode = transition["mode"]
    if mode in ("hibernate_resume", "sleep_resume", "fast_startup"):
        return "RESUME_OR_HYBRID"
    if mode == "unexpected":
        require(bool(transition["unexpected_xml"]), "unexpected start has no raw event")
        for raw in transition["unexpected_xml"]:
            system, _ = event_fields(raw)
            signature = (system.find(NS + "Provider").attrib["Name"], int(system.findtext(NS + "EventID")))
            require(signature in (("Microsoft-Windows-Kernel-Power", 41), ("EventLog", 6008)),
                    "unexpected event type differs")
            rec, utc = prior.system_event(raw, *signature)
            require(record < rec <= first["system_latest"] and boot <= utc <= first["utc"]
                    and system.findtext(NS + "Computer").split(".")[0].casefold() == first["computer"].casefold(),
                    "unexpected event outside current startup")
        return "UNEXPECTED_REVIEW_REQUIRED"

    now_boot = prior.system_event(transition["startup_xml"], prior.BOOT_PROVIDER, 12, "StartTime")
    prev_record, prev_boot = prior.system_event(transition["previous_startup_xml"], prior.BOOT_PROVIDER, 12, "StartTime")
    stop_record, stopped = prior.system_event(transition["shutdown_xml"], prior.BOOT_PROVIDER, 13, "StopTime")
    require(mode in ("planned_restart", "planned_shutdown") and transition["coverage_reviewed"] is True
            and transition["interfering_record_ids"] == [] and transition["unexpected_xml"] == []
            and transition["system_after"] == prev_record and transition["system_through"] == first["system_latest"]
            and last["system_oldest"] <= prev_record < stop_record < record == now_boot[0]
            and prior.OLD_CURSOR < stop_record and prev_boot < stopped
            and OLD_LAST_LEDGER_BOUND < stopped < now_boot[1] == boot <= first["utc"]
            and first["startup_xml"] == transition["startup_xml"], "clean transition evidence inconsistent")
    require((prev_record <= prior.OLD_CURSOR and prev_boot == r2.OLD_BOOT)
            or (prev_record > prior.OLD_CURSOR and prev_boot > OLD_LAST_LEDGER_BOUND),
            "previous startup conflicts with fixed old ledger")
    request = transition.get("request_xml")
    for evidence in (transition["previous_startup_xml"], transition["shutdown_xml"], request,
                     transition.get("startup_type_xml")):
        if evidence is not None:
            system, _ = event_fields(evidence)
            require(system.findtext(NS + "Computer").split(".")[0].casefold() == first["computer"].casefold(),
                    "transition event computer differs")
    if mode == "planned_restart":
        request_record, requested = prior.system_event(request, "User32", 1074, require_restart=True)
        require(prev_record < request_record < stop_record and OLD_LAST_LEDGER_BOUND < requested <= stopped,
                "Restart request order differs")
    elif request is not None:
        request_record, requested = prior.system_event(request, "User32", 1074)
        _, fields = event_fields(request)
        require(prev_record < request_record < stop_record and OLD_LAST_LEDGER_BOUND < requested <= stopped
                and fields["param5"].strip().casefold() in (
                    "shutdown", "power off", "\u96fb\u6e90\u3092\u5207\u308b", "\u30b7\u30e3\u30c3\u30c8\u30c0\u30a6\u30f3"),
                "power-off request order or mode differs")
    if mode == "planned_shutdown" or transition.get("startup_type_xml") is not None:
        require(mapping["windows_build"] == first["windows_build"], "boot-type definition is from another build")
        meaning, type_record, typed_at = boot_type(transition["startup_type_xml"], mapping, metadata)
        require(stop_record < type_record <= first["system_latest"] and abs(typed_at - boot) <= 120 * prior.SECOND,
                "boot type record is outside this startup")
        if meaning != "full":
            return "RESUME_OR_HYBRID"
    return "FULL_RESTART" if mode == "planned_restart" else "FULL_SHUTDOWN_START"


def inventory_map(items):
    result = {}
    for pid, parent, image in items:
        require(prior.bounded(pid, 0, 0xffffffff) and prior.bounded(parent, 0, 0xffffffff)
                and type(image) is str and image == image.casefold() and image and pid not in result,
                "invalid Toolhelp row")
        result[pid] = parent, image
    return result


def linked_processes(inventory, seeds):
    linked = set(seeds)
    pending = list(seeds)
    children = {}
    for pid, (parent, _) in inventory.items():
        children.setdefault(parent, []).append(pid)
    while pending:
        for child in children.get(pending.pop(), ()):
            if child not in linked:
                linked.add(child)
                pending.append(child)
    return linked


def verified_transport_conhosts(inventories, scans, transport, began):
    transport_pid = transport["pid"]
    expected = (transport_pid, "conhost.exe")
    candidates = [{pid for pid, desc in inv.items() if desc == expected} for inv in inventories]
    identities = [scan.get("transport_conhosts", {}) for scan in scans]
    require(all(type(view) is dict and view.keys() <= {str(pid) for pid in pids}
                for view, pids in zip(identities, candidates)), "misbound transport conhost evidence")
    parents = {parent for inv in inventories for parent, _ in inv.values()}
    old_related = set().union(*(linked_processes(inv, r2.OLD_PIDS) for inv in inventories))
    allowed = set()
    for pid in (candidates[0] & candidates[1]) - parents - old_related:
        first, last = (view.get(str(pid), {}) for view in identities)
        if (type(first) is dict and first == last and "error" not in first
                and all(type(view.get(key)) is int for view in (first, last) for key in ("pid", "parent", "session"))
                and first.get("pid") == pid and first.get("parent") == transport_pid
                and first.get("alive") is True and first.get("sid") == r2.RUNNER_SID
                and last.get("alive") is True and first["session"] == r2.EXPECTED_SESSION
                and prior.bounded(first.get("creation"), transport["creation"] + 1, began - 1)
                and type(first.get("image")) is str
                and first["image"].casefold() == r"c:\windows\system32\conhost.exe"
                and first.get("old_markers") == []):
            allowed.add(pid)
    return allowed


def supplemental_findings(raw, run_id, boot, fixed_wrapper, fixed_parent, transport_hash):
    census = raw["census"]
    first, last = map(inventory_map, raw["inventories"])
    observed = inventory_map([[r["pid"], r["parent"], r["image"]] for r in census["rows"]])
    rechecked = inventory_map(census["recheck"])
    wrapper_pid = fixed_wrapper[0]
    require(raw["schema"] == 1 and raw["run_id"] == census["run_id"] == run_id
            and census["role"] == "resume-supplement" and census["version"] == 1
            and census["counts"] == [len(first), len(last)] and census["terminal"] == [18, 18]
            and all(0 < count <= r2.MAX_ROWS for count in census["counts"])
            and census["audit_pid"] == wrapper_pid and raw["wrapper"] == fixed_wrapper,
            "supplemental census or wrapper binding invalid")
    for inv, selection in ((first, observed), (last, rechecked)):
        required = {pid for pid, (_, image) in inv.items()
                    if prior.interpreter(image) or image in r2.NATIVE_SCRIPT_HOSTS
                    or r2.CONFLICT_IMAGE.fullmatch(image) or pid in r2.OLD_PIDS}
        require(required <= selection.keys() and all(inv.get(pid) == desc for pid, desc in selection.items()),
                "supplemental Toolhelp coverage incomplete")
    rows = {row["pid"]: row for row in census["rows"]}
    collector, own_creation = census["collector"]
    wrapper = rows[wrapper_pid]
    own = rows[collector]
    require(wrapper["creation"] == fixed_wrapper[1] and wrapper["parent"] == fixed_parent
            and wrapper["image"] == "powershell.exe"
            and own["creation"] == own_creation and own["image"] == "python.exe" and own["parent"] == wrapper_pid
            and all(row["failure"] is None and row["owner"] == "same"
                    and observed[row["pid"]] == rechecked.get(row["pid"]) for row in (wrapper, own)),
            "supplemental native audit identities failed")
    allowed = {collector, wrapper_pid}
    transport_pid = wrapper["parent"]
    transport = rows.get(transport_pid, {})
    cmd = raw["commands"].get(str(transport_pid), {})
    scans = raw["snapshots"]
    require(len(scans) == 2 and all(s["session_source"] == r2.NATIVE_SESSION for s in scans),
            "supplemental views missing")
    if (type(transport_hash) is str and re.fullmatch(r"[0-9a-f]{64}", transport_hash)
            and transport.get("image") == "cmd.exe" and transport["owner"] == "same"
            and transport["failure"] is None and prior.bounded(transport["creation"], boot, wrapper["creation"] - 1)
            and observed.get(transport_pid) == rechecked.get(transport_pid)
            and cmd.get("system_cmd") is True and cmd.get("sha256") == transport_hash
            and all(s["sessions"].get(str(transport_pid)) == {"id": 0, "error": None} for s in scans)):
        allowed.add(transport_pid)
        allowed.update(verified_transport_conhosts((first, last), scans, transport, census["began"]))

    related, hold, advisory = set(), [], []
    for pid, row in rows.items():
        kind = (row["selector"] or {}).get("kind")
        marker = raw["commands"].get(str(pid), {}).get("markers", [])
        if pid not in allowed and (marker or kind == "entry"
                or (pid in r2.OLD_PIDS and (row["creation"] is None or row["creation"] == r2.OLD_CREATION[pid]))):
            related.add(pid)
    reused = {pid for pid in r2.OLD_PIDS if pid in rows and rows[pid]["failure"] is None
              and prior.bounded(rows[pid]["creation"], boot, census["began"] - 1)
              and observed.get(pid) == rechecked.get(pid)}
    seeds = related | {wrapper_pid, collector} | (r2.OLD_PIDS - reused)
    if transport_pid:
        seeds.add(transport_pid)
    for inv in (first, last):
        related |= (linked_processes(inv, seeds) & inv.keys()) - allowed
    for pid in sorted((observed.keys() | rechecked.keys() | related) - allowed):
        row = rows.get(pid, {})
        prev, nxt = first.get(pid), last.get(pid)
        images = {desc[1] for desc in (prev, nxt) if desc}
        key = str(pid)
        sessions = [s["sessions"].get(key) for s in scans]
        failure = row.get("failure")
        observation = {"pid": pid, "image_before": prev[1] if prev else None, "image_after": nxt[1] if nxt else None,
                       "parent_before": prev[0] if prev else None,
                       "parent_after": nxt[0] if nxt else None, "creation": row.get("creation"),
                       "owner": row.get("owner", "unknown"), "sessions": sessions, "failure": failure}
        if pid in related or any(desc and r2.CONFLICT_IMAGE.fullmatch(desc[1]) for desc in (prev, nxt)):
            hold.append(f"C3-related or conflicting process PID {pid}")
        elif any(desc and prior.interpreter(desc[1]) for desc in (prev, nxt)):
            if (prev != nxt or not row or failure is not None
                    or (row["selector"] or {}).get("kind") != "other"):
                hold.append(f"supplemental fixed interpreter evidence incomplete PID {pid}")
        elif images & r2.NATIVE_SCRIPT_HOSTS:
            same_scope = row.get("owner") == "same" or any(s and s["id"] == 0 for s in sessions)
            if same_scope:
                hold.append(f"same owner or session script host PID {pid}")
            else:
                advisory.append(observation | {"state": "UNRESOLVED_NO_OBSERVED_LINK"})
    events = raw["events"]
    expected = {r2.event_prefix(key) + "-" + suffix for key in (r2.OLD_RUN, run_id) for suffix in r2.SUFFIX}
    require(set(events) == expected, "named-event observations incomplete")
    hold.extend(f"named event present or unknown: {name}" for name, code in events.items()
                if type(code) is not int or code != 2)
    return hold, advisory


def poststage(bracket, report, snapshot, raw, approval_raw, capsule_sha, release_pin_sha, transport_hash,
              *, transition=None, files=None):
    boot, _ = checked_bracket(bracket, transition, files)
    first, last = bracket
    require(prior.digest(approval_raw) == capsule_sha and capsule_sha !=
            "0296da8e188a1940e7b29c1ecea595f90710253c7b1ddf53d5f03dd62ea73f7d", "capsule pin differs")
    approval = parse(approval_raw)
    run_id = approval["run_id"]
    require(re.fullmatch(r"[0-9a-f]{32}", run_id) and run_id != r2.OLD_RUN
            and report["schema"] == approval["schema"] == 1 and report["profile"] == approval["profile"] == "R4_POSTSTAGE"
            and report["state"] == "COLLECTED" and report["run_id"] == run_id and report["approval_sha256"] == capsule_sha
            and report["verified_pins"] == approval["release_pins_sha256"] == release_pin_sha
            and report["source"] == prior.FIXED_SOURCE and report["stage"] == str(r2.STAGING)
            and report["deployed"] == DEPLOYED and report["sid"] == approval["sid"] == r2.RUNNER_SID
            and report["session"] == approval["session"] == 0
            and int(approval["not_before_filetime"]) <= first["utc"] <= last["utc"] < int(approval["expires_filetime"]),
            "poststage approval, deployment identity or timing differs")
    c0 = snapshot["C3Audit"].copy()
    stop = c0.pop("c0_stop")
    require(stop is None, "fixed c0-role reported HOLD")
    wrapper_pid = report["wrapper_pid"]
    audit = [row for row in c0["rows"] if row["pid"] == wrapper_pid]
    require(len(audit) == 1, "fixed auditor missing")
    identity = [wrapper_pid, audit[0]["creation"]]
    prior.validate_census(c0, run_id, "c0", identity)
    env = prior.audit_env(snapshot)
    sample = prior.filetime_roundtrip(snapshot["SampleUtc"])
    census = raw["census"]
    require(env["boot_filetime"] == boot and first["uptime_ms"] <= env["uptime_ms"] <= last["uptime_ms"]
            and first["system_latest"] <= env["cursors"]["system"] <= last["system_latest"]
            and first["utc"] <= c0["began"] <= c0["ended"] <= sample <= census["began"] <= census["ended"]
            <= raw["event_began"] <= raw["event_ended"] <= last["utc"],
            "fixed and supplemental audit windows differ")
    reasons, advisory = supplemental_findings(raw, run_id, boot, identity, audit[0]["parent"], transport_hash)
    if snapshot["Conflicts"] != []:
        reasons.append("fixed host workload conflict")
    require(snapshot["Metrics"] and all(item["Status"] == 0 for item in snapshot["Metrics"]),
            "fixed host PerfMon evidence missing")
    return reasons, advisory, env


def check_gpu(gpu, binding_raw, files, boot, run_id, latest, new_cursors):
    require(gpu is not None and binding_raw is not None, "same-boot GPU and clock review pending")
    require(gpu["review_state"] == "PASS" and gpu["run_id"] == run_id and gpu["boot"] == boot
            and gpu["begin"] >= latest and gpu["end"] >= gpu["begin"]
            and all(gpu["cursors"][key] >= value for key, value in new_cursors.items())
            and gpu["new_major_events"] == [] and gpu["environment_rechecked"] is True
            and set(gpu["artifacts"]) == GPU_ROLES
            and len(set(gpu["artifacts"].values())) == len(GPU_ROLES)
            and all(name.startswith("gpu/") and name in files for name in gpu["artifacts"].values()),
            "GPU review identity, evidence or environment differs")
    binding = check_binding(binding_raw, gpu["hardware"])
    require(binding["boot_filetime"] == boot, "GPU binding comes from another boot")


def assess(bracket=None, transition=None, mapping=None, metadata=None, same_boot_raw=None, post=None, gpu=None,
           binding_raw=None, files=None):
    result = {"boundary": "UNKNOWN", "same_boot_residual": "UNKNOWN", "old_run_termination": "UNKNOWN",
              "old_run_result": "FAIL", "old_run_post": "NOT_OBSERVED", "old_run_recovery": "UNPROVEN",
              "poststage_process_gate": "HOLD", "unresolved_observations": [], "current_environment": "HOLD",
              "operator_recovery": "NOT_ASSESSED", "performance_health": "NOT_RUN", "authorization": "HOLD"}
    clock = {} if bracket is not None else None
    if clock is not None:
        result["boot_clock"] = clock
    try:
        result["boundary"] = transition_state(bracket, transition, mapping, metadata, files=files, clock=clock)
    except prior.ERRORS as exc:
        result["boundary_reason"] = "missing or inconsistent boot evidence"
        if clock is not None:
            clock.setdefault("reason", str(exc) if isinstance(exc, (ValueError, ET.ParseError)) else
                             "missing or malformed clock evidence")
    if result["boundary"] == "SAME_BOOT":
        try:
            prior.same_observation(same_boot_raw, bracket)
            result["same_boot_residual"] = r2.assess(same_boot_raw)["state"]
            result["old_run_termination"] = {"CLEAR": "NO_RESIDUAL_OBSERVED",
                "RESIDUAL": "RESIDUAL_OBSERVED", "UNKNOWN": "UNKNOWN"}[result["same_boot_residual"]]
        except prior.ERRORS:
            pass
        return result
    if result["boundary"] not in FULL:
        return result
    result["old_run_termination"] = "DIRECT_LIFETIMES_ENDED"
    result["same_boot_residual"] = "NOT_APPLICABLE"
    try:
        reasons, advisory, env = poststage(bracket, **post, transition=transition, files=files)
        result["unresolved_observations"] = [
            observation | {"boot": bracket[0]["filetime"], "boot_record": bracket[0]["record"],
                           "run_id": post["report"]["run_id"],
                           "observed_utc": [post["raw"]["census"][key] for key in ("began", "ended")]}
            for observation in advisory
        ]
        if reasons:
            result["current_findings"] = reasons
            return result
        result["poststage_process_gate"] = "CLEAR"
        check_gpu(gpu, binding_raw, files, env["boot_filetime"], post["report"]["run_id"], bracket[-1]["utc"], env["cursors"])
        result["current_environment"] = "PASS"
    except prior.ERRORS as exc:
        result["current_findings"] = [str(exc) if type(exc) is ValueError else "missing, malformed or unbound current evidence"]
    return result


def check_transition_history(history, transition):
    require(history["status"] == "READ" and history["oldest"] <= history["after"]
            and (history["after"], history["through"]) == (transition["system_after"], transition["system_through"])
            and all(transition.get(key) is None or transition[key] in history["xml"] for key in (
                "request_xml", "shutdown_xml", "previous_startup_xml", "startup_xml", "startup_type_xml")),
            "interpreted boot events do not match collected history")
    record = history["after"] - 1
    starts = []
    current, _ = prior.system_event(transition["startup_xml"], prior.BOOT_PROVIDER, 12, "StartTime")
    for xml in history["xml"]:
        system, _ = event_fields(xml)
        provider = system.find(NS + "Provider").attrib["Name"]
        event = int(system.findtext(NS + "EventID"))
        next_record = int(system.findtext(NS + "EventRecordID"))
        require(record < next_record <= history["through"], "event history order or cursor changed")
        record = next_record
        if (provider, event) == (prior.BOOT_PROVIDER, 12):
            starts.append(record)
        require((provider, event) != ("Microsoft-Windows-Eventlog", 104), "event log clear in transition range")
        if record > current:
            require((provider, event) not in (("Microsoft-Windows-Kernel-Power", 41), ("EventLog", 6008)),
                    "new startup includes unexpected shutdown evidence")
    require(starts == [history["after"], current], "previous startup is not consecutive")


def load_bundle(directory, manifest_sha):
    manifest = parse(prior.verified_file(directory / "manifest.json", manifest_sha))
    require(manifest["schema"] == 1 and manifest["kind"] in ("observed", "synthetic")
            and manifest["old_run_id"] == r2.OLD_RUN, "invalid R4 manifest")
    for pin_name in ("REFERENCE-PINS.tsv", "R4-RELEASE-PINS.tsv"):
        pin_bytes = prior.verified_file(PACKAGE / pin_name, manifest["pins"][pin_name])
        for line in pin_bytes.decode("ascii").splitlines()[1:]:
            fields = line.split("\t")
            name, size, digest = fields[:3]
            require(len(prior.verified_file(PACKAGE / name, digest)) == int(size), "tool pin size differs")
    require(manifest.get("windows_release_pin_sha256") == prior.digest((PACKAGE / "WINDOWS-FILE-PINS.tsv").read_bytes()),
            "Windows bundle pin manifest differs")
    files = manifest["files"]
    fixed = {"boot-before.json", "boot-after.json", "transition.json", "transition.raw.json",
             "boot-type-map.json", "kernel-boot-provider.json",
             "same-boot-r2.raw.json", "collection.json", "fixed.snapshot.json", "supplement.json",
             "resume-approval.json", "gpu-review.json", "adapter-binding.candidate.json"}
    require(all(name in fixed or (re.fullmatch(r"(?:gpu|startup)/[a-zA-Z0-9][a-zA-Z0-9_.-]*", name)
                and ".." not in name) for name in files), "unexpected bundle path")
    require(files.get("same-boot-r2.raw.json") != prior.ORIGINAL, "historical R2 cannot be used as fresh")
    data = {name: prior.verified_file(directory / name, digest) for name, digest in files.items()}

    def read(name):
        return parse(data[name]) if name in data else None

    transition = read("transition.json")
    if transition and transition["mode"] in ("planned_shutdown", "planned_restart"):
        check_transition_history(read("transition.raw.json"), transition)
    return manifest["kind"], dict(
        bracket=[read("boot-before.json"), read("boot-after.json")], transition=transition,
        mapping=read("boot-type-map.json"), metadata=data.get("kernel-boot-provider.json"),
        same_boot_raw=read("same-boot-r2.raw.json"),
        post=dict(report=read("collection.json"), snapshot=read("fixed.snapshot.json"), raw=read("supplement.json"),
                  approval_raw=data.get("resume-approval.json"), capsule_sha=manifest.get("approval_sha256"),
                  release_pin_sha=manifest.get("windows_release_pin_sha256"),
                  transport_hash=manifest.get("transport_command_sha256")),
                gpu=read("gpu-review.json"), binding_raw=data.get("adapter-binding.candidate.json"), files=data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--historical-r2", type=Path)
    mode.add_argument("--bundle", type=Path)
    parser.add_argument("--manifest-sha")
    args = parser.parse_args()
    if args.historical_r2:
        raw = prior.verified_file(args.historical_r2, prior.ORIGINAL)
        result = assess() | {"kind": "historical_r2", "raw_sha256": prior.ORIGINAL, "r2_original": r2.assess(parse(raw))}
    else:
        kind, inputs = load_bundle(args.bundle, args.manifest_sha)
        result = assess(**inputs) | {"kind": kind, "manifest_sha256": args.manifest_sha}
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (*prior.ERRORS, OSError) as exc:
        print(json.dumps({"authorization": "HOLD", "error": type(exc).__name__}), file=sys.stderr)
        sys.exit(2)
