"""Independent replay of C3 evidence. Never launches a monitored process."""
import argparse
from collections import defaultdict
import hashlib
from pathlib import Path
import sys
from xml.etree.ElementTree import ParseError

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit_hip_i3_load import audit_success, load_config
from hip_i3_b1_interface import audit_limited_gpu_probe, event_prefix, prepare_limited_gpu_probe
from hip_i3_c3_contract import (COMMON_RAW, FAULT, LIMITED, LIMITED_EXE, LIMITED_SETTINGS, LIVE_FILES, LIVE_PROFILES, MODEL, MODEL_BIN, MODEL_QUAL, MODEL_REF, MODEL_REF_SHA, OBS_EXEC, PID_PROFILES, ROOT,
                               PERIOD_MS, POST_MS, PRE_MS, HERE, WINDOWS_AUDIT_FILES, capsule, verify_c3_raw, verify_local_source_pins)
from hip_i3_c3_windows import (audit_synthetic_events, compare_snapshots, normalize_events,
                               validate_snapshot)
from hip_i3_contract import FULL, GIB, RUN, identity, integer, jsonl, keys, parse, pinned, require, windows_path, write_json
from hip_i3_live_adapter import CSV_NAMES, GAPS, Clock, check_adlx_identity, normalize
from hip_i3_events import SUFFIX
from hip_i3_monitor import filetime_roundtrip, read_source
from hip_i3_process_audit import CENSUS_VERSION, CensusHold, validate_census
from hip_i3_state import MONITOR_KEYS, validate_sample
from hip_i3_supervisor import (check_binding, check_model_pin, checked_handshake, limited_alloc, limited_ready,
                               model_arena_record, model_argv, model_capacity, model_qualification)

COMPLETION_FILES = {"supervisor.jsonl", "lifecycle.json", "provenance.json"}


