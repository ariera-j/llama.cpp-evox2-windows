"""Replay the outside evidence and invoke the fixed B1 placement auditor."""
import argparse
from pathlib import Path
import re
import subprocess
import sys

from hip_i3_contract import (B1, BASE_RAW, FULL, GIB, MODEL_RAW, capacity, identity, integer, jsonl,
                            keys, parse, pinned, require, validate_approval, verify_raw, windows_path, write_json)
from hip_i3_b1_interface import check_b1_ready
from hip_i3_monitor import audit_monitor
from hip_i3_state import MONITOR_KEYS, validate_sample


def audit_ledger(rows, approval, approval_hash):
    d, limits = approval["deadlines"], approval["limits"]
    head = rows[0]
    require(head["kind"] == "supervisor" and head["approval_sha256"] == approval_hash
            and head["run_id"] == approval["run_id"] and head["scope"] == approval["scope"]
            and head["prefix"] == "Local\\Evox2I3Load-" + approval["run_id"], "supervisor identity or approval mismatch")
    own = identity(*head["supervisor"])
    first_deadline = head["first_lease_deadline_ms"]
    require(0 < first_deadline - head["ticks_ms"] <= d["lease_ms"], "invalid initial lease deadline")
    lease, challenge, config, spawn, ready, start, beat, stop, kill, exit_row = (None,) * 10
    samples, used = {}, set()
    gaps = {name: d[name + "_gap_ms"] for name in MONITOR_KEYS}
    previous = head["ticks_ms"]
    faults = []
    stop_set = False
    for seq, row in enumerate(rows, 1):
        t = integer(row["ticks_ms"], previous, FULL, "supervisor ticks")
        require(type(row["seq"]) is int and row["seq"] == seq, "supervisor sequence mismatch")
        previous = t
        kind = row["kind"]
        require(exit_row is None, "unexpected record after child exit")
        if seq == 1:
            continue
        if kind == "config":
            require(config is None and spawn is None and t < first_deadline, "late or repeated config")
            config = row
        elif kind == "challenge":
            require(stop is None and challenge is None and t < (lease or first_deadline)
                    and row["nonce"] not in used and row["deadline_ms"] == t + d["lease_ms"], "invalid challenge")
            challenge = row
            used.add(row["nonce"])
        elif kind == "lease":
            require(stop is None and challenge is not None and t < min(lease or first_deadline, challenge["deadline_ms"])
                    and row["deadline_ms"] == challenge["deadline_ms"], "late or unissued renewal")
            lease = row["deadline_ms"]
            challenge = None
        elif kind == "sample":
            require(stop is None, "sample after stop")
            name, captured = row["source"], row["capture_ms"]
            validate_sample(name, t, captured, row["values"], samples, gaps, limits, start is not None)
            samples[name] = captured
        elif kind in ("spawn", "ready", "heartbeat", "start"):
            channels = ("ram", "adlx") if kind == "spawn" and approval["scope"] == "model" else ("ram", "monitor", "adlx")
            require(stop is None and config is not None and lease is not None and t < lease
                    and all(0 <= t - samples.get(name, -FULL) < gaps[name]
                            for name in channels), "liveness or monitor gate failed")
            if kind == "spawn":
                child = identity(*row["child"])
                require(spawn is None and child[0] != own[0] and child[1] >= own[1]
                        and row["wall_deadline_ms"] == t + limits["wall_ms"]
                        and row["ready_deadline_ms"] == t + d["ready_ms"], "invalid child spawn or deadline")
                spawn = row
                continue
            require(spawn is not None and t < spawn["wall_deadline_ms"], "signal outside wall deadline")
            if start is None:
                require(t < spawn["ready_deadline_ms"], "readiness deadline exceeded")
            if kind == "ready":
                require(ready is None and row["child"] == spawn["child"], "ready PID/FILETIME mismatch")
                ready = row
            elif kind == "heartbeat":
                require(ready is not None and (beat is None or (start and 0 < t - beat < limits["heartbeat_ms"])),
                        "invalid downstream heartbeat")
                beat = t
            else:
                require(start is None and beat is not None and rows[seq - 2]["kind"] == "heartbeat",
                        "invalid start sequence")
                start = row
        elif kind == "stop":
            require(stop is None and isinstance(row["reason"], str) and row["reason"]
                    and row["grace_deadline_ms"] == t + d["grace_ms"]
                    and row["exit_deadline_ms"] == row["grace_deadline_ms"] + d["exit_confirm_ms"],
                    "invalid stop or cleanup deadline")
            stop = row
        elif kind == "stop_set":
            require(stop is not None and spawn is not None and not stop_set and kill is None
                    and t < stop["grace_deadline_ms"], "invalid stop event delivery")
            stop_set = True
        elif kind == "terminate":
            require(spawn is not None and stop_set and kill is None and row["child"] == spawn["child"]
                    and stop["grace_deadline_ms"] <= t < stop["exit_deadline_ms"], "invalid forced termination")
            kill = row
        elif kind == "exit":
            require(spawn is not None and row["child"] == spawn["child"], "exit PID/FILETIME mismatch")
            expected_phase = "confirming" if kill else "stopping" if stop else "running" if start else "ready"
            require(row["from_phase"] == expected_phase, "exit phase mismatch")
            integer(row["code"], -(1 << 31), (1 << 32) - 1, "actual process exit code")
            exit_row = row
        elif kind in ("operator_required", "supervisor_error"):
            faults.append(kind)
        else:
            raise ValueError(f"unknown supervisor event {kind}")
    require(exit_row is not None, "child exit unconfirmed")
    elapsed = exit_row["ticks_ms"] - spawn["ticks_ms"]
    if stop:
        require(stop_set and exit_row["ticks_ms"] < stop["exit_deadline_ms"],
                "child stop delivery or timely exit unconfirmed")
    return {"own": own, "child": spawn["child"], "spawn_ms": spawn["ticks_ms"],
            "exit_ms": exit_row["ticks_ms"], "actual_exit": exit_row["code"], "elapsed_ms": elapsed,
            "wall_deadline_ms": spawn["wall_deadline_ms"], "start_ms": start["ticks_ms"] if start else None,
            "lease_deadline_ms": lease, "last_beat_ms": beat, "config_sha256": config["sha256"],
            "stop": stop, "terminate": kill, "faults": faults, "sample_ticks": samples,
            "sample_deadline_ms": min((tick + gaps[name] for name, tick in samples.items()), default=0)}


