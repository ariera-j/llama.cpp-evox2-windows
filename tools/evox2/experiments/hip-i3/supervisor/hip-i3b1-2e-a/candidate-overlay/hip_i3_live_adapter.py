"""Incremental raw records and conservative clock/metric normalization."""
import csv
from decimal import Decimal
import hashlib
import io
import os
import re
import time

from hip_i3_c3_contract import LIMITED, MODEL, EVENT_GAP_MS, PCI_INSTANCE
from hip_i3_contract import FULL, integer, keys, parse, require
from hip_i3_events import now_ms
from hip_i3_monitor import filetime_roundtrip, numbers

MAX_RECORD = 256 * 1024
MAX_POLL = 256 * 1024
# Interval allowance. The ADLX clock relation is qualified per runtime and host.
CLOCK_MARGIN = 34
ANCHOR_MAX_SPAN = 32
ANCHOR_MAX_AGE = 4500
FILETIME_UNIX = 116444736000000000
CSV_NAMES = {"ram": "ram-detail.csv", "host": "resources-host.csv", "pid": "resources.csv", "adlx": "adlx.csv"}
GAPS = {"ram": 1000, "pid_ram": 1000, "host": 4500, "pid": 4500, "adlx": 4500, "events": EVENT_GAP_MS}
WDDM = re.compile(r"\\gpu (adapter memory|process memory)\(([^)]+)\)\\(dedicated|shared) usage\Z")
LUID_IN_PATH = re.compile(r"(?:^|_)(luid_0x[0-9a-f]{8}_0x[0-9a-f]{8})(?:_|$)")
STATIC = {"\\memory\\pages input/sec": "pages_input", "\\memory\\page reads/sec": "page_reads",
          "\\memory\\page faults/sec": "page_faults",
          "\\physicaldisk(_total)\\disk read bytes/sec": "disk_read",
          "\\physicaldisk(_total)\\disk write bytes/sec": "disk_write"}


class Tail:
    """Read an append-only UTF-8 CSV or JSONL without re-encoding opaque evidence."""
    def __init__(self, path, *, csv_format=True):
        self.path = path
        self.csv_format = csv_format
        self.stream = None
        self.buffer = b""
        self.offset = self.index = 0
        self.header = None
        self.header_digest = None
        self.last_poll = None

    def close(self):
        if self.stream is not None:
            self.stream.close()

    def poll(self, *, final=False):
        tick = now_ms()
        if self.stream is None:
            try:
                require(not self.path.is_symlink(), "redirected raw monitor file")
                self.stream = self.path.open("rb")
            except FileNotFoundError:
                require(not final, f"missing {self.path.name}")
                self.last_poll = tick
                return []
        current = self.path.stat()
        held = os.fstat(self.stream.fileno())
        require((current.st_dev, current.st_ino) == (held.st_dev, held.st_ino)
                and current.st_size >= self.stream.tell(), f"replaced or truncated {self.path.name}")
        self.buffer += self.stream.read(MAX_POLL)
        received = now_ms()
        records = []
        while True:
            end = self.buffer.find(b"\n")
            line = None
            parsed = None
            while end >= 0:
                line = self.buffer[:end + 1]
                require(len(line) <= MAX_RECORD, "oversized monitor record")
                if not self.csv_format:
                    parsed = parse(line)
                    require(type(parsed) is dict, "monitor JSON record is not an object")
                    break
                encoding = "utf-8-sig" if self.header is None else "utf-8"
                try:
                    parsed, = csv.reader(io.StringIO(line.decode(encoding), newline=""), strict=True)
                    break
                except csv.Error as exc:
                    if str(exc) != "unexpected end of data":
                        raise ValueError(f"malformed CSV in {self.path.name}") from exc
                end = self.buffer.find(b"\n", end + 1)
            if end < 0:
                break
            offset = self.offset
            self.buffer = self.buffer[end + 1:]
            self.offset += len(line)
            digest = hashlib.sha256(line).hexdigest()
            if self.csv_format:
                if self.header is None:
                    require(parsed and all(parsed) and len(parsed) == len(set(parsed)), "invalid CSV header")
                    self.header = parsed
                    self.header_digest = digest
                    continue
                require(len(parsed) == len(self.header) and parsed != self.header, "CSV field count or repeated header")
                parsed = dict(zip(self.header, parsed))
            self.index += 1
            records.append((parsed, {"index": self.index, "offset": offset, "bytes": len(line),
                                     "row_sha256": digest, "header_sha256": self.header_digest,
                                     "visible_after_ms": self.last_poll, "received_ms": received,
                                     "flush_ms": None}))
        self.last_poll = tick
        require(len(self.buffer) < MAX_RECORD, "oversized incomplete monitor record")
        if final:
            require(not self.buffer and self.stream.tell() == current.st_size,
                    f"incomplete or excessive residual data in {self.path.name}")
        return records


