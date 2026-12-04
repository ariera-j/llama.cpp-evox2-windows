"""Prepare and inspect the fixed B1 interface without starting it or reading a model."""
from hip_i3_contract import B1, FULL, HEX, capacity, identity, integer, parse, require, validate_approval, windows_path


def driver_config(limits, observed_supervisor):
    return limits | dict(zip(("supervisor_pid", "supervisor_start_100ns"), identity(*observed_supervisor)))


def event_prefix(run_id):
    return "Local\\Evox2I3Load-" + run_id


def prepare_b1(approval, approved_hash, config_hash, observed_supervisor, available, commit_slack,
               exe, new_output, config_file, reference_file):
    """Return reviewable argv and config. The caller must verify native handles and pins."""
    validate_approval(approval, "model", approval["run_id"])
    require(HEX.fullmatch(approved_hash) and HEX.fullmatch(config_hash), "missing approval or config SHA-256")
    limits = approval["limits"]
    require(capacity(limits, available, commit_slack), "physical/commit capacity HOLD")
    executable, output, settings, reference = map(windows_path, (exe, new_output, config_file, reference_file))
    model = windows_path(approval["model"]["path"])
    pins = {windows_path(file): digest for file, digest in approval["pins"].items()}
    require(executable.name.lower() == "evox2-model-load-diag.exe" and executable in pins
            and pins.get(reference) == B1["reference/fast-reference.json"], "unapproved B1 executable or reference")
    require(output.name == "driver.jsonl" and settings.name == "driver-config.json"
            and output.parent == settings.parent and output.parent.name == approval["run_id"]
            and len({executable, output, settings, reference, model}) == 5, "B1 output paths must be new and run-scoped")
    config = driver_config(limits, observed_supervisor)
    argv = [str(item) for item in (executable, model, output, settings, reference)] + [
        approval["load_mode"], event_prefix(approval["run_id"])]
    return {"argv": argv, "config": config, "config_sha256": config_hash, "approval_sha256": approved_hash}


def check_b1_ready(limits_line, ready_line, config, observed_child):
    require(limits_line.endswith(b"\n") and ready_line.endswith(b"\n")
            and max(len(limits_line), len(ready_line)) <= 32768, "incomplete or oversized B1 handshake")
    limits, ready = parse(limits_line), parse(ready_line)
    expected = identity(*observed_child)
    require(limits["kind"] == "limits" and ready["kind"] == "driver_ready"
            and type(limits["schema"]) is int and limits["schema"] == 1
            and type(ready["schema"]) is int and ready["schema"] == 1
            and type(limits["seq"]) is int and limits["seq"] == 1
            and type(ready["seq"]) is int and ready["seq"] == 2
            and identity(limits["process"], ready["process_start_100ns"]) == expected
            and identity(ready["pid"], ready["process_start_100ns"]) == expected
            and config["supervisor_pid"] != expected[0] and config["supervisor_start_100ns"] <= expected[1],
            "B1 process identity or start order mismatch")
    integer(limits["ticks_ms"], 0, FULL, "limits ticks")
    integer(ready["ticks_ms"], limits["ticks_ms"], FULL, "ready ticks")
    require(limits["config"] == config and all(type(limits["config"][k]) is type(v) for k, v in config.items()),
            "B1 config echo does not match approved config")
    return expected