def audit_success(evidence, rows, config):
    require(evidence["start_ms"] is not None and evidence["actual_exit"] == 0 and
            evidence["stop"] is None and evidence["terminate"] is None and not evidence["faults"],
            "unsuccessful or incomplete supervision")
    require(evidence["exit_ms"] < evidence["wall_deadline_ms"]
            and evidence["elapsed_ms"] < config["wall_ms"], "supervisor wall timeout")
    require(evidence["exit_ms"] < evidence["lease_deadline_ms"] and
            evidence["exit_ms"] - evidence["last_beat_ms"] < config["heartbeat_ms"], "lease expired before exit")
    require(evidence["exit_ms"] < evidence["sample_deadline_ms"], "monitor expired before exit")
    require(rows[-1]["kind"] == "driver_end" and type(rows[-1]["exit_code"]) is int
            and rows[-1]["exit_code"] == evidence["actual_exit"], "driver_end differs from actual exit")
    claimed = [r for r in rows if r["kind"] == "driver_ready"]
    require(len(claimed) == 1 and identity(claimed[0]["pid"], claimed[0]["process_start_100ns"]) ==
            evidence["child"], "driver_ready differs from observed child")
    tick = evidence["spawn_ms"]
    for row in rows:
        tick = integer(row["ticks_ms"], tick, evidence["exit_ms"], "driver boot tick outside process interval")
    require(rows[-1]["ticks_ms"] - rows[0]["ticks_ms"] < config["wall_ms"], "driver monotonic wall timeout")
    require(claimed[0]["ticks_ms"] <= evidence["start_ms"] <= tick, "driver/supervisor start order mismatch")


def driver_wall(rows, wall_ms):
    """Independent B1 clock test. It also applies if the observed process duration differs."""
    first = integer(rows[0]["ticks_ms"], 0, FULL, "first driver ticks")
    last = integer(rows[-1]["ticks_ms"], first, FULL, "last driver ticks")
    require(last - first < wall_ms, "driver monotonic wall timeout")
    return last - first


