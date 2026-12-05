"""Prepare and inspect the fixed B1 interface without starting it or reading a model."""
from hip_i3_contract import (
    B1,
    B1_2,
    FULL,
    GIB,
    HEX,
    RUN,
    capacity,
    identity,
    integer,
    parse,
    require,
    validate_approval,
    validate_observed_gpu_binding,
    windows_path,
)

LIMITED_PROBE_MAX_BYTES = 64 * 1024 * 1024  # 64 MiB hard cap
LIMITED_PROBE_EXE_NAME = "evox2-limited-gpu-probe.exe"
LIMITED_PROBE_REQUIRED_DLLS = {"amdhip64_7.dll", "amd_comgr.dll", "rocm_kpack.dll"}


def driver_config(limits, observed_supervisor):
    return limits | dict(zip(("supervisor_pid", "supervisor_start_100ns"), identity(*observed_supervisor)))


def event_prefix(run_id):
    return "Local\\Evox2I3Load-" + run_id


def prepare_b1(approval, approved_hash, config_hash, observed_supervisor, available, commit_slack,
               exe, new_output, config_file, reference_file, *,
               observed_binding_bytes=None, observed_boot_start_filetime=None, observed_node_count=None):
    """Return reviewable argv and config. For schema 2, mandatory live binding verification is enforced."""
    validate_approval(approval, "model", approval["run_id"])
    require(HEX.fullmatch(approved_hash) and HEX.fullmatch(config_hash), "missing approval or config SHA-256")
    limits = approval["limits"]
    if limits["schema"] == 2:
        require(observed_binding_bytes is not None and observed_boot_start_filetime is not None
                and observed_node_count is not None,
                "schema 2 requires live adapter-binding.json bytes, boot StartTime, and node_count")
        validate_observed_gpu_binding(
            limits["gpu_binding"],
            observed_binding_bytes,
            observed_boot_start_filetime=observed_boot_start_filetime,
            observed_node_count=observed_node_count,
        )
    require(capacity(limits, available, commit_slack), "physical/commit capacity HOLD")
    executable, output, settings, reference = map(windows_path, (exe, new_output, config_file, reference_file))
    model = windows_path(approval["model"]["path"])
    pins = {windows_path(file): digest for file, digest in approval["pins"].items()}
    expected_ref = B1_2["reference/fast-reference.json"] if limits["schema"] == 2 else B1["reference/fast-reference.json"]
    require(executable.name.lower() == "evox2-model-load-diag.exe" and executable in pins
            and pins.get(reference) == expected_ref, "unapproved B1 executable or reference")
    require(output.name == "driver.jsonl" and settings.name == "driver-config.json"
            and output.parent == settings.parent and output.parent.name == approval["run_id"]
            and len({executable, output, settings, reference, model}) == 5, "B1 output paths must be new and run-scoped")
    config = driver_config(limits, observed_supervisor)
    argv = [str(item) for item in (executable, model, output, settings, reference)] + [
        approval["load_mode"], event_prefix(approval["run_id"])]
    return {"argv": argv, "config": config, "config_sha256": config_hash, "approval_sha256": approved_hash}


