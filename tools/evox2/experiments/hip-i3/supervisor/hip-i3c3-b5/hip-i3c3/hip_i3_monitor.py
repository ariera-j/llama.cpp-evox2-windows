"""Offline checks for the proposed standard-monitor adapter evidence format."""
import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import re

from hip_i3_contract import FULL, GIB, integer, jsonl, keys, parse, require

SOURCES = {
    "ram": ("ram-detail.csv", ("AvailableRAMBytes", "CommitTotalBytes", "CommitLimitBytes", "SystemCacheBytes")),
    "monitor": ("resources.csv", ("AdapterDedicated_GiB", "AdapterShared_GiB", "TargetGPUDedicated_GiB",
                                  "TargetGPUShared_GiB", "PagesInput_PerSec", "PageReads_PerSec", "PageFaults_PerSec",
                                  "DiskRead_MiBps", "DiskWrite_MiBps")),
    "adlx": ("adlx.csv", ("adlx_timestamp_ms", "gpu_usage_pct", "gpu_clock_mhz", "gpu_temp_c",
                         "gpu_power_w", "gpu_vram_mb")),
}


def filetime_roundtrip(value):
    require(type(value) is str, "missing monitor process creation time")
    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})\.(\d{7})(Z|[+-]\d{2}:\d{2})", value)
    require(match is not None, "invalid monitor process creation time")
    instant = datetime.fromisoformat(match[1] + match[3].replace("Z", "+00:00"))
    span = instant - datetime(1601, 1, 1, tzinfo=timezone.utc)
    return (span.days * 86400 + span.seconds) * 10_000_000 + int(match[2])


def read_source(path, required):
    lines = path.read_bytes().splitlines(keepends=True)
    require(lines and lines[-1].endswith(b"\n"), f"incomplete {path.name}")
    decoded = [line.decode("utf-8-sig" if index == 0 else "utf-8") for index, line in enumerate(lines)]
    rows = csv.DictReader(decoded, strict=True)
    heading = rows.fieldnames
    require(heading and len(heading) == len(set(heading)) and set(required) <= set(heading),
            f"invalid standard CSV header in {path.name}")
    start = rows.line_num
    values = []
    try:
        parsed = [(row, rows.line_num) for row in rows]
    except csv.Error as failure:
        raise ValueError(f"broken CSV in {path.name}") from failure
    for row, end in parsed:
        require(None not in row and all(item is not None for item in row.values()),
                f"missing CSV data in {path.name}")
        values.append((row, hashlib.sha256(b"".join(lines[start:end])).hexdigest()))
        start = end
    return values


def numbers(row, required):
    output = {}
    for field in required:
        try:
            value = Decimal(row[field])
        except InvalidOperation as exc:
            raise ValueError(f"unavailable standard CSV metric {field}") from exc
        require(value.is_finite() and 0 <= value <= FULL, f"invalid standard CSV metric {field}")
        output[field] = value
    return output