def make_clock_reader():
    if os.name == "nt":
        import ctypes as ct
        from ctypes import wintypes as w
        from hip_i3_events import kernel, native, check
        native(kernel, "QueryPerformanceCounter", w.BOOL, ct.POINTER(ct.c_longlong))
        native(kernel, "QueryPerformanceFrequency", w.BOOL, ct.POINTER(ct.c_longlong))
        frequency = ct.c_longlong()
        check(kernel.QueryPerformanceFrequency(ct.byref(frequency)))

        def qpc():
            tick = ct.c_longlong()
            check(kernel.QueryPerformanceCounter(ct.byref(tick)))
            return tick.value
    else:
        frequency = type("Frequency", (), {"value": 10**9})()
        qpc = time.perf_counter_ns

    def anchor():
        lo = now_ms()
        tick = qpc()
        utc = time.time_ns() // 1_000_000
        hi = now_ms()
        return dict(lo=lo, hi=hi, qpc=tick, frequency=frequency.value, utc=utc)

    return anchor


class Clock:
    """Reconstruct a boot-clock interval from the same saved anchors in live and replay."""
    def __init__(self):
        self.last = None

    def add(self, row):
        keys(row, {"lo", "hi", "qpc", "frequency", "utc"}, "clock anchor")
        lo = integer(row["lo"], 0, FULL, "anchor tick")
        integer(row["hi"], lo, lo + ANCHOR_MAX_SPAN, "anchor bracket")
        for field in ("qpc", "frequency", "utc"):
            integer(row[field], 1, FULL, field)
        if self.last:
            prior = self.last
            elapsed = row["lo"] - prior["lo"]
            qpc_elapsed = (row["qpc"] - prior["qpc"]) * 1000
            require(0 <= elapsed < 1000 and row["frequency"] == prior["frequency"] and qpc_elapsed > 0
                    and abs(qpc_elapsed - elapsed * row["frequency"]) <= CLOCK_MARGIN * row["frequency"]
                    and abs((row["utc"] - prior["utc"]) - elapsed) <= CLOCK_MARGIN
                    and row["utc"] >= prior["utc"], "clock step, suspend, or inconsistent QPC")
        self.last = row

    def bounds(self, value, domain):
        a = self.last
        require(a is not None, "missing clock anchor")
        if domain == "qpc":
            numerator, divisor = (value - a["qpc"]) * 1000, a["frequency"]
        elif domain == "utc":
            numerator, divisor = value - a["utc"], 1
        elif domain == "tick":
            integer(value, 0, FULL, "capture tick")
            require(abs(value - a["lo"]) < ANCHOR_MAX_AGE, "clock mapping outside anchor horizon")
            return max(0, value - CLOCK_MARGIN), value + CLOCK_MARGIN
        else:
            raise ValueError("unknown clock domain")
        floor, ceil = numerator // divisor, -(-numerator // divisor)
        require(abs(floor) < ANCHOR_MAX_AGE, "clock mapping outside anchor horizon")
        return max(0, a["lo"] + floor - CLOCK_MARGIN), a["hi"] + ceil + CLOCK_MARGIN