def replay_ledger(rows, approval, digest, session=None):
    """Reconstruct C3 transitions from original ticks and input/signal ordering."""
    live = approval["profile"] in LIVE_PROFILES
    strict = approval["profile"] in PID_PROFILES
    limited = approval["profile"] == LIMITED
    model = approval["profile"] == MODEL
    deferred_pid = limited or model
    arena = None
    ram = None
    windows = session is not None
    audit_roles = {"pre", "post", "events"} if windows else set()
    event_cursors = None
    d, limits = approval["deadlines"], approval["limits"]
    pre = {"ram", "host", "adlx", "events"} if live else set(MONITOR_KEYS)
    start_set = pre | ({"pid_ram", "pid"} if strict else {"pid_ram"} if live else set())
    initial = start_set - {"pid"} if deferred_pid else start_set
    gaps = dict(GAPS) | {"monitor": d["monitor_gap_ms"]}
    requests, held, exits, samples, refs, first = {}, {}, {}, {}, {}, {}
    renewals, beats, errors, event_checks, named_events = [], [], [], [], []
    config = activate = spawn = ready = started = stop = child_exit = fault = None
    challenge = lease = None
    used = set()
    previous = 0

    def fresh(names, tick):
        return all(n in samples and 0 <= tick - samples[n] < gaps[n] for n in names)

    def allowed(tick):
        return (activate is not None and stop is None and child_exit is None
                and tick < (lease or activate["first_lease_deadline_ms"])
                and (spawn is None or (tick < spawn["wall_deadline_ms"]
                                        and (started is not None or tick < spawn["ready_deadline_ms"])))
                and (not beats or tick - beats[-1] < limits["heartbeat_ms"])
                and (not limited or started is None or "pid" in samples or tick - started < gaps["pid"])
                and (not model or arena is None or "pid" in samples or tick - arena["capture_ms"] < gaps["pid"])
                and fresh(samples, tick))

    for seq, row in enumerate(rows, 1):
        require(type(row["seq"]) is int and row["seq"] == seq, "C3 ledger sequence")
        t = previous = integer(row["ticks_ms"], previous, FULL, "C3 ledger tick")
        kind = row["kind"]
        if seq == 1:
            require(kind == "run_open", "C3 ledger head")
            continue
        if kind == "supervisor":
            require(activate is None and row["profile"] == approval["profile"] and row["scope"] == approval["scope"]
                    and row["approval_sha256"] == digest and row["run_id"] == approval["run_id"]
                    and row["prefix"] == event_prefix(approval["run_id"])
                    and row["first_lease_deadline_ms"] == t + d["lease_ms"], "C3 supervisor mismatched")
            identity(*row["supervisor"])
            activate = row
        elif kind == "config":
            require(config is None and allowed(t) and spawn is None, "late/repeated config")
            config = row
        elif kind == "challenge":
            require(config and allowed(t) and challenge is None and type(row["nonce"]) is str
                    and RUN.fullmatch(row["nonce"]) and row["nonce"] not in used
                    and row["deadline_ms"] == t + d["lease_ms"]
                    and (not renewals or t >= renewals[-1] + d["renew_ms"]), "invalid challenge")
            used.add(row["nonce"])
            challenge = row["deadline_ms"]
        elif kind == "lease":
            require(allowed(t) and challenge and t < challenge and row["deadline_ms"] == challenge
                    and (lease is None or challenge > lease), "late or duplicated renewal")
            lease, challenge = challenge, None
            renewals.append(t)
        elif kind == "sample":
            require(allowed(t), "sample after terminal edge or existing deadline")
            name = row["source"]
            require(name in (start_set - {"pid_ram"}), "wrong sample channel")
            require(fault is None or name != "ram", "RAM forwarding resumed after injected stall")
            lo = integer(row["capture_ms"], 0, t, "capture lo")
            hi = integer(row["capture_hi_ms"], lo, t, "capture hi")
            require(t - lo < gaps[name] and (name not in samples or (lo > samples[name] and hi - samples[name] < gaps[name])),
                    "sample capture gap")
            if name in MONITOR_KEYS or name == "pid":
                validate_sample("monitor" if name == "pid" else name, t, lo, row["values"], {},
                                gaps, limits, started is not None)
            samples[name] = lo
            if name == "ram":
                ram = row["values"]
            first.setdefault(name, hi)
            if live:
                key = name, integer(row["index"], 1, FULL, "CSV index")
                require(key not in refs, "reused raw record")
                refs[key] = row
                if name == "ram" and row.get("pid_ram") is True:
                    require("child" in held and lo >= spawn["ticks_ms"]
                            and ("pid_ram" not in samples or hi - samples["pid_ram"] < gaps["pid_ram"]),
                            "RAM PID timing")
                    samples["pid_ram"] = lo
                if name == "pid":
                    require("child" in held and lo >= spawn["ticks_ms"], "PID sample before child")
                    if model:
                        require(arena and lo >= arena["capture_ms"], "PID sample before model arena")
        elif kind == "spawn_requested":
            require(config and allowed(t) and lease and spawn is None and fresh(pre, t)
                    and (not live or all(samples[k] - first[k] >= PRE_MS for k in ("ram", "adlx")))
                    and row["wall_deadline_ms"] == t + limits["wall_ms"]
                    and row["ready_deadline_ms"] == t + d["ready_ms"], "spawn before pre-observation or wrong deadline")
            if model:
                model_capacity(ram)
            spawn = row
        elif kind == "model_arena":
            require(model and arena is None and started is not None and allowed(t), "unexpected model arena edge")
            captured = integer(row["capture_ms"], started, t, "model arena capture")
            integer(row["received_ms"], captured, t, "model arena receive")
            require(t - captured < gaps["pid"], "late model arena edge")
            arena = row
        elif kind == "process_requested":
            name = row["role"]
            require(name in {"child", *OBS_EXEC} and name not in requests
                    and (live or name == "child" or name in audit_roles) and (stop is None or name == "post"), "late or repeated process request")
            if name == "pre":
                require(windows and activate is None, "late Windows pre-audit")
            if name == "post":
                require(windows and child_exit and "pre" in exits, "early Windows post-audit")
            if name == "events" and not live:
                require(windows and "post" in exits, "early synthetic event audit")
            if name == "child":
                require(spawn and allowed(t) and (not windows or "pre" in exits), "child request without approved audit")
            if name == "pid":
                require(strict and "child" in held and (started is not None if deferred_pid else started is None)
                        and (not model or arena is not None) and allowed(t), "unapproved PID monitor")
            requests[name] = row
        elif kind == "process_held":
            name = row["role"]
            require(name in requests and name not in held, "unknown or duplicate handle")
            ident = identity(*row["identity"])
            require(ident not in held.values(), "duplicate held identity")
            held[name] = ident
        elif kind == "spawn":
            require(spawn and "child" in held and row["child"] == held["child"], "child spawn identity mismatch")
        elif kind in ("ready", "heartbeat", "start"):
            require(allowed(t) and lease and spawn and "child" in held and "child" not in exits and fresh(initial, t),
                    "signal without required profile coverage or before readiness")
            if kind == "ready":
                require(ready is None and row["child"] == held["child"], "ready identity mismatch")
                ready = row
            elif kind == "heartbeat":
                require(ready and (not beats or (started is not None and
                        d["heartbeat_interval_ms"] <= t - beats[-1] < limits["heartbeat_ms"])), "invalid heartbeat")
                beats.append(t)
            else:
                require(started is None and beats and rows[seq - 2]["kind"] == "heartbeat", "start ordering")
                if model:
                    model_capacity(ram)
                started = t
        elif kind == "fault_injected":
            require(approval["fault"] == FAULT and started is not None and allowed(t) and fault is None
                    and row["source"] == "ram" and row["method"] == "forwarding-stall"
                    and t >= started + 1500, "invalid injected fault")
            fault = t
        elif kind == "stop":
            require(stop is None and child_exit is None and row["reason"]
                    and row["grace_deadline_ms"] == t + d["grace_ms"]
                    and row["exit_deadline_ms"] == row["grace_deadline_ms"] + d["exit_confirm_ms"], "stop deadline")
            if fault is not None:
                require(t >= samples["ram"] + d["ram_gap_ms"], "stop before injected RAM timeout")
            stop = row
        elif kind == "process_exit":
            name = row["role"]
            require(name in held and name not in exits and row["identity"] == held[name]
                    and row["handle_closed"] is True and row["identity_confirmed"] is True, "process exit identity")
            code = integer(row["code"], -(1 << 31), (1 << 32) - 1, "process exit code")
            exits[name] = {"identity": held[name], "code": code, "handle_closed": True, "identity_confirmed": True}
        elif kind == "exit":
            require(child_exit is None and "child" in exits and row["child"] == held["child"]
                    and row["code"] == exits["child"]["code"]
                    and row["from_phase"] == ("stopping" if stop else "running"), "wrong child exit observation")
            if deferred_pid:
                require(stop is None and allowed(t) and fresh(start_set, t), "qualified PID GPU evidence missing at exit")
            child_exit = row
        elif kind == "stop_set":
            require(stop and "child" in held and "child" not in exits and not event_checks,
                    "stop did not target the held child")
            event_checks.append(t)
        elif kind in ("operator_required", "audit_error", "process_error", "late_process",
                      "stop_latched", "terminate", "monitor_terminate"):
            errors.append(kind)
        elif kind == "synthetic_event_audit":
            require(windows and not live and "events" in exits and event_cursors is None,
                    "unexpected synthetic event audit")
            event_cursors = row["cursors"]
        elif kind == "named_events":
            present = row["present"]
            expected_codes = dict.fromkeys(SUFFIX, 0 if present else 2)
            require(windows and row["session"] == session and type(present) is bool and present == (not named_events)
                    and ((activate is None and not named_events) or (child_exit and named_events and audit_roles <= set(exits)
                         and set(held) == set(exits) and seq == len(rows)))
                    and type(row["results"]) is dict and row["results"] == expected_codes
                    and all(type(code) is int for code in row["results"].values()), "named-event probe results or order")
            named_events.append(present)
        else:
            raise ValueError(f"unknown C3 ledger event: {kind}")
    require(not windows or (named_events == [True, False] and audit_roles <= set(exits)
                            and all(exits[role]["code"] == 0 for role in audit_roles)
                            and (live or event_cursors is not None)), "Windows safety audit or named-event evidence missing")
    require(config and activate and spawn and ready and started is not None and child_exit and not errors
            and set(requests) == set(held) == set(exits), "incomplete timeline or worker/handle closure")
    require(held["child"][0] != activate["supervisor"][0] and held["child"][1] >= activate["supervisor"][1],
            "child/supervisor identity order")
    return {"own": activate["supervisor"], "child": held["child"], "spawn_ms": spawn["ticks_ms"],
            "exit_ms": child_exit["ticks_ms"], "actual_exit": child_exit["code"],
            "elapsed_ms": child_exit["ticks_ms"] - spawn["ticks_ms"], "wall_deadline_ms": spawn["wall_deadline_ms"],
            "start_ms": started, "ready_ms": ready["ticks_ms"], "lease_deadline_ms": lease,
            "last_beat_ms": beats[-1], "config_sha256": config["sha256"], "stop": stop,
            "terminate": None, "faults": errors,
            "sample_deadline_ms": min(samples[n] + gaps[n] for n in start_set),
            "renewals": renewals, "beats": beats, "refs": refs, "held": held, "exits": exits, "fault": fault,
            "stop_sets": event_checks, "process_requests": requests, "synthetic_event_cursors": event_cursors,
            "model_arena": arena}