def prepare_limited_gpu_probe(capsule, exe_path, *,
                              observed_binding_bytes, observed_boot_start_filetime, observed_node_count,
                              available_ram_bytes, available_commit_bytes):
    """Prepare a strictly scoped non-model limited GPU probe (<=64 MiB, single allocation, pinned EXE/DLLs only)."""
    require(type(capsule) is dict, "limited probe capsule must be a dict")
    require(capsule.get("scope") == "limited-gpu-probe" and capsule.get("profile") == "limited-gpu-64mib"
            and type(capsule.get("schema")) is int and capsule["schema"] == 1,
            "invalid limited probe capsule scope/profile/schema")
    run_id = capsule.get("run_id")
    require(type(run_id) is str and RUN.fullmatch(run_id), "invalid run_id")
    alloc_bytes = integer(capsule.get("alloc_bytes"), 1, LIMITED_PROBE_MAX_BYTES, "alloc_bytes")
    max_allocs = integer(capsule.get("max_allocations"), 1, 1, "max_allocations")
    hold_ms = integer(capsule.get("hold_ms"), 100, 10000, "hold_ms")
    wall_ms = integer(capsule.get("wall_ms"), hold_ms + 1000, 30000, "wall_ms")
    heartbeat_ms = integer(capsule.get("heartbeat_ms"), 500, wall_ms - 1, "heartbeat_ms")
    ram_floor = integer(capsule.get("ram_floor_bytes"), 4 * GIB, FULL, "ram_floor_bytes")
    commit_floor = integer(capsule.get("commit_floor_bytes"), 4 * GIB, FULL, "commit_floor_bytes")
    budget_floor = integer(capsule.get("budget_floor_bytes"), 4 * GIB, FULL, "budget_floor_bytes")
    require(available_ram_bytes >= ram_floor + alloc_bytes and available_commit_bytes >= commit_floor + alloc_bytes,
            "host RAM/commit pre-gate insufficient for full-charge limited probe")
    parsed_binding = validate_observed_gpu_binding(
        capsule.get("gpu_binding"),
        observed_binding_bytes,
        observed_boot_start_filetime=observed_boot_start_filetime,
        observed_node_count=observed_node_count,
    )
    exe = windows_path(exe_path)
    require(exe.name.lower() == LIMITED_PROBE_EXE_NAME, "arbitrary executable rejected for limited GPU probe")
    pins = capsule.get("pins")
    require(type(pins) is dict and all(type(v) is str and HEX.fullmatch(v) for v in pins.values()),
            "invalid limited probe pins")
    pin_paths = {windows_path(k): v for k, v in pins.items()}
    require(exe in pin_paths, "limited probe EXE missing from approved pins")
    pin_names = {p.name.lower() for p in pin_paths}
    require(LIMITED_PROBE_REQUIRED_DLLS.issubset(pin_names), "missing required HIP runtime DLL pins")
    gb = capsule["gpu_binding"]
    argv = [
        str(exe),
        str(alloc_bytes),
        str(hold_ms),
        str(wall_ms),
        str(heartbeat_ms),
        str(ram_floor),
        str(commit_floor),
        str(budget_floor),
        gb["hip_bdf"],
        str(gb["adapter_luid_high"]),
        str(gb["adapter_luid_low"]),
        event_prefix(run_id),
    ]
    return {
        "argv": argv,
        "run_id": run_id,
        "max_allocations": max_allocs,
        "parsed_binding": parsed_binding,
    }


def audit_limited_gpu_probe(events, *, expected_pid, expected_creation_ft, expected_bdf,
                            alloc_bytes, exit_code, pid_gpu_samples=None):
    """Independent audit of limited GPU probe JSONL; never converts missing PID GPU counters to zero."""
    require(isinstance(events, list) and len(events) >= 5, "incomplete limited probe JSONL")
    for idx, row in enumerate(events, 1):
        require(type(row) is dict and row.get("schema") == 1 and row.get("seq") == idx,
                f"invalid schema/seq at row {idx}")
    by_phase = {}
    for row in events:
        by_phase.setdefault(row.get("phase"), []).append(row)
    ready = by_phase.get("probe_ready", [])
    require(len(ready) == 1, "missing or duplicate probe_ready")
    require(ready[0].get("pid") == expected_pid and ready[0].get("creation_filetime") == expected_creation_ft,
            "probe PID or creation_filetime mismatch")
    ident = by_phase.get("identified", [])
    require(len(ident) == 1 and ident[0].get("bdf") == expected_bdf and ident[0].get("node_count") == 1,
            "probe GPU identity or node_count mismatch")
    require(len(by_phase.get("post_alloc", [])) == 1, "expected exactly 1 allocation")
    post_alloc = by_phase["post_alloc"][0]
    require(post_alloc.get("alloc_bytes") == alloc_bytes and post_alloc.get("hip_malloc_rc") == 0,
            "hipMalloc failed or size mismatch")
    post_free = by_phase.get("post_free", [])
    require(len(post_free) == 1 and post_free[0].get("hip_free_rc") == 0, "hipFree failed or missing")
    end_rows = by_phase.get("probe_end", [])
    require(len(end_rows) == 1, "missing probe_end")
    end_row = end_rows[0]
    require(end_row.get("reason") == "normal_complete" and exit_code == 0,
            f"non-normal termination: reason={end_row.get('reason')} exit={exit_code}")
    require(type(end_row.get("heartbeat_consumed")) is int and end_row["heartbeat_consumed"] >= 1,
            "heartbeat was not consumed during hold window")
    # PID GPU counter status: NEVER coerce missing samples to zero
    valid_pid_gpu = [s for s in (pid_gpu_samples or [])
                     if isinstance(s, dict) and s.get("dedicated_bytes") is not None and s.get("shared_bytes") is not None]
    pid_gpu_status = "verified" if valid_pid_gpu else "unverified"
    return {
        "status": "LIMITED_GPU_PROBE_PASS",
        "pid_gpu_status": pid_gpu_status,
        "valid_pid_gpu_samples": len(valid_pid_gpu),
        "heartbeat_consumed": end_row["heartbeat_consumed"],
        "alloc_bytes": alloc_bytes,
    }