def utc_ms(value):
    return (filetime_roundtrip(value) - FILETIME_UNIX) // 10_000


def numeric_tick(value):
    require(type(value) is str and re.fullmatch(r"[0-9]{1,20}", value), "missing or invalid capture tick")
    return integer(int(value), 0, FULL, "capture tick")


def pdh(row, source, hardware, child, clock, *, limited=False):
    require(row["SampleIndex"].isdigit(), "invalid PDH sample index")
    require(row["PerfMonSystemStatus"] in ("Complete", "Partial"), "host PDH unavailable")
    if source == "pid":
        require(child and row["TargetPID"] == str(child[0])
                and filetime_roundtrip(row["TargetProcessStart"]) == child[1], "WDDM target identity mismatch")
        require(row["GpuProcessCountersAvailable"] == "True" and row["PerfMonPidGpuStatus"] == "Complete",
                "PID WDDM unavailable")
    else:
        require(not row["TargetPID"] and not row["TargetProcessStart"], "host counter names a child")
    raw = parse(row["C3CounterEvidence"])
    require(type(raw) is list and len(raw) <= 512, "invalid PDH evidence")
    sums = {}
    seen = set()
    lows, highs = [], []
    for item in raw:
        keys(item, {"path", "status", "value", "utc"}, "PDH counter")
        path = item["path"].casefold()
        suffix = path if not path.startswith("\\\\") else path[path.index("\\", 2):]
        match = WDDM.fullmatch(suffix)
        key = STATIC.get(suffix)
        if match:
            kind, instance, metric = match.groups()
            luid = LUID_IN_PATH.search(instance)
            require(luid is not None, "WDDM counter has no adapter LUID")
            if luid[1] != hardware["adapter_luid"]:
                continue
            if kind == "process memory":
                require(source == "pid" and instance.startswith(f"pid_{child[0]}_"), "foreign WDDM PID counter")
                if limited:
                    require(instance == f"pid_{child[0]}_{hardware['adapter_luid']}_phys_0"
                            and "pid_" + metric not in sums, "ambiguous or foreign WDDM physical instance")
                key = "pid_" + metric
            else:
                key = metric
        if key is None:
            continue
        require(path not in seen, "duplicate PDH counter instance")
        seen.add(path)
        integer(item["status"], 0, 1, "invalid required PDH status")
        value = numbers({"value": item["value"]}, ("value",))["value"]
        sums[key] = sums.get(key, Decimal(0)) + value
        lo, hi = clock.bounds(utc_ms(item["utc"]), "utc")
        lows.append(lo)
        highs.append(hi)
    expected = {"dedicated", "shared", *STATIC.values()}
    if source == "pid":
        expected |= {"pid_dedicated", "pid_shared"}
    require(set(sums) == expected, "missing required PDH counter instances")
    if limited and source == "pid":
        require(sums["pid_dedicated"] + sums["pid_shared"] > 0, "no allocated PID GPU bytes")
    begin = numeric_tick(row["C3CounterBeginQpc"])
    end = numeric_tick(row["C3CounterEndQpc"])
    require(begin <= end, "reversed PDH QPC bracket")
    qpc_lo, _ = clock.bounds(begin, "qpc")
    _, qpc_hi = clock.bounds(end, "qpc")
    require(min(lows) >= qpc_lo - 2 * CLOCK_MARGIN and max(highs) <= qpc_hi + 2 * CLOCK_MARGIN,
            "PDH timestamp outside query interval")
    return {key: integer(round(val), 0, FULL, key) for key, val in sums.items()}, min(qpc_lo, *lows), max(qpc_hi, *highs)


def check_adlx_identity(row, hardware):
    identity = row.get("adlx_pnp_string")
    require(type(identity) is str and PCI_INSTANCE.fullmatch(identity)
            and identity.upper() == hardware["pci_instance"].upper(), "ADLX PCI instance mismatch or unavailable")