def audit_driver(directory, approval, evidence, config):
    file = directory / "driver.jsonl"
    with file.open("rb") as log:
        lines = log.readline(32769), log.readline(32769)
    checked_handshake(lines, config, evidence["child"], evidence["spawn_ms"], evidence["ready_ms"])
    rows = jsonl(file)
    last = evidence["spawn_ms"]
    consumed = []
    for seq, row in enumerate(rows, 1):
        require(type(row["schema"]) is int and row["schema"] == 1
                and type(row["seq"]) is int and row["seq"] == seq, "fixture record sequence")
        stamp = last = integer(row["ticks_ms"], last, evidence["exit_ms"], "fixture tick")
        if row["kind"] == "heartbeat_consumed":
            keys(row, {"seq", "schema", "kind", "ticks_ms"}, "heartbeat consumption")
            require(evidence["start_ms"] <= stamp and any(0 <= stamp - tick < config["heartbeat_ms"]
                    for tick in evidence["beats"]), "heartbeat consumption lacks signal")
            if consumed:
                require(0 < stamp - consumed[-1] < config["heartbeat_ms"], "missing downstream heartbeat")
            consumed.append(stamp)
    require(consumed and consumed[0] - evidence["start_ms"] < config["heartbeat_ms"]
            and last - consumed[-1] < config["heartbeat_ms"]
            and (directory / "child.stdout.log").read_bytes().splitlines() == [b"fixture start"]
            and not (directory / "child.stderr.log").stat().st_size, "fixture output mismatch")
    if approval["fault"] == FAULT:
        stop = evidence["stop"]
        kinds = ["limits", "driver_ready"] + ["heartbeat_consumed"] * len(consumed) + ["stopped", "driver_end"]
        require([r["kind"] for r in rows] == kinds and stop and evidence["fault"] is not None
                and stop["reason"] == "monitor missing or stale: pid_ram,ram" and len(evidence["stop_sets"]) == 1
                and stop["ticks_ms"] <= rows[-2]["ticks_ms"] <= evidence["exit_ms"] < stop["grace_deadline_ms"]
                and evidence["actual_exit"] == 2 and type(rows[-1]["exit_code"]) is int
                and rows[-1]["exit_code"] == 2 and evidence["last_beat_ms"] <= stop["ticks_ms"], "fault stop evidence")
    else:
        require([r["kind"] for r in rows] == ["limits", "driver_ready"] + ["heartbeat_consumed"] * len(consumed)
                + ["driver_end"], "unexpected fixture record")
        audit_success(evidence, rows, config)
        require(last - consumed[0] >= PERIOD_MS and last - consumed[0] < PERIOD_MS + 1000
                and len([tick for tick in evidence["renewals"][1:] if tick >= evidence["start_ms"]]) >= 5
                and len(consumed) >= 6, "periodic lease or bounded-duration evidence missing")
    return len(consumed)