def load_config(raw, approval, evidence):
    file = raw / "driver-config.json"
    pinned(file, evidence["config_sha256"])
    config = parse(file.read_bytes())
    expected = approval["limits"] | dict(zip(("supervisor_pid", "supervisor_start_100ns"), evidence["own"]))
    require(config == expected and all(type(config[key]) is type(expected[key]) for key in expected),
            "driver config differs from externally approved values and supervisor identity")
    return config


def dummy_evidence(raw, approval, approval_hash, manifest):
    validate_approval(approval, approval["scope"], approval["run_id"])
    require(approval["scope"] in ("non-model", "offline-mock"), "dummy scope mismatch")
    verify_raw(raw, manifest, BASE_RAW)
    ledger = jsonl(raw / "supervisor.jsonl")
    require(ledger[0].get("monitor_source") == "synthetic", "dummy evidence must declare synthetic monitoring")
    evidence = audit_ledger(ledger, approval, approval_hash)
    config = load_config(raw, approval, evidence)
    rows = jsonl(raw / "driver.jsonl")
    require((raw / "child.stdout.log").read_bytes().splitlines() == [b"dummy start"] and
            not (raw / "child.stderr.log").stat().st_size, "unexpected dummy output")
    return evidence, rows, config


def audit_dummy(raw, approval, approval_hash, manifest):
    try:
        evidence, rows, config = dummy_evidence(raw, approval, approval_hash, manifest)
        require([r["kind"] for r in rows] == ["driver_ready", "driver_end"], "incomplete or invalid dummy driver log")
        audit_success(evidence, rows, config)
        return {"status": "MOCK_PASS" if approval["scope"] == "offline-mock" else "NON_MODEL_PASS",
                "evidence": evidence, "monitor_source": "synthetic", "verified_scope": "dummy_supervision"}
    except (OSError, ValueError, KeyError, TypeError, IndexError) as failure:
        return {"status": "FAIL", "reason": str(failure)}


FAULT_CASES = {
    "eof-cooperative": (("upstream disconnected",), False),
    "lease-cooperative": (("upstream lease expired",), False),
    "lease-hang": (("upstream lease expired",), True),
    "disconnect-cooperative": (("upstream disconnected", "upstream lease expired"), False),
}


def audit_dummy_fault(raw, approval, approval_hash, manifest, scenario):
    """A fault test passes only when the stopped dummy and approved fault agree."""
    try:
        reasons, forced = FAULT_CASES[scenario]
        evidence, rows, _ = dummy_evidence(raw, approval, approval_hash, manifest)
        require(evidence["start_ms"] is not None and not evidence["faults"]
                and evidence["start_ms"] < evidence["wall_deadline_ms"], "dummy did not complete start")
        require([row["kind"] for row in rows] == ["driver_ready"], "unexpected dummy stop log")
        ready = rows[0]
        require(identity(ready["pid"], ready["process_start_100ns"]) == evidence["child"]
                and evidence["spawn_ms"] <= integer(ready["ticks_ms"], 0, FULL, "dummy ready tick")
                <= evidence["start_ms"], "dummy readiness identity or order mismatch")
        stop = evidence["stop"]
        require(stop is not None and stop["reason"] in reasons and evidence["start_ms"] <= stop["ticks_ms"],
                "wrong stop reason or stop before start")
        if stop["reason"] == "upstream lease expired":
            require(stop["ticks_ms"] >= evidence["lease_deadline_ms"], "stop preceded actual lease expiry")
        expected_exit = (125 if approval["scope"] == "non-model" else -9) if forced else 2
        require(evidence["actual_exit"] == expected_exit and (evidence["terminate"] is not None) == forced,
                "unexpected dummy exit or forced termination")
        require(forced or evidence["exit_ms"] < stop["grace_deadline_ms"], "cooperative stop exceeded grace")
        return {"status": "DUMMY_FAULT_PASS", "scenario": scenario, "evidence": evidence,
                "monitor_source": "synthetic", "verified_scope": "dummy_fault_supervision"}
    except (OSError, ValueError, KeyError, TypeError, IndexError) as failure:
        return {"status": "FAIL", "reason": str(failure), "scenario": scenario}