def normalize(source, row, clock, approval, child, received):
    """Return conservative ticks, typed proof values and raw identities for one CSV record."""
    hardware = approval["hardware"]
    proof = {}
    if source == "ram":
        require(row["RunId"] == approval["run_id"] and row["NativeStatus"] == "Complete", "RAM native unavailable")
        fields = ("AvailableRAMBytes", "CommitTotalBytes", "CommitLimitBytes", "SystemCacheBytes", "UsedRAMBytes",
                  "PhysicalTotalBytes")
        result = {name: numeric_tick(row[name]) for name in fields}
        require(result["PhysicalTotalBytes"] == result["AvailableRAMBytes"] + result["UsedRAMBytes"]
                and result["CommitTotalBytes"] <= result["CommitLimitBytes"], "inconsistent RAM counters")
        values = dict(zip(("available", "commit", "limit"), (result[k] for k in fields[:3])))
        proof = {"phase": row["Phase"], "used": result["UsedRAMBytes"]}
        require(row["Phase"] in ("Pre", "Running", "Post"), "RAM phase unavailable")
        if row["Phase"] == "Running":
            require(child and row["TargetPID"] == str(child[0]) and row["ProcessStatus"] == "Complete"
                    and filetime_roundtrip(row["TargetStartUtc"]) == child[1], "RAM target identity or coverage mismatch")
            proof["target"] = child
            proof["pid_ram"] = {key: numeric_tick(row[key]) for key in ("WorkingSetBytes", "PrivateBytes", "VirtualBytes")}
        else:
            require(not row["TargetPID"] and not row["TargetStartUtc"] and row["ProcessStatus"] == "NotApplicable",
                    "unexpected RAM PID outside child lifetime")
        begin, end = (numeric_tick(row[k]) for k in ("StopwatchTicks", "C3CaptureEndQpc"))
        require(begin <= end, "reversed RAM QPC bracket")
        lo, _ = clock.bounds(begin, "qpc")
        _, hi = clock.bounds(end, "qpc")
    elif source in ("host", "pid"):
        require(row["RunId"] == approval["run_id"], "wrong PDH run ID")
        values, lo, hi = pdh(row, source, hardware, child, clock, limited=approval.get("profile") in (LIMITED, MODEL))
        proof = {"adapter_luid": hardware["adapter_luid"]}
        if source == "pid":
            proof["target"] = child
    else:
        require(source == "adlx" and row["adlx_result"] == "0"
                and row["gpu_index"] == str(hardware["gpu_index"]) and row["gpu_name"] == hardware["gpu_name"],
                "ADLX acquisition or GPU identity mismatch")
        fields = ("gpu_usage_pct", "gpu_clock_mhz", "gpu_temp_c", "gpu_power_w", "gpu_vram_mb")
        vals = numbers(row, fields)
        require(vals[fields[0]] <= 100, "invalid ADLX utilization")
        values = dict(zip(("utilization", "clock_mhz", "temperature", "power", "vram"), map(round, vals.values())))
        timestamp = numeric_tick(row["adlx_timestamp_ms"])
        lo, hi = clock.bounds(timestamp, "tick")
        proof = {"adlx_timestamp_ms": timestamp, "adlx_clock_domain": "tick", "elapsed_ms": numeric_tick(row["elapsed_ms"]),
                 "gpu_index": hardware["gpu_index"], "gpu_name": hardware["gpu_name"],
                 "windows_session_id": numeric_tick(row["windows_session_id"])}
    future_limit = 2 * CLOCK_MARGIN if source == "adlx" else CLOCK_MARGIN + ANCHOR_MAX_SPAN
    require(lo <= received and hi <= received + future_limit,
            "future monitor capture")
    hi = min(hi, received)
    require(lo <= hi and received - lo < GAPS[source], "stale monitor at ingestion")
    return {"capture_lo_ms": lo, "capture_hi_ms": hi, "values": values, "proof": proof}