def audit_limited_driver(directory, approval, run):
    path = directory / "child.stdout.log"
    lines = path.read_bytes().splitlines(keepends=True)
    rows = jsonl(path)
    require(len(rows) == 7 and [r["phase"] for r in rows[-2:]] == ["post_free", "probe_end"]
            and not (directory / "child.stderr.log").stat().st_size, "incomplete limited probe log")
    limited_ready(lines[0], run["child"], run["spawn_ms"], run["ready_ms"])
    alloc = limited_alloc(lines[:5], run["start_ms"], run["exit_ms"])
    end = integer(rows[5]["ticks_ms"], alloc + LIMITED_SETTINGS["hold_ms"], run["exit_ms"], "probe free tick")
    integer(rows[6]["ticks_ms"], end, run["exit_ms"], "probe completion tick")
    pid_request = run["process_requests"]["pid"]
    require(alloc <= pid_request["ticks_ms"] and run["start_ms"] < run["lease_deadline_ms"]
            and run["exit_ms"] < min(run["wall_deadline_ms"], run["lease_deadline_ms"]),
            "limited process request or deadline mismatch")
    pid_rows = [row for (name, _), row in run["refs"].items() if name == "pid"]
    require(pid_rows and all(pid_request["ticks_ms"] <= row["capture_ms"] for row in pid_rows)
            and any(row["capture_hi_ms"] < end for row in pid_rows),
            "no identity-qualified WDDM capture wholly within the allocation window")
    pre, _ = audit_windows(directory, approval, run, live=True)
    request = prepare_limited_gpu_probe(
        LIMITED_SETTINGS | {"run_id": approval["run_id"]}, str(LIMITED_EXE),
        observed_binding_bytes=(directory / "adapter-binding.json").read_bytes(),
        observed_boot_start_filetime=pre["boot_filetime"], observed_node_count=rows[2]["node_count"],
        available_ram_bytes=rows[3]["avail_phys"], available_commit_bytes=rows[3]["avail_commit"],
    )
    require(run["process_requests"]["child"]["argv"] == request["argv"], "limited probe argv differs from approval")
    result = audit_limited_gpu_probe(
        rows, expected_pid=run["child"][0], expected_creation_ft=run["child"][1],
        expected_bdf=LIMITED_SETTINGS["gpu_binding"]["hip_bdf"],
        alloc_bytes=LIMITED_SETTINGS["alloc_bytes"], exit_code=run["actual_exit"],
    )
    consumed = result["heartbeat_consumed"]
    require(2 <= consumed <= len(run["beats"]) and any(t > alloc for t in run["beats"])
            and any(t > run["start_ms"] for t in run["renewals"]), "limited probe heartbeat or renewal evidence")
    return consumed