def placement(raw, approved_config, b1_dir, model, mode, output):
    entry, reference = b1_dir / "audit.py", b1_dir / "reference" / "fast-reference.json"
    pinned(entry, B1["audit.py"])
    pinned(reference, B1["reference/fast-reference.json"])
    # B1 receives external approval expanded with the independently observed supervisor identity.
    require(output.parent != raw, "put derived audit outputs outside the raw directory")
    config = output.with_name("b1-approved-config.json")
    write_json(config, approved_config)
    invocation = [sys.executable, "-I", "-B", str(entry), str(raw / "driver.jsonl"), str(reference), str(output),
                  "--config-json", str(config), "--model", model, "--load-mode", mode]
    result = subprocess.run(invocation, check=False, timeout=120, stdin=subprocess.DEVNULL)
    data = parse(output.read_bytes())
    require(result.returncode == 0 and data["status"] == "PLACEMENT_PASS"
            and data["target_matches"] == {"q4_0_rocmfp4_fast": 50, "q3_0_rocmfpx": 16}
            and all(data[k] == 1239 for k in ("model_tensor_count", "gguf_tensor_count", "planned_tensor_count")),
            "B1 placement, FAST/FP3 or total tensor count rejected")
    return data


GPU_ERROR = re.compile(rb"device.?lost|hipError[A-Z][a-zA-Z]+|launch failure|GPU reset|LiveKernelEvent", re.I)


def major_event(channel, event):
    provider = event["provider"].casefold()
    level = integer(event["level"], 0, 5, "event level")
    event_id = integer(event["event_id"], 0, 65535, "event ID")
    if "windows error reporting" in provider:
        if event.get("problem") in ("LiveKernelEvent", "BlueScreen"):
            # Historic WER reprocessing requires evidence tying it to a pre-run incident.
            return event.get("verified_prior_occurrence") is not True
        return level in (1, 2, 3) and not event.get("problem")
    if channel == "system":
        return (any(key in provider for key in ("whea", "bugcheck", "resource-exhaustion", "wer-systemerror"))
                or ("kernel-power" in provider and event_id == 41)
                or (level in (1, 2, 3) and any(key in provider for key in ("display", "amd", "dxgkrnl", "kernel-power"))))
    return level in (1, 2, 3) and any(key in provider for key in ("application error", "amd", "hip", "resource-exhaustion"))


def audit_environment(raw, approval):
    pre, post = [parse((raw / name).read_bytes()) for name in ("pre-audit.json", "post-audit.json")]
    require(pre["pmode"] == post["pmode"] == approval["expected_pmode"], "P-MODE changed or unavailable")
    require(integer(pre["boot_filetime"], 1, FULL, "OS startup") == post["boot_filetime"], "OS restart")
    require(pre["conflicts"] == [] and post["residual"] == [] and
            integer(pre["uptime_ms"], 1, FULL, "initial uptime") < post["uptime_ms"], "conflict, residual or uptime")
    limits = approval["limits"]
    for snapshot in (pre, post):
        for field in ("ram", "commit", "commit_limit", "dedicated", "shared", "budget_slack"):
            integer(snapshot[field], 0, FULL, field)
    require(capacity(limits, pre["ram"], pre["commit_limit"] - pre["commit"]), "full-charge capacity HOLD")
    require(pre["budget_slack"] >= limits["budget_floor_bytes"] and
            post["budget_slack"] >= limits["budget_floor_bytes"], "external recovery budget")
    require(post["ram"] >= limits["end_ram_bytes"] and post["ram"] >= pre["ram"] - 4 * GIB
            and post["commit_limit"] - post["commit"] >= limits["commit_floor_bytes"]
            and all(post[k] <= pre[k] + 4 * GIB for k in ("commit", "dedicated", "shared")),
            "external resource recovery failed")
    require(integer(post["ram_recovery_bytes"], 0, FULL, "RAM recovery delta") <= 128 * 1024 * 1024
            and integer(post["post_span_ms"], 0, FULL, "post window") >= 5000,
            "RamDetail recovery or post window missing")
    for name in ("system", "application"):
        path = raw / f"event-{name}.jsonl"
        snapshot, *events = jsonl(path)
        initial = integer(pre["cursors"][name], 1, FULL, "event cursor")
        final = integer(post["cursors"][name], initial, FULL, "final event cursor")
        keys(snapshot, {"status", "start_cursor", "end_cursor", "count"}, "event query")
        require(snapshot == {"status": "ok", "start_cursor": initial, "end_cursor": final, "count": len(events)},
                "incomplete event query")
        require(len(events) == final - initial, "event cursor coverage gap")
        previous = initial
        for event in events:
            previous = integer(event["record_id"], previous + 1, previous + 1, "EventRecordID")
            require(event["classification"] == "nonmajor" and not major_event(name, event),
                    "major GPU/OS event or unavailable classification")
    for name in ("child.stdout.log", "child.stderr.log"):
        require(not GPU_ERROR.search((raw / name).read_bytes()), f"GPU failure in {name}")
    require(all((raw / k).stat().st_size for k in MODEL_RAW - BASE_RAW), "empty primary monitor evidence")