def audit_monitor(raw, approval, evidence, ledger):
    sources = {name: read_source(raw / filename, fields) for name, (filename, fields) in SOURCES.items()}
    matched = set()
    ticks = {name: [] for name in sources}
    last_index = dict.fromkeys(sources, 0)
    last_adlx = None
    fields = {"seq", "source", "index", "capture_ms", "row_sha256"}
    spawn, exited = evidence["spawn_ms"], evidence["exit_ms"]
    samples = {(row["source"], row["capture_ms"]): row["values"] for row in ledger if row["kind"] == "sample"}
    config = approval["limits"]
    low_ram_ms, previous_ram = 0, None
    for seq, line in enumerate(jsonl(raw / "monitor-evidence.jsonl"), 1):
        keys(line, fields, "monitor evidence")
        require(integer(line["seq"], seq, seq, "monitor evidence sequence") == seq, "monitor sequence mismatch")
        name = line["source"]
        group = sources[name]
        index = integer(line["index"], last_index[name] + 1, last_index[name] + 1, "raw CSV row")
        require(index <= len(group), "unavailable raw CSV row")
        last_index[name] = index
        row, digest = group[index - 1]
        require(line["row_sha256"] == digest, "standard monitor raw-row hash mismatch")
        values = numbers(row, SOURCES[name][1])
        prior = ticks[name][-1] if ticks[name] else None
        captured = integer(line["capture_ms"], 0 if prior is None else prior + 1, FULL, "monitor capture tick")
        require(prior is None or captured - prior < approval["deadlines"][name + "_gap_ms"], "monitor capture gap")
        ticks[name].append(captured)
        recorded = samples.get((name, captured))
        if recorded is not None:
            matched.add((name, captured))
        if name == "ram":
            phase = row["Phase"]
            valid_phase = (phase == "Pre" and captured < evidence["start_ms"]
                           or phase == "Post" and captured >= exited
                           or phase == "Running" and spawn <= captured < exited)
            require(valid_phase and row["NativeStatus"] == "Complete", "RAM native availability or phase")
            if phase == "Running":
                require(row["ProcessStatus"] == "Complete" and row["TargetPID"] == str(evidence["child"][0]),
                        "RAM PID memory unavailable")
                require(filetime_roundtrip(row["TargetStartUtc"]) == evidence["child"][1], "RAM target FILETIME mismatch")
                numbers(row, ("WorkingSetBytes", "PrivateBytes", "VirtualBytes"))
            available, commit, limit = (values[k] for k in SOURCES[name][1][:3])
            floor = config["start_ram_bytes"] if phase == "Pre" else (
                config["end_ram_bytes"] if phase == "Post" else config["ram_floor_bytes"])
            require(available >= floor and limit - commit >= config["commit_floor_bytes"], "standard RAM/commit floor")
            if recorded is not None:
                require(recorded == {"available": available, "commit": commit, "limit": limit},
                        "supervisor RAM sample differs from raw snapshot")
            if previous_ram is not None and previous_ram < 16 * GIB and spawn <= prior < exited:
                low_ram_ms += min(captured, exited) - prior
            previous_ram = available
        elif name == "monitor":
            require(spawn <= captured <= exited and row["TargetPID"] == str(evidence["child"][0])
                    and row["GpuProcessCountersAvailable"] == "True" and row["PerfMonPidGpuStatus"] == "Complete",
                    "standard process monitor identity/availability")
            require(filetime_roundtrip(row["TargetProcessStart"]) == evidence["child"][1], "monitor target FILETIME mismatch")
            mapped = dict(zip(("dedicated", "shared", "pid_dedicated", "pid_shared",
                               "pages_input", "page_reads", "page_faults", "disk_read", "disk_write"),
                              (round(value * factor) for value, factor in zip(values.values(),
                               (GIB, GIB, GIB, GIB, 1, 1, 1, 1 << 20, 1 << 20)))))
            require(recorded is None or recorded == mapped, "supervisor resource sample differs from raw snapshot")
        else:
            timestamp = values["adlx_timestamp_ms"]
            require(row["adlx_result"] == "0" and 0 <= values["gpu_usage_pct"] <= 100
                    and (last_adlx is None or timestamp > last_adlx), "invalid or repeated ADLX metric sample")
            last_adlx = timestamp
            mapped = dict(zip(("utilization", "clock_mhz", "temperature", "power", "vram"),
                              (round(value) for value in list(values.values())[1:])))
            require(recorded is None or recorded == mapped, "supervisor ADLX sample differs from raw snapshot")
    require(set(samples) == matched, "supervisor sample is missing from standard sources")
    for name, stamps in ticks.items():
        require(last_index[name] == len(sources[name]) and stamps, f"uncaptured or empty {name} evidence")
        gap = approval["deadlines"][name + "_gap_ms"]
        if name == "monitor":
            require(stamps[0] - spawn < gap and exited - stamps[-1] < gap, "resource monitor does not cover child")
        else:
            require(stamps[0] <= spawn - 3000 and stamps[-1] >= exited + 5000,
                    f"missing pre/post {name} window")
    status = parse((raw / "ram-monitor.json").read_bytes().decode("utf-8-sig"))
    require(status["RunId"] == approval["run_id"] and status["TargetId"] == evidence["child"][0]
            and filetime_roundtrip(status["TargetStartUtc"]) == evidence["child"][1]
            and status["StopReason"] == "PostWindowComplete" and status["Error"] is None and status["AttachError"] is None
            and integer(status["NativeFailures"], 0, 0, "native monitor failures") == 0
            and integer(status["ProcessFailures"], 0, 0, "process monitor failures") == 0
            and status["TotalSamples"] == last_index["ram"], "incomplete RAM monitor status")
    return {"low_ram_sampled_interval_ms": low_ram_ms, "sample_counts": last_index}