def audit_model_driver(directory, approval, run, config):
    from model_load_audit import audit

    file = directory / "driver.jsonl"
    with file.open("rb") as stream:
        first = stream.readline(32769), stream.readline(32769)
    checked_handshake(first, config, run["child"], run["spawn_ms"], run["ready_ms"], native=True)
    check_model_pin(parse((directory / "model-pin.json").read_bytes()))
    pre, _ = audit_windows(directory, approval, run, live=True)
    model_qualification(approval, (directory / "adapter-binding.json").read_bytes(), pre["boot_filetime"],
                        (directory / MODEL_QUAL.name).read_bytes())

    raw_lines = file.read_bytes().splitlines(keepends=True)
    rows = jsonl(file)
    arena = run["model_arena"]
    index = integer(arena["driver_seq"], 1, len(rows), "model arena driver sequence")
    require(model_arena_record(rows[index - 1]) and rows[index - 1]["ticks_ms"] == arena["capture_ms"]
            and hashlib.sha256(raw_lines[index - 1]).hexdigest() == arena["row_sha256"], "model arena ledger/raw mismatch")
    require(all(run["start_ms"] <= r["ticks_ms"] <= run["exit_ms"] for r in rows[2:])
            and run["actual_exit"] == 0 and run["exit_ms"] < min(run["lease_deadline_ms"], run["wall_deadline_ms"]),
            "model records or exit outside supervised interval")
    args = model_argv(approval, ROOT / approval["run_id"])
    require(run["process_requests"]["child"]["argv"] == args and
            all(windows_path(r["path"]).parent == MODEL_BIN for r in rows if r["kind"] == "module"),
            "unapproved model argv or loaded module path")
    reference = (HERE / MODEL_REF.name).read_bytes()
    require(hashlib.sha256(reference).hexdigest() == MODEL_REF_SHA, "reference digest changed")
    placement = audit(rows, parse(reference), config, args[1], "none")
    require(placement["status"] == "PLACEMENT_PASS", f'model placement: {placement["errors"]}')
    last_tensor = max(r["ticks_ms"] for r in rows if r["kind"] == "tensor")
    pid_request = run["process_requests"]["pid"]["ticks_ms"]
    require(arena["ticks_ms"] <= pid_request and any(
        pid_request <= row["capture_ms"] <= row["capture_hi_ms"] < last_tensor
        for (name, _), row in run["refs"].items() if name == "pid"), "no qualified PID sample during model residency")
    return placement


def audit_windows(directory, approved, run, *, live):
    before = parse((directory / "pre.stdout.log").read_bytes())
    after = parse((directory / "post.stdout.log").read_bytes())
    if approved["profile"] == MODEL:
        require(all(row["Startup"]["CimStatus"] == row["Pagefiles"]["Status"] == "NotRequested"
                    and row["Startup"]["LastBootUpTimeSource"] == "Kernel-General/12.StartTime"
                    for row in (before, after)), "model boot audit used an unapproved source")
    pre = validate_snapshot(before, approved["run_id"], "pre", run["own"], run["held"]["pre"], wrapper=run["wrapper"])
    post = validate_snapshot(after, approved["run_id"], "post", run["own"], run["held"]["post"],
                             run["held"]["events"] if live else None, wrapper=run["wrapper"])
    compare_snapshots(pre, post)
    if not live:
        cursors = audit_synthetic_events(jsonl(directory / "events.jsonl"), pre, post)
        require(cursors == run["synthetic_event_cursors"], "synthetic event audit differs from ledger")
    return pre, post


def recovery_status(name, baseline, after, exited):
    def in_band(row):
        before = baseline["values"]
        values = row["values"]
        if name == "ram":
            return (row["proof"]["used"] <= baseline["proof"]["used"] + 128 * (1 << 20)
                    and values["commit"] <= before["commit"] + 128 * (1 << 20)
                    and values["available"] >= 16 * GIB and values["limit"] - values["commit"] >= 4 * GIB)
        if name == "host":
            return all(values[key] <= before[key] + 4 * GIB for key in ("shared", "dedicated"))
        # Get-RamGpuRecovery passes the configured 128 directly to the native ADLX MB column.
        return values["vram"] <= before["vram"] + 128

    if not after:
        return dict(post_coverage=False, final_recovery=False, sustained_recovery=False)
    coverage = (after[0]["capture_hi_ms"] - exited < GAPS[name]
                and after[-1]["capture_lo_ms"] - after[0]["capture_hi_ms"] >= POST_MS
                and all(b["capture_hi_ms"] - a["capture_lo_ms"] < GAPS[name] for a, b in zip(after, after[1:])))
    suffix_start = None
    for row in after:
        if not in_band(row):
            suffix_start = None
        elif suffix_start is None:
            suffix_start = row["capture_hi_ms"]
    final = suffix_start is not None
    sustained = coverage and final and after[-1]["capture_lo_ms"] - suffix_start >= POST_MS
    return dict(post_coverage=coverage, final_recovery=final, sustained_recovery=sustained)