def audit_model(raw, approval, approval_hash, manifest, b1_dir, output):
    """Evaluate model evidence offline. Release approval and live adapter remain gated."""
    report = {"status": "FAIL", "placement": None}
    try:
        validate_approval(approval, "model", approval["run_id"])
        verify_raw(raw, manifest, MODEL_RAW)
        rows = jsonl(raw / "driver.jsonl")
        ledger = jsonl(raw / "supervisor.jsonl")
        require(ledger[0].get("monitor_source") != "synthetic", "model evidence contains synthetic monitoring")
        evidence = audit_ledger(ledger, approval, approval_hash)
        config = load_config(raw, approval, evidence)
        with (raw / "driver.jsonl").open("rb") as driver:
            check_b1_ready(driver.readline(32769), driver.readline(32769), config, evidence["child"])
        b1 = placement(raw, config, b1_dir, approval["model"]["path"], approval["load_mode"], output)
        report["placement"] = b1["status"]
        report["driver_elapsed_ms"] = rows[-1]["ticks_ms"] - rows[0]["ticks_ms"]
        report["supervisor_elapsed_ms"] = evidence["elapsed_ms"]
        driver_wall(rows, config["wall_ms"])
        audit_success(evidence, rows, config)
        audit_environment(raw, approval)
        report["monitor"] = audit_monitor(raw, approval, evidence, ledger)
        actual = parse((raw / "provenance.json").read_bytes())
        require(actual["pins"] == approval["pins"] and actual["source"] == approval["source"] and
                actual["model"] == approval["model"] and actual["approval_sha256"] == approval_hash,
                "execution provenance mismatch")
        observed = {windows_path(name): digest for name, digest in actual["loaded_modules"].items()}
        approved = {windows_path(name): digest for name, digest in approval["pins"].items()}
        for row in rows:
            if row["kind"] == "module":
                module = windows_path(row["path"])
                require(module in approved and observed.get(module) == approved[module], "loaded module hash mismatch")
        require(observed and all(approved.get(path) == digest for path, digest in observed.items()),
                "unapproved loaded module")
        # Standard-monitor live adapter and provenance source must pass Windows review first.
        report["status"] = "HOLD"
        report["reason"] = "live standard-monitor adapter and release gate pending"
    except (OSError, ValueError, KeyError, TypeError, IndexError, ArithmeticError, subprocess.SubprocessError) as failure:
        report["reason"] = str(failure)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("approval", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("result", type=Path)
    parser.add_argument("--approval-sha", required=True)
    parser.add_argument("--b1-dir", type=Path)
    args = parser.parse_args()
    pinned(args.approval, args.approval_sha)
    approved = parse(args.approval.read_bytes())
    manifest = parse(args.manifest.read_bytes())
    if approved["scope"] == "model":
        require(args.b1_dir, "fixed B1 artifact directory required")
        result = audit_model(args.raw, approved, args.approval_sha, manifest, args.b1_dir,
                             args.result.with_name("b1-placement.json"))
    else:
        result = audit_dummy(args.raw, approved, args.approval_sha, manifest)
    write_json(args.result, result)
    return 0 if result["status"] in ("MOCK_PASS", "NON_MODEL_PASS") else 1


if __name__ == "__main__":
    raise SystemExit(main())