def audit_ro_gpu_qual_probe(data, *, exit_code, expected_bdf, expected_luid_high, expected_luid_low,
                            expected_vendor_id=0x1002, expected_device_id=0x1586):
    """Strict validator for read-only HIP/DXGI/D3D12 qualification probe; rejects non-zero exit or missing HIP values."""
    require(exit_code == 0, f"ro_gpu_qual_probe exited non-zero: {exit_code}")
    require(type(data) is dict, "invalid ro_gpu_qual_probe JSON")
    integer(data.get("pid"), 1, (1 << 32) - 1, "pid")
    integer(data.get("creation_filetime"), 1, FULL, "creation_filetime")
    require(data.get("set_default_dll_dirs_ok") is True, "SetDefaultDllDirectories failed")
    for k in ("host_memory_before", "host_memory_after"):
        m = data.get(k)
        require(type(m) is dict and m.get("ok") is True and integer(m.get("avail_phys"), 1, FULL, k + ".avail_phys")
                and integer(m.get("total_phys"), 1, FULL, k + ".total_phys"), f"invalid {k}")
    dxgi = data.get("dxgi")
    require(type(dxgi) is dict and dxgi.get("hr_factory") == "0x00000000"
            and dxgi.get("hr_enum") == "0x00000000" and dxgi.get("hr_desc") == "0x00000000"
            and dxgi.get("adapter_luid_high") == expected_luid_high
            and dxgi.get("adapter_luid_low") == expected_luid_low
            and dxgi.get("vendor_id") == expected_vendor_id
            and dxgi.get("device_id") == expected_device_id
            and dxgi.get("flags") == 0, "DXGI adapter identity mismatch")
    d3d12 = data.get("d3d12")
    require(type(d3d12) is dict and d3d12.get("hr_create") == "0x00000000"
            and d3d12.get("node_count") == 1, "D3D12 node_count != 1")
    hip = data.get("hip")
    require(type(hip) is dict and hip.get("dll_loaded") is True and hip.get("load_error") == 0,
            "HIP DLL failed to load")
    for rc_k in ("rc_runtime_version", "rc_device_count", "rc_get_device",
                 "rc_properties", "rc_pci_bus_id", "rc_mem_info"):
        require(hip.get(rc_k) == 0, f"HIP API error in {rc_k}: {hip.get(rc_k)}")
    rt_ver = integer(hip.get("runtime_version"), 1, (1 << 31) - 1, "hip.runtime_version")
    require(hip.get("device_count") == 1 and hip.get("active_device") == 0, "HIP device_count/active_device mismatch")
    arch = hip.get("gcn_arch_name") or ""
    require(arch.split(":")[0] == "gfx1151", f"unexpected HIP arch: {arch}")
    require(hip.get("pci_bus_id_norm") == expected_bdf, f"HIP BDF mismatch: {hip.get('pci_bus_id_norm')}")
    mem_free = integer(hip.get("mem_free"), 0, FULL, "hip.mem_free")
    mem_total = integer(hip.get("mem_total"), 1, FULL, "hip.mem_total")
    require(mem_free <= mem_total, "hip.mem_free > hip.mem_total")
    return {
        "status": "RO_GPU_QUAL_PASS",
        "hip_runtime_version": rt_ver,
        "hip_bdf": hip["pci_bus_id_norm"],
        "hip_mem_free": mem_free,
        "hip_mem_total": mem_total,
        "node_count": 1,
    }


def _exact_json_equal(left, right):
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return set(left) == set(right) and all(_exact_json_equal(left[k], right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(_exact_json_equal(a, b) for a, b in zip(left, right))
    return left == right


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
    require(_exact_json_equal(limits["config"], config),
            "B1 config echo does not match approved config")
    return expected