def audit_live(directory, approved, run, session):
    binding = check_binding((directory / "adapter-binding.json").read_bytes(), approved["hardware"])
    pre, post = audit_windows(directory, approved, run, live=True)
    require(binding["boot_filetime"] == pre["boot_filetime"], "adapter binding belongs to a different OS boot")
    raw = {}
    source_names = CSV_NAMES | {"events": "events.jsonl"}
    strict = approved["profile"] in PID_PROFILES
    if not strict:
        del source_names["pid"]
    require(set(run["exits"]) == {"pre", "post", "child", *source_names}
            and all(data["code"] == 0 for name, data in run["exits"].items() if name != "child"), "monitor process exit")
    for name, file in source_names.items():
        path = directory / file
        payload = path.read_bytes()
        if name == "events":
            lines = payload.splitlines(keepends=True)
            raw[name] = list(zip(jsonl(path), (hashlib.sha256(line).hexdigest() for line in lines)))
            header = b""
        else:
            raw[name] = read_source(path, ())
            header = payload.partition(b"\n")[0] + b"\n"
        raw[name] = (payload, raw[name], len(header), hashlib.sha256(header).hexdigest() if header else None)

    anchors = []
    clock = Clock()
    for anchor in jsonl(directory / "clock.jsonl"):
        clock.add(anchor)
        anchors.append(anchor)
    counts, offsets, groups = defaultdict(int), {}, defaultdict(list)
    cursors = pre["cursors"]
    refs = dict(run["refs"])
    previous_anchor = 0
    for meta in jsonl(directory / "monitor-evidence.jsonl"):
        name, idx = meta["source"], meta["index"]
        payload, rows, header_size, header_sha = raw[name]
        counts[name] += 1
        require(idx == counts[name] and type(idx) is int and idx <= len(rows)
                and meta["producer"] == run["held"][name] and meta["header_sha256"] == header_sha,
                "raw record or producer mismatch")
        offset = integer(meta["offset"], offsets.get(name, header_size), offsets.get(name, header_size), "row offset")
        length = integer(meta["bytes"], 1, len(payload) - offset, "row length")
        offsets[name] = offset + length
        row, digest = rows[idx - 1]
        require(hashlib.sha256(payload[offset:offset + length]).hexdigest() == digest == meta["row_sha256"],
                "monitor row hash mismatch")
        previous_anchor = integer(meta["anchor"], max(1, previous_anchor), len(anchors), "record anchor")
        clock.last = anchors[previous_anchor - 1]
        received = integer(meta["received_ms"], clock.last["hi"], clock.last["hi"] + 1000, "receive tick")
        if meta["visible_after_ms"] is not None:
            integer(meta["visible_after_ms"], 0, received, "visibility lower bound")
        require(meta["missing"] is None and meta["flush_ms"] is None, "missing or unsupported live monitor evidence")
        if name == "events":
            mapped = normalize_events(row, clock, cursors, received)
            cursors = mapped["proof"]["cursors"]
            require(not mapped["proof"]["major"], "major GPU/OS event present")
        else:
            mapped = normalize(name, row, clock, approved, run["child"], received)
        require(all(meta[k] == value for k, value in mapped.items()), "normalized monitor evidence differs")
        if name == "adlx":
            check_adlx_identity(row, approved["hardware"])
            require(mapped["proof"]["windows_session_id"] == session, "foreign ADLX session")
        lo, hi, values, proof = (mapped[k] for k in ("capture_lo_ms", "capture_hi_ms", "values", "proof"))
        require(lo + 100 >= run["process_requests"][name]["ticks_ms"], "monitor capture predates its process")
        if groups[name]:
            prior = groups[name][-1]
            require(0 < lo - prior["capture_lo_ms"] and hi - prior["capture_lo_ms"] < GAPS[name],
                    "raw monitor capture gap")
            if name == "adlx":
                require(all(proof[key] > prior["proof"][key] for key in ("adlx_timestamp_ms", "elapsed_ms")),
                        "ADLX clock regression or repeat")
        groups[name].append(mapped)
        if name == "ram":
            floor = 4 * GIB if run["start_ms"] <= lo < run["exit_ms"] else 16 * GIB
            phase = proof["phase"]
            if lo < run["start_ms"]:
                require(phase != "Post", "RAM post phase before start")
            if lo >= run["exit_ms"]:
                require(phase == "Post", "non-post RAM after confirmed exit")
            if phase == "Running":
                require(hi >= run["spawn_ms"] and lo < run["exit_ms"], "RAM process record outside child lifetime")
            require(values["available"] >= floor and values["limit"] - values["commit"] >= 4 * GIB,
                    "raw RAM/commit floor")
        ledger = refs.pop((name, idx), None)
        if ledger is not None:
            require(ledger["row_sha256"] == digest and ledger["capture_ms"] == lo and ledger["capture_hi_ms"] == hi
                    and ledger["values"] == values and received <= ledger["ticks_ms"]
                    and (name != "ram" or ledger.get("pid_ram", False) == (proof["phase"] == "Running")),
                    "supervisor sample differs from raw record")
    require(not refs and all(counts[n] == len(rows) and offsets[n] == len(payload)
                            for n, (payload, rows, _, _) in raw.items()), "missing or unused raw monitor evidence")
    require(all(cursors[k] >= value for k, value in post["cursors"].items()), "post event range incomplete")
    recovery = {}
    for name in ("ram", "host", "adlx"):
        before = [r for r in groups[name] if r["capture_hi_ms"] < run["spawn_ms"]]
        after = [r for r in groups[name] if r["capture_lo_ms"] >= run["exit_ms"]]
        require(before, f"{name} baseline missing")
        if name in ("ram", "adlx"):
            require(run["spawn_ms"] - before[0]["capture_hi_ms"] >= PRE_MS, "pre observation too short")
        recovery[name] = recovery_status(name, before[-1], after, run["exit_ms"])
    status = parse((directory / "ram-monitor.json").read_bytes())
    require(status["RunId"] == approved["run_id"] and status["MonitorPid"] == run["held"]["ram"][0]
            and status["StopReason"] == "PostWindowComplete" and status["TargetId"] == run["child"][0]
            and filetime_roundtrip(status["TargetStartUtc"]) == run["child"][1]
            and status["Error"] is None and status["AttachError"] is None
            and status["NativeFailures"] == status["ProcessFailures"] == 0 and status["TotalSamples"] == counts["ram"]
            and status["StopwatchFrequency"] == anchors[0]["frequency"], "RAM sampler did not complete")
    return dict(counts), recovery


def failed_process_audit(directory, manifest, provenance, lifecycle, approved):
    """Explain closed raw audit evidence for a failed run without accepting its ledger."""
    report = {}
    closed = lifecycle["processes"]
    for role in ("pre", "post"):
        name = f"{role}.stdout.log"
        if name not in manifest or manifest[name]["bytes"] == 0:
            report[role] = {"state": "MISSING" if role in closed else "NOT_OBSERVED"}
            continue
        try:
            snapshot = parse((directory / name).read_bytes())
            if "C3Audit" not in snapshot:
                raise CensusHold("MISSING", "native census absent")
            record = closed[role]
            require(record["identity_confirmed"] is True and record["code"] == 0, "audit closure not confirmed")
            events = closed.get("events") if role == "post" and approved["profile"] in LIVE_PROFILES else None
            if events is not None:
                require(events["identity_confirmed"] is True, "event worker closure not confirmed")
            validate_census(snapshot["C3Audit"], approved["run_id"], role, identity(*record["identity"]),
                            owner=identity(*provenance["supervisor"]), wrapper=identity(*provenance["wrapper"]),
                            event_worker=None if events is None else identity(*events["identity"]))
        except CensusHold as exc:
            report[role] = {"state": exc.state, "reason": str(exc)}
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
            report[role] = {"state": "REJECTED"}
        else:
            report[role] = {"state": "CLEAR"}
    return report



def replay(directory, approval, digest, manifest):
    result = {"status": "FAIL", "profile": approval.get("profile"), "model": "HOLD",
              "pid_gpu": "not_applicable" if approval.get("profile") == "live-host-only" else "unverified"}
    try:
        offline = approval["scope"] == "c3-offline-mock"
        capsule(approval, approval["profile"], approval["run_id"], offline=offline)
        if not offline:
            verify_local_source_pins(approval)
        verify_c3_raw(directory, manifest, COMPLETION_FILES)
        provenance = parse((directory / "provenance.json").read_bytes())
        expected = {"source": approval["source"], "pins": approval["pins"], "profile": approval["profile"],
                    "binding": approval["hardware"], "approval_sha256": digest, "run_id": approval["run_id"],
                    "census_version": CENSUS_VERSION, "approval_schema": approval["schema"]}
        require(expected.keys() <= provenance.keys() and all(provenance[k] == value for k, value in expected.items()), "execution provenance mismatch")
        lifecycle = parse((directory / "lifecycle.json").read_bytes())
        if lifecycle["unconfirmed"] or lifecycle["pending"] or lifecycle["worker_pending"]:
            return result | {"status": "UNCONFIRMED", "reason": "worker or process exit unconfirmed"}
        if lifecycle["candidate_complete"] is not True or lifecycle["forced"] != []:
            if not offline:
                result["process_audit"] = failed_process_audit(directory, manifest, provenance, lifecycle, approval)
            raise ValueError("supervisor reported incomplete")
        live = approval["profile"] in LIVE_PROFILES
        if not offline and not WINDOWS_AUDIT_FILES <= set(manifest):
            raise CensusHold("MISSING", "required Windows audit artifacts absent")
        required = set(COMMON_RAW) | (set() if offline else WINDOWS_AUDIT_FILES)
        if live:
            roles = {"ram", "host", "adlx", "events", "pre", "post"}
            if approval["profile"] in PID_PROFILES:
                roles.add("pid")
                required.add("resources.csv")
            required |= LIVE_FILES | {"adapter-binding.json"} | {f"{role}.{stream}.log" for role in roles for stream in ("stdout", "stderr")}
        if approval["profile"] == LIMITED:
            required.remove("driver.jsonl")
        if approval["profile"] == MODEL:
            required |= {MODEL_QUAL.name, "model-pin.json"}
        require(set(manifest) == required, "unexpected or missing profile artifacts")
        if live:
            require(not offline, "live fixture replay is not an approved live performance result")
        rows = jsonl(directory / "supervisor.jsonl")
        session = integer(provenance["session"], 0, (1 << 32) - 1, "Windows session") if not offline else None
        require(not offline or provenance["session"] is None, "offline mock named a native session")
        run = replay_ledger(rows, approval, digest, session)
        require(run["exits"] == lifecycle["processes"]
                and provenance["supervisor"] == run["own"], "process closure or identity differs from ledger")
        wrapper = provenance["wrapper"]
        if offline:
            require(wrapper is None, "offline mock named a native wrapper")
        else:
            require(type(wrapper) is list and len(wrapper) == 2, "missing native wrapper identity")
            run["wrapper"] = identity(*wrapper)
        config = load_config(directory, approval, run)
        if approval["profile"] == MODEL:
            result["placement"] = audit_model_driver(directory, approval, run, config)
            consumptions = None  # B1 emits guard checks and lease state, without a consumption count.
        elif approval["profile"] == LIMITED:
            consumptions = audit_limited_driver(directory, approval, run)
        else:
            consumptions = audit_driver(directory, approval, run, config)
        if live:
            counts, recovery = audit_live(directory, approval, run, session)
            result["recovery"] = recovery
            require(all(all(item.values()) for item in recovery.values()), "live recovery criteria not met")
            status = "LIVE_HOST_STOP_PASS" if approval["fault"] == FAULT else (
                "LIVE_HOST_ONLY_PASS" if approval["profile"] == "live-host-only" else
                "LIVE_LIMITED_GPU_PASS" if approval["profile"] == LIMITED else
                "LIVE_MODEL_LOAD_EXPERIMENT_PASS" if approval["profile"] == MODEL else "LIVE_STRICT_PASS")
            return result | {"status": status, "model": "LOAD_ONLY_COMPLETE" if approval["profile"] == MODEL else "HOLD",
                             "monitor_source": "live", "pid_gpu": (
                "verified" if approval["profile"] in PID_PROFILES else "not_applicable"),
                "samples": counts, "heartbeat_consumed": consumptions}
        if not offline:
            require(set(run["exits"]) == {"pre", "post", "events", "child"}, "synthetic audit process inventory")
            audit_windows(directory, approval, run, live=False)
            result["windows_safety_audit"] = "verified"
        return result | {"status": "MOCK_PERIODIC_PASS" if offline else "SYNTHETIC_PERIODIC_PASS",
                         "monitor_source": "synthetic", "heartbeat_consumed": consumptions,
                         "renewals_after_start": sum(t >= run["start_ms"] for t in run["renewals"][1:])}
    except CensusHold as exc:
        return result | {"process_audit": {"state": exc.state}, "reason": str(exc)}
    except (OSError, ValueError, KeyError, TypeError, IndexError, ArithmeticError, AttributeError, ParseError) as exc:
        return result | {"reason": str(exc)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("approval", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("result", type=Path)
    parser.add_argument("--approval-sha", required=True)
    args = parser.parse_args(argv)
    pinned(args.approval, args.approval_sha)
    report = replay(args.raw, parse(args.approval.read_bytes()), args.approval_sha, parse(args.manifest.read_bytes()))
    write_json(args.result, report)
    return int(not report["status"].endswith("_PASS"))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
