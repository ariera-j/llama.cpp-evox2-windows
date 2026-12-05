"""One-run C3 supervisor. State and native signal decisions have one owner."""
import argparse
import ctypes as ct
from contextlib import contextmanager, nullcontext
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import secrets
import subprocess
import sys
import threading
import time

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from hip_i3_b1_interface import (audit_ro_gpu_qual_probe, check_b1_ready, driver_config, event_prefix,
                                 prepare_limited_gpu_probe)
from hip_i3_c3_contract import (ADLX_SECONDS, BDF, BINDING, CAPSULE_SCHEMA, COMMON_RAW, HERE, LIMITED, LIMITED_EXE, LIMITED_EXE_BYTES, LIMITED_SETTINGS, LIVE_PROFILES, PID_PROFILES, POST_LIMIT_MS, POST_MS,
                               PREFLIGHT_MS, PRE_MS, PRE_WINDOW_MS, PROFILES, PYTHON, RAW_NAMES, ROOT,
                               STAGING, MODEL, MODEL_ADLX_SECONDS, MODEL_BIN, MODEL_EXE, MODEL_FILE, MODEL_MTIME_FT,
                               MODEL_QUAL, MODEL_REF, MODEL_SHA, MODEL_SIZE, MODEL_DLLS, RO_PROBE_SHA, binding_path, capsule)
from hip_i3_c3_windows import (atomic_marker, audit_command, audit_synthetic_events, compare_snapshots,
                               event_command, monitor_commands, observe, pid_command, target_tickets, validate_snapshot)
from hip_i3_contract import ARENA, GIB, FULL, HEX, RUN, identity, integer, jsonl, keys, parse, pinned, raw_manifest, require, sha, validate_observed_gpu_binding, windows_path, write_json
from hip_i3_events import NamedEvents, now_ms, process_identity, terminate
from hip_i3_live_adapter import GAPS, Tail
from hip_i3_process_audit import CENSUS_VERSION, held_wrapper
from hip_i3_state import MONITOR_KEYS, Watch, validate_sample


def frames(stream, output):
    try:
        while True:
            data = stream.readline(65537)
            if not data:
                return
            require(data.endswith(b"\n") and len(data) <= 65536, "partial or oversized frame")
            frame = parse(data)
            require(type(frame) is dict, "non-object frame")
            output.put(frame)
    except (OSError, ValueError) as failure:
        output.put({"kind": "transport_error", "message": str(failure)})
    finally:
        output.put(None)


def send(stream, obj):
    data = memoryview(json.dumps(obj, separators=(",", ":"), ensure_ascii=True).encode("ascii") + b"\n")
    while data:
        written = stream.write(data)
        if not written:
            raise OSError("transport write made no progress")
        data = data[written:]
    stream.flush()


def worker(fn, *args):
    thread = threading.Thread(target=fn, args=args, daemon=True)
    thread.start()
    return thread


ACTIVE = ("waiting", "ready", "running")
OBSERVERS = ("ram", "host", "pid", "adlx", "events")
TERMINAL_IO_MS = 2000


def check_unredirected(candidate):
    for part in (candidate, *candidate.parents):
        info = part.lstat()
        require(not part.is_symlink() and not (getattr(info, "st_file_attributes", 0) & 0x400),
                f"reparse point in {candidate}")


class Gate(Watch):
    """C3 adds reservation before CreateProcess and a profile-scoped start gate."""
    def __init__(self, approval, emit):
        super().__init__(approval, emit)
        self.live = approval["profile"] in LIVE_PROFILES
        self.strict = approval["profile"] in PID_PROFILES
        self.limited = approval["profile"] == LIMITED
        self.model = approval["profile"] == MODEL
        self.deferred_pid = self.limited or self.model
        self.alloc_tick = None
        self.ram = None
        self.required = {"ram", "host", "adlx", "events"} if self.live else set(MONITOR_KEYS)
        self.running_required = self.required | ({"pid_ram", "pid"} if self.strict else {"pid_ram"} if self.live else set())
        self.gaps = self.gaps | GAPS
        self.sample_hi = {}
        self.proof = {}
        self.pre_ticks = {}
        self.spawn_tick = None
        self.started = None

    def fresh(self, now, names=None):
        if names is None and self.deferred_pid and "pid" not in self.samples:
            names = self.running_required - {"pid"}
        return all(name in self.samples and 0 <= now - self.samples[name] < self.gaps[name]
                   for name in (self.running_required if names is None else names))

    def violation(self, now, disconnect=False, monitor_alive=True):
        if self.phase not in ACTIVE:
            return None
        if disconnect:
            return "upstream disconnected"
        if now >= (self.lease if self.lease is not None else self.boot_deadline):
            return "upstream lease expired"
        if self.wall is not None and now >= self.wall:
            return "wall timeout"
        if self.phase == "ready" and now >= self.ready_deadline:
            return "driver readiness timeout"
        if not monitor_alive:
            return "monitor worker stopped"
        pid_epoch = self.started if self.limited else self.alloc_tick if self.model else None
        if pid_epoch is not None and "pid" not in self.samples and now - pid_epoch >= self.gaps["pid"]:
            return "PID GPU qualification deadline"
        stale = [name for name, tick in self.samples.items() if now - tick >= self.gaps[name]]
        if stale:
            return "monitor missing or stale: " + ",".join(sorted(stale))
        if self.phase == "running" and now - self.beat >= self.limits["heartbeat_ms"]:
            return "downstream heartbeat expired"
        return None

    def observed(self, now, row):
        require(self.phase in ACTIVE and self.violation(now) is None, "sample after deadline or stop")
        source = row["source"]
        require(source in self.running_required and row.get("missing") is None, row.get("missing") or "unknown source")
        tick, end, values = (row[k] for k in ("capture_lo_ms", "capture_hi_ms", "values"))
        integer(tick, 0, now, "capture lower bound")
        integer(end, tick, now, "capture upper bound")
        integer(row["received_ms"], end, now, "adapter receive tick")
        if source == "ram":
            self.ram = values
        names = [source]
        if self.live and source == "ram" and row["proof"]["phase"] == "Running":
            require(self.child and row["proof"]["target"] == self.child and tick >= self.spawn_tick,
                    "RAM process sample outside child lifetime")
            names.append("pid_ram")
        if self.deferred_pid and source == "pid":
            require(self.alloc_tick is not None and tick >= self.alloc_tick, "PID GPU capture predates allocation")
        if self.live and source == "pid":
            require(self.child and row["proof"]["target"] == self.child and tick >= self.spawn_tick,
                    "WDDM sample outside child lifetime")
        if self.live and source == "ram":
            require(row["proof"]["phase"] == ("Pre" if self.spawn_tick is None else row["proof"]["phase"])
                    and row["proof"]["phase"] != "Post"
                    and (self.phase != "running" or row["proof"]["phase"] == "Running"), "RAM phase outside gate")
        for name in names:
            gap = self.gaps[name]
            previous = self.samples.get(name)
            require(now - tick < gap and (previous is None or (tick > previous and end - previous < gap)),
                    f"invalid capture gap or stale capture: {name}")
        if source in MONITOR_KEYS or source == "pid":
            canonical = "monitor" if source == "pid" else source
            validate_sample(canonical, now, tick, values, {}, self.gaps, self.limits, self.phase == "running")
        if self.live and source == "adlx" and source in self.proof:
            require(all(row["proof"][key] > self.proof[source][key]
                        for key in ("adlx_timestamp_ms", "elapsed_ms")), "ADLX timestamp repeated or regressed")
        if self.live and source == "events":
            require(not row["proof"]["major"], "new major GPU/OS event")
        for name in names:
            self.samples[name] = tick
            self.sample_hi[name] = end
        self.proof[source] = row["proof"]
        if self.spawn_tick is None:
            self.pre_ticks.setdefault(source, end)
        reference = {key: row[key] for key in ("index", "row_sha256")} if self.live else {}
        if self.live and source == "ram":
            reference["pid_ram"] = "pid_ram" in names
        self.emit(now, "sample", source=source, capture_ms=tick, capture_hi_ms=end, values=values, **reference)

    def can_reserve(self, now):
        return (self.phase == "waiting" and self.lease is not None and self.violation(now) is None
                and self.fresh(now, self.required) and (not self.live or all(
                    self.samples[name] - self.pre_ticks[name] >= PRE_MS for name in ("ram", "adlx"))))

    def reserve(self, now):
        require(self.can_reserve(now), "wait-only spawn denied")
        self.spawn_tick = now
        self.wall = now + self.limits["wall_ms"]
        self.ready_deadline = now + self.deadlines["ready_ms"]
        self.phase = "ready"
        self.emit(now, "spawn_requested", wall_deadline_ms=self.wall, ready_deadline_ms=self.ready_deadline)

    def hold(self, now, observed):
        require(self.spawn_tick is not None and self.child is None, "unexpected child result")
        self.child = identity(*observed)
        self.emit(now, "spawn", child=self.child)

    def permit(self, now, claimed, actual, signal):
        require(self.fresh(now), "start requires all profile monitoring")
        self.ready(now, claimed, actual, signal)
        self.started = now

    def heartbeat(self, now, signal):
        require(self.fresh(now), "required heartbeat source missing")
        super().heartbeat(now, signal)


class Task:
    """A completion mailbox is independent of the bounded sample queue."""
    def __init__(self, action, *args):
        self.result = self.error = None

        def run():
            try:
                self.result = action(*args)
            except Exception as exc:
                self.error = exc

        self.thread = worker(run)

    def done(self):
        return not self.thread.is_alive()


class Processes:
    def __init__(self, directory, emit, *, identity_reader=process_identity, killer=terminate, factory=subprocess.Popen):
        self.directory, self.emit = directory, emit
        self.identity_reader, self.killer, self.factory = identity_reader, killer, factory
        self.pending, self.held, self.closed, self.failed, self.forced = {}, {}, {}, {}, set()
        self.force_attempted = set()

    def launch(self, name, argv):
        require(name not in self.pending | self.held | self.closed | self.failed, "duplicate process slot")

        def spawn():
            with (self.directory / f"{name}.stdout.log").open("xb") as out, (
                self.directory / f"{name}.stderr.log").open("xb") as err:
                return self.factory(argv, cwd=HERE, stdin=subprocess.DEVNULL, stdout=out, stderr=err)

        self.pending[name] = Task(spawn)

    def adopt(self, tick):
        new = []
        for name, task in tuple(self.pending.items()):
            if not task.done():
                continue
            del self.pending[name]
            if task.error:
                self.failed[name] = str(task.error)
                self.emit(tick, "process_error", role=name, reason=str(task.error))
                continue
            process = task.result
            # Always retain the handle even if native identity lookup fails.
            self.held[name] = (process, None)
            try:
                actual = self.identity_reader(process)
                self.held[name] = (process, identity(*actual))
                self.emit(tick, "process_held", role=name, identity=actual)
                new.append((name, actual))
            except (OSError, ValueError) as exc:
                self.failed[name] = str(exc)
                self.emit(tick, "process_error", role=name, reason=str(exc))
        return new

    def reap(self, tick):
        result = []
        for name, (process, claimed) in tuple(self.held.items()):
            code = process.poll()
            if code is None:
                continue
            try:
                verified = claimed is not None and (os.name != "nt" or self.identity_reader(process) == claimed)
            except (OSError, ValueError):
                verified = False
            if os.name == "nt":
                process._handle.Close()
            del self.held[name]
            row = {"identity": claimed, "code": code, "handle_closed": True, "identity_confirmed": verified}
            self.closed[name] = row
            self.emit(tick, "process_exit", role=name, **row)
            result.append((name, row))
        return result

    def force(self, name):
        entry = self.held.get(name)
        if entry is None or name in self.force_attempted:
            return
        self.force_attempted.add(name)
        process, saved = entry
        require(saved is not None and self.identity_reader(process) == saved, f"held identity unconfirmed: {name}")
        if process.poll() is None:
            self.killer(process)
            self.forced.add(name)


def pipe_chunks(fd, stop):
    if os.name == "nt":
        import msvcrt
        from ctypes import wintypes as w
        from hip_i3_events import kernel, native
        native(kernel, "PeekNamedPipe", w.BOOL, w.HANDLE, ct.c_void_p, w.DWORD,
               ct.POINTER(w.DWORD), ct.POINTER(w.DWORD), ct.POINTER(w.DWORD))
        handle = msvcrt.get_osfhandle(fd)

        def available():
            count = w.DWORD()
            if not kernel.PeekNamedPipe(handle, None, 0, None, ct.byref(count), None):
                error = ct.get_last_error()
                if error in (109, 232, 233):
                    return -1
                raise ct.WinError(error)
            return count.value
    else:
        import select

        def available():
            return 4096 if select.select([fd], [], [], 0)[0] else 0

    while not stop.is_set():
        count = available()
        if count < 0:
            return
        if count == 0:
            stop.wait(0.01)
            continue
        data = os.read(fd, min(count, 4096))
        if not data:
            return
        yield data


class Transport:
    def __init__(self, input_stream, output_stream):
        self.inbox, self.outbox = queue.Queue(32), queue.Queue(32)
        self.cancel, self.disconnected = threading.Event(), threading.Event()

        def read():
            buffer = b""
            try:
                for chunk in pipe_chunks(input_stream.fileno(), self.cancel):
                    buffer += chunk
                    while b"\n" in buffer:
                        line, buffer = buffer.split(b"\n", 1)
                        require(len(line) < 65536, "oversized renewal")
                        self.inbox.put_nowait(parse(line))
                    require(len(buffer) < 65536, "oversized partial renewal")
                require(not buffer, "partial renewal at EOF")
            finally:
                if not self.cancel.is_set():
                    self.disconnected.set()

        def write():
            try:
                while True:
                    frame = self.outbox.get()
                    if frame is None:
                        return
                    send(output_stream, frame)
                    if frame["kind"] == "final":
                        return
            except OSError:
                self.disconnected.set()
                raise

        self.reader, self.writer = Task(read), Task(write)

    def emit(self, frame):
        self.outbox.put_nowait(frame)

    def end(self, frame=None):
        self.cancel.set()
        try:
            self.emit(frame)
        except queue.Full:
            return False
        self.reader.thread.join(0.25)
        self.writer.thread.join(2)
        return self.reader.done() and self.writer.done() and self.writer.error is None


def handshake(path, cancel, count=2):
    while not cancel.is_set():
        try:
            with path.open("rb") as stream:
                lines = tuple(stream.readline(32769) for _ in range(count))
        except FileNotFoundError:
            lines = (b"",)
        require(max(map(len, lines)) <= 32768, "oversized child output")
        if all(line.endswith(b"\n") for line in lines):
            return lines
        cancel.wait(0.01)
    return None


def checked_handshake(lines, cfg, child, floor, now, *, native=False):
    require(lines is not None, "missing fixture readiness")
    first, second = map(parse, lines)
    utc = {"utc_filetime_100ns"} if native else set()
    keys(first, {"schema", "seq", "kind", "ticks_ms", "process", "config"} | utc, "limits")
    keys(second, {"schema", "seq", "kind", "ticks_ms", "pid", "process_start_100ns"} | utc, "driver_ready")
    if native:
        stamp = integer(first["utc_filetime_100ns"], child[1], FULL, "limits FILETIME")
        integer(second["utc_filetime_100ns"], stamp, FULL, "ready FILETIME")
    observed = check_b1_ready(*lines, cfg, child)
    integer(first["ticks_ms"], floor, now, "limits tick")
    integer(second["ticks_ms"], first["ticks_ms"], now, "ready tick")
    return observed


def limited_ready(line, child, floor, now):
    row = parse(line)
    keys(row, {"schema", "seq", "phase", "ticks_ms", "utc_filetime_100ns",
               "pid", "creation_filetime", "alloc_bytes"}, "limited probe readiness")
    require(type(row["schema"]) is int and row["schema"] == 1
            and type(row["seq"]) is int and row["seq"] == 1 and row["phase"] == "probe_ready"
            and row["alloc_bytes"] == LIMITED_SETTINGS["alloc_bytes"]
            and identity(row["pid"], row["creation_filetime"]) == child, "limited probe readiness mismatch")
    integer(row["ticks_ms"], floor, now, "probe readiness tick")
    integer(row["utc_filetime_100ns"], child[1], FULL, "probe readiness FILETIME")
    return child


def limited_alloc(lines, start, now):
    rows = list(map(parse, lines))
    require([r["phase"] for r in rows] == ["probe_ready", "pre_hip_init", "identified", "pre_alloc", "post_alloc"],
            "unexpected limited probe allocation prefix")
    for seq, row in enumerate(rows, 1):
        require(type(row["schema"]) is int and row["schema"] == 1
                and type(row["seq"]) is int and row["seq"] == seq, "limited probe sequence")
        if seq > 1:
            start = integer(row["ticks_ms"], start, now, "probe allocation phase tick")
    ident, pre, alloc = rows[2:]
    require(ident["node_count"] == 1 and ident["bdf"] == LIMITED_SETTINGS["gpu_binding"]["hip_bdf"]
            and ident["arch"].split(":")[0] == "gfx1151",
            "limited probe identity mismatch")
    require(windows_path(ident["hip_path"]) == LIMITED_EXE.with_name("amdhip64_7.dll"),
            "limited probe HIP path mismatch")
    request = LIMITED_SETTINGS["alloc_bytes"]
    require(pre["mem_ok"] is True and pre["avail_phys"] >= request + LIMITED_SETTINGS["ram_floor_bytes"]
            and pre["avail_commit"] >= request + LIMITED_SETTINGS["commit_floor_bytes"]
            and pre["dxgi_local_hr"] == pre["dxgi_nonlocal_hr"] == "0x00000000"
            and pre["dxgi_local_budget"] - pre["dxgi_local_usage"] >= request + LIMITED_SETTINGS["budget_floor_bytes"]
            and pre["hip_mem_rc"] == 0 and request <= pre["hip_free"] <= pre["hip_total"]
            and alloc["alloc_bytes"] == request and type(alloc["hip_malloc_rc"]) is int and alloc["hip_malloc_rc"] == 0,
            "limited probe allocation or full-charge sample mismatch")
    return alloc["ticks_ms"]


def model_arena_record(row):
    return (row.get("kind") == "sample" and row.get("phase") == "post_arena" and row.get("label") == "ROCm0"
            and row.get("allow") is True and type(row.get("request_bytes")) is int and row["request_bytes"] == ARENA)


def await_model_arena(path, cancel):
    tail = Tail(path, csv_format=False)
    try:
        while not cancel.is_set():
            for row, origin in tail.poll():
                if model_arena_record(row):
                    return row, origin
            cancel.wait(0.025)
        return None
    finally:
        tail.close()


def model_qualification(approval, binding, boot, raw):
    gpu = approval["limits"]["gpu_binding"]
    expected = {windows_path(k): v for k, v in approval["pins"].items()}
    require(hashlib.sha256(raw).hexdigest() == expected[MODEL_QUAL], "GPU qualification digest")
    envelope = parse(raw)
    keys(envelope, {"boot_filetime", "phase1", "probe_exit", "probe_sha256", "hip_pins"}, "GPU boot qualification")
    require(envelope["probe_sha256"] == RO_PROBE_SHA and type(envelope["probe_exit"]) is int and envelope["probe_exit"] == 0
            and envelope["hip_pins"] == {name: MODEL_DLLS[name] for name in
                                       ("amdhip64_7.dll", "amd_comgr.dll", "rocm_kpack.dll")},
            "unapproved read-only probe or HIP runtime pins")
    cfg = envelope["phase1"]
    require(type(envelope["boot_filetime"]) is int and envelope["boot_filetime"] == boot
            and cfg["creation_filetime"] >= boot, "stale GPU boot qualification")
    require(cfg["qualification_ok"] is True, "read-only GPU probe qualified=false")
    ro = audit_ro_gpu_qual_probe(cfg, exit_code=0, expected_bdf=gpu["hip_bdf"],
                                 expected_luid_high=gpu["adapter_luid_high"], expected_luid_low=gpu["adapter_luid_low"])
    require(ro["hip_runtime_version"] == approval["limits"]["hip_runtime_version"]
            and cfg["hip"]["integrated"] == 1 and cfg["dxgi"]["dedicated_video_memory"] == 102895403008,
            "unexpected qualified HIP runtime or UMA size")
    local, nonlocal_group = (cfg["dxgi"][group] for group in ("local_after", "nonlocal_after"))
    require(local["hr"] == nonlocal_group["hr"] == "0x00000000"
            and all(type(v) is int for v in (local["budget"], local["current_usage"],
                    nonlocal_group["budget"], nonlocal_group["current_usage"]))
            and local["budget"] - local["current_usage"] >= ARENA + 4 * GIB
            and nonlocal_group["budget"] == nonlocal_group["current_usage"] == 0
            and ro["hip_mem_free"] >= ARENA + 4 * GIB, "read-only qualification has insufficient GPU budget")
    validate_observed_gpu_binding(gpu, binding, observed_boot_start_filetime=boot, observed_node_count=ro["node_count"])
    return ro


def model_argv(approval, directory):
    output = windows_path(str(directory))
    require(output.name == approval["run_id"], "model output run mismatch")
    return [str(p) for p in (MODEL_EXE, MODEL_FILE, output / "driver.jsonl",
                             output / "driver-config.json", MODEL_REF)] + ["none", event_prefix(approval["run_id"])]


def model_capacity(ram):
    require(ram["available"] >= 16 * GIB and ram["limit"] - ram["commit"] > ARENA + 4 * GIB,
            "experiment host start RAM or full commit charge failed")


def check_model_pin(record):
    require(record == {"path": str(MODEL_FILE), "size": MODEL_SIZE, "mtime_filetime": MODEL_MTIME_FT,
                       "sha256": MODEL_SHA}, "fixed single-shard model pin mismatch")


@contextmanager
def verified_model(approval):
    import msvcrt
    from ctypes import wintypes as w
    from hip_i3_events import kernel, native, check
    candidate = Path(MODEL_FILE)
    check_unredirected(candidate)
    native(kernel, "CreateFileW", w.HANDLE, w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE)
    handle = kernel.CreateFileW(str(candidate), 0x80000000, 1, None, 3, 0x08000000, None)
    check(handle not in (None, ct.c_void_p(-1).value))
    try:
        descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except OSError:
        kernel.CloseHandle(handle)
        raise
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        mtime = 116444736000000000 + info.st_mtime_ns // 100
        require(info.st_size == MODEL_SIZE and mtime == MODEL_MTIME_FT, "unexpected model size or mtime")
        digest = hashlib.sha256()
        while block := stream.read(8 * 1024 * 1024):
            require(real_utc() < approval["expires_utc"], "approval expired during model pin verification")
            digest.update(block)
        record = {"path": str(MODEL_FILE), "size": info.st_size, "mtime_filetime": mtime, "sha256": digest.hexdigest()}
        check_model_pin(record)
        yield record


def windows_session():
    from ctypes import wintypes as w
    from hip_i3_events import check, kernel, native
    native(kernel, "ProcessIdToSessionId", w.BOOL, w.DWORD, ct.POINTER(w.DWORD))
    identifier = w.DWORD()
    check(kernel.ProcessIdToSessionId(os.getpid(), ct.byref(identifier)))
    return identifier.value


def event_presence(prefix, expected):
    if os.name != "nt":
        return
    from hip_i3_events import kernel, SUFFIX
    results = {}
    for suffix in SUFFIX:
        ct.set_last_error(0)
        handle = kernel.OpenEventW(0x100000, False, f"{prefix}-{suffix}")
        if handle:
            require(kernel.CloseHandle(handle), "event probe handle closure failed")
            require(expected, "named event remained open")
            results[suffix] = 0
        else:
            error = ct.get_last_error()
            require(not expected and error == 2, "named event presence unconfirmed")
            results[suffix] = error
    return results


def check_binding(raw, hardware):
    require(hashlib.sha256(raw).hexdigest() == hardware["binding_sha256"], "adapter binding digest")
    row = parse(raw)
    keys(row, {"adapter_luid", "gpu_index", "gpu_name", "method", "boot_filetime", "pci_instance", "adlx_sha256",
               "hip_bdf", "setupapi_bdf", "wddm_bdf"}, "adapter binding")
    integer(row["boot_filetime"], 1, FULL, "binding boot FILETIME")
    require(type(row["gpu_index"]) is int and all(row[k] == hardware[k] for k in
                ("adapter_luid", "gpu_index", "gpu_name", "pci_instance", "adlx_sha256"))
            and row["method"] == "adlx-pnp-setupapi-hip-wddm-v1"
            and type(row["hip_bdf"]) is str and BDF.fullmatch(row["hip_bdf"])
            and row["hip_bdf"] == row["setupapi_bdf"] == row["wddm_bdf"],
            "adapter binding evidence mismatch")
    return row


def real_utc():
    return time.time()


def verified_pins(approval):
    for name, digest in approval["pins"].items():
        if approval["profile"] == MODEL and windows_path(name) == MODEL_FILE:
            continue  # The read-only handle remains held through child closure.
        candidate = Path(name)
        check_unredirected(candidate)
        pinned(candidate, digest)


class Run:
    def __init__(self, directory, approval, approval_hash, sid, input_stream, output_stream, *, wrapper=None, model_pin=None):
        self.model_pin = model_pin
        self.directory, self.approval, self.approval_hash = directory, approval, approval_hash
        self.owner = identity(*process_identity())
        self.wrapper = wrapper
        self.prefix = event_prefix(approval["run_id"])
        self.live = approval["profile"] in LIVE_PROFILES
        self.events = NamedEvents(self.prefix, directory, create=True, sid=sid)
        self.timeline = []
        self.gate = Gate(approval, self.emit)
        self.processes = Processes(directory, self.emit)
        self.transport = Transport(input_stream, output_stream)
        self.sid = sid
        self.session = windows_session() if os.name == "nt" else None
        self.pre_audit = None
        self.inbox = queue.Queue(32)
        self.cancel, self.drain_requested = threading.Event(), threading.Event()
        self.state = {"workers": {}, "cursors": {}}
        self.tasks = {}
        self.cfg = driver_config(approval["limits"], self.owner)
        self.config_hash = None
        self.stop_tick = self.exit_tick = None
        self.fault_tick = None
        self.failed = False
        self.unconfirmed = False
        self.next_challenge, self.challenge = 0, None
        self.synthetic_ticks = {}
        self.post_first, self.post_last = {}, {}
        self.event_cursors = {}

    def emit(self, tick, kind, **fields):
        require(not self.timeline or tick >= self.timeline[-1]["ticks_ms"], "supervisor clock regressed")
        self.timeline.append({"seq": len(self.timeline) + 1, "ticks_ms": tick, "kind": kind, **fields})

    def launch(self, name, argv):
        tick = now_ms()
        self.emit(tick, "process_requested", role=name, argv=argv)
        self.processes.launch(name, argv)

    def marker(self, name):
        if name not in self.tasks:
            self.tasks[name] = Task(atomic_marker, self.directory, name)

    def task_errors(self):
        return [f"{name}: {task.error}" for name, task in self.tasks.items() if task.done() and task.error]

    def stop(self, reason):
        tick = now_ms()
        if self.stop_tick is not None:
            return
        self.stop_tick = tick
        if self.gate.phase in ACTIVE:
            self.gate.stop(tick, reason, self.events.signal)
            if self.gate.child is None:
                self.events.signal("stop")
                self.emit(tick, "stop_latched")
        else:
            self.emit(tick, "audit_error", reason=reason)
        if self.gate.started is None or self.approval["fault"] != "ram-update-stall" or reason != "monitor missing or stale: pid_ram,ram":
            self.failed = True

    def uncertainty(self, reason):
        self.unconfirmed = True
        self.emit(now_ms(), "operator_required", reason=reason)

    def sweep(self):
        for name, ident in self.processes.adopt(now_ms()):
            if name == "child":
                self.gate.hold(now_ms(), ident)
                if self.stop_tick is None:
                    failure = self.active_error(now_ms())
                    if failure:
                        self.stop(failure)
                if self.stop_tick is not None:
                    self.emit(now_ms(), "late_process", role=name)
                    continue
                self.state["child"] = ident
                if self.gate.limited:
                    log = self.directory / "child.stdout.log"
                    self.tasks["handshake"] = Task(handshake, log, self.cancel, 1)
                    self.tasks["allocation"] = Task(handshake, log, self.cancel, 5)
                else:
                    log = self.directory / "driver.jsonl"
                    self.tasks["handshake"] = Task(handshake, log, self.cancel)
                    if self.gate.model:
                        self.tasks["model_arena"] = Task(await_model_arena, log, self.cancel)
                if self.live:
                    target_name = MODEL_EXE.stem if self.gate.model else LIMITED_EXE.stem if self.gate.limited else "python"
                    self.tasks["attach"] = Task(target_tickets, self.directory, ident, target_name)
                    if self.gate.strict and not self.gate.deferred_pid:
                        self.launch("pid", pid_command(self.directory, self.approval, ident))
            elif name in OBSERVERS:
                self.state["workers"][name] = ident
                if self.stop_tick is not None:
                    self.emit(now_ms(), "late_process", role=name)
        for name, row in self.processes.reap(now_ms()):
            if not row["identity_confirmed"]:
                self.uncertainty(f"{name} exit identity unconfirmed")
            if name == "child":
                self.exit_tick = now_ms()
                if self.gate.deferred_pid and (not self.gate.fresh(self.exit_tick) or "pid" not in self.gate.samples):
                    self.failed = True
                    self.emit(self.exit_tick, "audit_error", reason="child exited without fresh qualified PID monitoring")
                if row["identity_confirmed"]:
                    self.gate.exit(self.exit_tick, row["code"], row["identity"])
                if self.live:
                    self.marker("ram-exited")
            elif name in OBSERVERS and self.gate.phase in ACTIVE and self.stop_tick is None:
                self.stop(f"monitor worker stopped: {name}")

    def guarded(self, signal):
        now = now_ms()
        child = self.processes.held.get("child")
        require(self.stop_tick is None and self.active_error(now) is None and self.gate.fresh(now)
                and child is not None and child[0].poll() is None and process_identity(child[0]) == child[1],
                "signal deadline, child, or authority expired")
        require(self.active_error(now_ms()) is None, "signal conditions changed after identity verification")
        now = now_ms()
        require(self.stop_tick is None and self.gate.violation(now, self.transport.disconnected.is_set()) is None
                and self.gate.fresh(now) and real_utc() < self.approval["expires_utc"],
                "signal deadline, stop state or freshness changed after identity verification")
        self.events.signal(signal)

    def active_error(self, now):
        why = self.gate.violation(now, self.transport.disconnected.is_set())
        if why:
            return why
        if real_utc() >= self.approval["expires_utc"]:
            return "approval expired"
        if self.processes.failed:
            return str(self.processes.failed)
        failures = self.task_errors()
        if failures:
            return failures[0]
        observation = self.tasks.get("observe")
        if observation is not None and observation.done():
            return "monitor worker stopped"
        for name in OBSERVERS:
            entry = self.processes.held.get(name)
            if entry is not None and entry[0].poll() is not None:
                child = self.processes.held.get("child")
                if name != "pid" or child is None or child[0].poll() is None:
                    return f"monitor worker stopped: {name}"
        return None

    def renew(self, now):
        if self.challenge is None and now >= self.next_challenge:
            nonce = secrets.token_hex(16)
            self.challenge = (nonce, now + self.gate.deadlines["lease_ms"])
            self.transport.emit({"kind": "challenge", "nonce": nonce})
            self.emit(now, "challenge", nonce=nonce, deadline_ms=self.challenge[1])
        if self.transport.inbox.empty():
            return
        frame = self.transport.inbox.get_nowait()
        now = now_ms()
        require(self.active_error(now) is None and self.challenge
                and frame == {"kind": "renew", "nonce": self.challenge[0]}, "invalid or late C3 renewal")
        self.gate.renew(now, self.challenge[1])
        self.challenge = None
        self.next_challenge = now + self.gate.deadlines["renew_ms"]

    def synthetic(self, now):
        from hip_i3_contract import GIB
        values = {
            "ram": {"available": 32*GIB, "commit": 10*GIB, "limit": 128*GIB},
            "monitor": dict.fromkeys(MONITOR_KEYS["monitor"], 0),
            "adlx": {"vram": 0, "utilization": 0, "temperature": 40, "power": 10, "clock_mhz": 300},
        }
        for name, data in values.items():
            if now >= self.synthetic_ticks.get(name, 0):
                self.gate.observed(now, dict(source=name, capture_lo_ms=now, capture_hi_ms=now,
                                             received_ms=now, proof={}, values=data))
                self.synthetic_ticks[name] = now + (250 if name == "ram" else 2000)

    def consume(self, active):
        for _ in range(32):
            try:
                row = self.inbox.get_nowait()
            except queue.Empty:
                return
            name = row["source"]
            child = self.processes.held.get("child") if active else None
            if child is not None and child[0].poll() is not None:
                self.sweep()
                active = False
            if self.failed and not active and not self.gate.model:
                continue
            if row["missing"] is not None:
                self.failed = True
                if active:
                    raise ValueError(f'{name}: {row["missing"]}')
                continue
            if name == "events":
                self.event_cursors = row["proof"]["cursors"]
                if row["proof"]["major"]:
                    self.failed = True
                    if active:
                        raise ValueError("new major GPU/OS event")
            if active:
                if name == "ram" and self.fault_tick is not None:
                    continue
                # A positive-width capture can straddle spawn; preserve it without credit.
                if self.gate.spawn_tick is not None and name in ("ram", "pid") and (
                    row["capture_lo_ms"] < self.gate.spawn_tick <= row["capture_hi_ms"]
                ):
                    continue
                self.gate.observed(now_ms(), row)
            elif self.exit_tick is not None and name in ("ram", "host", "adlx"):
                if row["capture_lo_ms"] < self.exit_tick:
                    continue
                if name == "ram" and row["proof"]["phase"] != "Post":
                    self.failed = True
                    continue
                self.post_first.setdefault(name, row)
                self.post_last[name] = row

    def preflight(self):
        if self.live:
            # The approved record is supplied by the operator for the chosen existing binary and session.
            source = Path(binding_path(self.approval["profile"])).read_bytes()
            if self.gate.limited:
                self.binding_bytes = source
                require(Path(LIMITED_EXE).stat().st_size == LIMITED_EXE_BYTES, "limited probe EXE size mismatch")
                blocked = ("HIP_VISIBLE_DEVICES", "ROCR_VISIBLE_DEVICES", "CUDA_VISIBLE_DEVICES",
                           "GPU_DEVICE_ORDINAL", "HSA_OVERRIDE_GFX_VERSION", "HIP_LAUNCH_BLOCKING",
                           "AMD_SERIALIZE_COPY")
                require(not any(key in os.environ for key in blocked), "unexpected HIP environment override")
                # Default Windows imports can be loaded before main tightens the DLL search.
                require({p.name.casefold() for p in Path(LIMITED_EXE.parent).iterdir()
                         if p.suffix.casefold() == ".dll"} ==
                        {windows_path(name).name for name in LIMITED_SETTINGS["pins"] if name.endswith(".dll")},
                        "unexpected limited probe application DLL inventory")
            binding = check_binding(source, self.approval["hardware"])
            with (self.directory / "adapter-binding.json").open("xb") as target:
                target.write(source)
        self.probe_events(True)
        write_json(self.directory / "driver-config.json", self.cfg)
        self.config_hash = sha(self.directory / "driver-config.json")
        if self.session is not None:
            self.pre_audit = self.snapshot("pre")
        if self.live:
            require(binding["boot_filetime"] == self.pre_audit["boot_filetime"],
                    "adapter binding belongs to a different OS boot")
            if self.gate.model:
                qual = Path(MODEL_QUAL).read_bytes()
                model_qualification(self.approval, source, self.pre_audit["boot_filetime"], qual)
                (self.directory / MODEL_QUAL.name).write_bytes(qual)
                check_model_pin(self.model_pin)
                write_json(self.directory / "model-pin.json", self.model_pin)
            self.state["cursors"] = self.pre_audit["cursors"]
            self.state["session"] = self.session
        now = now_ms()
        self.gate.boot_deadline = now + self.gate.deadlines["lease_ms"]
        self.emit(now, "supervisor", run_id=self.approval["run_id"], profile=self.approval["profile"],
                  scope=self.approval["scope"], supervisor=self.owner, prefix=self.prefix,
                  approval_sha256=self.approval_hash, first_lease_deadline_ms=self.gate.boot_deadline)
        self.emit(now, "config", sha256=self.config_hash)
        if self.live:
            for name, argv in monitor_commands(self.directory, self.approval, self.owner, self.state["cursors"]).items():
                self.launch(name, argv)
            self.tasks["observe"] = Task(observe, self.directory, self.approval, self.inbox, self.cancel,
                                         self.drain_requested, self.state)
        return now

    def probe_events(self, present):
        if self.session is not None:
            evidence = event_presence(self.prefix, present)
            self.emit(now_ms(), "named_events", present=present, session=self.session, results=evidence)

    def snapshot(self, role):
        run_id = self.approval["run_id"]
        event_worker = self.state["workers"].get("events") if role == "post" and self.live else None
        self.launch(role, audit_command(self.owner, run_id, role, live=self.live, no_cim=self.gate.model))

        def read(record):
            raw = parse((self.directory / f"{role}.stdout.log").read_bytes())
            return validate_snapshot(raw, run_id, role, self.owner, record["identity"], event_worker, wrapper=self.wrapper)

        return self.wait_audit(role, read)

    def wait_audit(self, role, read):
        deadline = now_ms() + PREFLIGHT_MS
        snapshot_task = None
        while now_ms() < deadline:
            self.sweep()
            require(not self.transport.disconnected.is_set() and real_utc() < self.approval["expires_utc"],
                    f"{role} audit authority expired")
            require(not self.processes.failed, f"{role} audit process failed")
            if role == "post":
                self.consume(False)
            if role in self.processes.closed and snapshot_task is None:
                record = self.processes.closed[role]
                require(record["code"] == 0 and record["identity_confirmed"], f"{role} audit did not complete")
                snapshot_task = self.tasks[role + "-snapshot"] = Task(read, record)
            if snapshot_task is not None and snapshot_task.done():
                require(snapshot_task.error is None, f"{role} snapshot: {snapshot_task.error}")
                return snapshot_task.result
            time.sleep(0.005)
        raise ValueError(f"{role} audit deadline")

    def limited_argv(self):
        ram = self.gate.ram
        return prepare_limited_gpu_probe(
            LIMITED_SETTINGS | {"run_id": self.approval["run_id"]}, str(LIMITED_EXE),
            observed_binding_bytes=self.binding_bytes,
            observed_boot_start_filetime=self.pre_audit["boot_filetime"],
            observed_node_count=1,  # Same-boot Phase 1 evidence. The child repeats the node check.
            available_ram_bytes=ram["available"], available_commit_bytes=ram["limit"] - ram["commit"],
        )["argv"]

    def active(self, opened):
        while self.gate.phase in ACTIVE and self.stop_tick is None:
            now = now_ms()
            error = self.active_error(now)
            if error:
                self.stop(error)
                break
            self.sweep()
            if self.exit_tick is not None or self.stop_tick is not None:
                break
            if self.live:
                if self.approval["fault"] == "ram-update-stall" and self.fault_tick is None and (
                    self.gate.started is not None and now - self.gate.started >= 1500
                ):
                    self.fault_tick = now_ms()
                    self.emit(self.fault_tick, "fault_injected", source="ram", method="forwarding-stall")
                self.consume(True)
            else:
                self.synthetic(now_ms())
            if self.exit_tick is not None:
                break
            self.renew(now_ms())
            now = now_ms()
            if self.gate.can_reserve(now):
                self.gate.reserve(now)
                require(self.active_error(now_ms()) is None, "spawn conditions changed")
                argv = self.limited_argv() if self.gate.limited else [
                    sys.executable, "-I", "-B", str(HERE / "hip_i3_c3_fixture.py"),
                    str(self.directory), self.approval["run_id"], self.config_hash]
                if self.gate.model:
                    model_capacity(self.gate.ram)
                    argv = model_argv(self.approval, self.directory)
                self.launch("child", argv)
            elif self.gate.phase == "waiting" and now - opened >= PRE_WINDOW_MS:
                self.stop("pre-window deadline")
            elif self.gate.phase == "ready" and self.gate.child is not None and self.gate.fresh(now):
                task = self.tasks["handshake"]
                if task.done():
                    if self.gate.limited:
                        self.limited_argv()  # Recheck live capacity before opening the start event.
                        claimed = limited_ready(task.result[0], self.gate.child, self.gate.spawn_tick, now)
                    else:
                        if self.gate.model:
                            model_capacity(self.gate.ram)
                        claimed = checked_handshake(task.result, self.cfg, self.gate.child, self.gate.spawn_tick, now,
                                                    native=self.gate.model)
                    require(self.active_error(now_ms()) is None, "readiness deadline exceeded")
                    self.gate.permit(now_ms(), claimed, self.gate.child, self.guarded)
            elif self.gate.phase == "running":
                if self.gate.limited and "allocation" in self.tasks and self.tasks["allocation"].done():
                    lines = self.tasks.pop("allocation").result
                    self.gate.alloc_tick = limited_alloc(lines, self.gate.started, now)
                    self.launch("pid", pid_command(self.directory, self.approval, self.gate.child))
                if self.gate.model and "model_arena" in self.tasks and self.tasks["model_arena"].done():
                    row, origin = self.tasks.pop("model_arena").result
                    captured = origin["received_ms"]
                    self.gate.alloc_tick = integer(row["ticks_ms"], self.gate.started, captured, "model post-arena tick")
                    require(0 <= now_ms() - self.gate.alloc_tick < self.gate.gaps["pid"], "late model arena evidence")
                    self.emit(now_ms(), "model_arena", driver_seq=row["seq"], capture_ms=self.gate.alloc_tick,
                              received_ms=captured, row_sha256=origin["row_sha256"])
                    self.launch("pid", pid_command(self.directory, self.approval, self.gate.child))
                if now - self.gate.beat >= self.gate.deadlines["heartbeat_interval_ms"]:
                    self.gate.heartbeat(now, self.guarded)
            time.sleep(0.005)

    def stop_children(self, roles, deadline, grace):
        while now_ms() < deadline:
            self.sweep()
            if not (set(self.processes.pending) | set(self.processes.held)) & roles:
                return
            if now_ms() >= grace:
                for role in sorted(set(self.processes.held) & roles):
                    if role in self.processes.force_attempted:
                        continue
                    try:
                        if role == "child":
                            self.gate.escalate(now_ms(), self.processes.held[role][1], lambda: self.processes.force(role))
                        else:
                            self.processes.force(role)
                            self.emit(now_ms(), "monitor_terminate", role=role)
                    except (OSError, ValueError) as exc:
                        self.processes.force_attempted.add(role)
                        self.uncertainty(str(exc))
            time.sleep(0.01)
        self.uncertainty("pending process creation or held process exit exceeded confirmation deadline")

    def postflight(self):
        if self.session is None or self.exit_tick is None:
            return
        if not self.live:
            if self.pre_audit is None:
                return
            post = self.snapshot("post")
            compare_snapshots(self.pre_audit, post)
            self.launch("events", event_command(self.directory, self.owner, self.pre_audit["cursors"], self.approval["run_id"], once=True))
            cursors = self.wait_audit("events", lambda _: audit_synthetic_events(
                jsonl(self.directory / "events.jsonl"), self.pre_audit, post))
            self.emit(now_ms(), "synthetic_event_audit", cursors=cursors)
            return
        if self.gate.started is None or (self.failed and not self.gate.model):
            return
        # Cooperative collection keeps the child deadlines unchanged. ADLX is finite and exits on its own.
        close_at = self.exit_tick + POST_LIMIT_MS
        duration = MODEL_ADLX_SECONDS if self.gate.model else ADLX_SECONDS
        adlx_end = self.timeline[0]["ticks_ms"] + PREFLIGHT_MS + duration * 1000 + 5000
        while now_ms() < adlx_end:
            self.sweep()
            self.consume(False)
            if self.failed and not self.gate.model:
                return
            if all(name in self.post_last and
                   self.post_last[name]["capture_lo_ms"] - self.post_first[name]["capture_hi_ms"] >= POST_MS
                   for name in ("ram", "host", "adlx")):
                self.marker("host-stop")
                if {"ram", "host", "adlx"} <= set(self.processes.closed):
                    break
            elif now_ms() >= close_at:
                raise ValueError("live post coverage deadline")
            time.sleep(0.01)
        require({"ram", "host", "adlx"} <= set(self.processes.closed)
                and all(self.processes.closed[k]["code"] == 0 for k in ("ram", "host", "adlx")),
                "monitor completion unconfirmed")
        post = self.snapshot("post")
        compare_snapshots(self.pre_audit, post)
        event_end = now_ms() + GAPS["events"]
        while now_ms() < event_end:
            self.consume(False)
            if all(self.event_cursors.get(k, 0) >= v for k, v in post["cursors"].items()):
                break
            time.sleep(0.01)
        require(all(self.event_cursors.get(k, 0) >= v for k, v in post["cursors"].items()),
                "post event cursor not covered")
        self.marker("events-stop")
        end = now_ms() + self.gate.deadlines["grace_ms"]
        self.stop_children({"events", "pid"}, end, end)
        self.drain_requested.set()
        while not self.tasks["observe"].done() and now_ms() < end:
            self.consume(False)
            time.sleep(0.005)
        self.consume(False)
        require(self.tasks["observe"].done() and not self.task_errors(), "observation close unconfirmed")

    def cleanup(self):
        if self.stop_tick is not None and self.exit_tick is None and (
            "child" in self.processes.pending or "child" in self.processes.held
        ):
            self.stop_children({"child"}, self.gate.confirm, self.gate.grace)
        try:
            self.postflight()
        except Exception as exc:
            self.failed = True
            self.emit(now_ms(), "audit_error", reason=str(exc))
        self.cancel.set()
        for name, role in (("ram-stop", "ram"), ("host-stop", "host"), ("events-stop", "events"), ("pid-stop", "pid")):
            if role in self.processes.pending or role in self.processes.held:
                self.marker(name)
        now = now_ms()
        self.stop_children(set(OBSERVERS) | {"pre", "post"}, now + 10000, now + 5000)
        end = now_ms() + TERMINAL_IO_MS
        while any(not t.done() for t in self.tasks.values()) and now_ms() < end:
            time.sleep(0.005)
        if any(not t.done() for t in self.tasks.values()) or self.processes.pending or self.processes.held:
            self.uncertainty("worker or held process remains active")
        if self.task_errors():
            self.failed = True
            self.emit(now_ms(), "audit_error", reason="; ".join(self.task_errors()))
        self.events.close()
        try:
            self.probe_events(False)
        except (OSError, ValueError) as exc:
            self.uncertainty(str(exc))

    def finish(self):
        self.transport.cancel.set()
        self.transport.reader.thread.join(0.25)
        if not self.transport.reader.done() or self.transport.writer.done():
            self.uncertainty("transport worker unavailable at terminal handoff")
        expected_code = 2 if self.approval["fault"] != "none" else 0
        complete = (not self.failed and not self.unconfirmed and self.exit_tick is not None
                    and self.processes.closed["child"]["code"] == expected_code)
        role_pending = sorted(set(self.processes.pending) | set(self.processes.held))
        tasks_pending = sorted(k for k, v in self.tasks.items() if not v.done())
        write_json(self.directory / "lifecycle.json", {"processes": self.processes.closed,
                   "pending": role_pending, "worker_pending": tasks_pending, "forced": sorted(self.processes.forced),
                   "unconfirmed": self.unconfirmed, "candidate_complete": complete})
        time_out = self.directory / "supervisor.jsonl"
        with time_out.open("x", encoding="ascii", newline="\n") as log:
            for row in self.timeline:
                log.write(json.dumps(row, ensure_ascii=True) + "\n")
        observed_files = {"ram": {"ram-detail.csv", "ram-monitor.json"}, "host": {"resources-host.csv"},
                          "pid": {"resources.csv"}, "adlx": {"adlx.csv"}, "events": {"events.jsonl"},
                          "child": {"driver.jsonl"}}
        names = COMMON_RAW - {"child.stdout.log", "child.stderr.log", "driver.jsonl"}
        if self.live:
            names.add("adapter-binding.json")
        if self.gate.model:
            names |= {MODEL_QUAL.name, "model-pin.json"}
        if self.tasks.get("observe") and self.tasks["observe"].done():
            names |= {"monitor-evidence.jsonl", "clock.jsonl"}
        for role in self.processes.closed:
            names |= observed_files.get(role, set()) | {f"{role}.stdout.log", f"{role}.stderr.log"}
        names = {name for name in names if (self.directory / name).is_file()}
        for name in names:
            check_unredirected(self.directory / name)
        require(names <= RAW_NAMES, "unapproved raw artifact")
        manifest = raw_manifest(self.directory, names)
        write_json(self.directory.with_name(self.directory.name + ".raw-manifest.json"), manifest)
        frame = {"kind": "final", "run_id": self.approval["run_id"], "manifest": manifest}
        if not self.transport.end(frame):
            # This sidecar has its own closed lifetime and is intentionally outside the candidate manifest.
            write_json(self.directory.with_name(self.directory.name + ".transport-unconfirmed.json"),
                       {"run_id": self.approval["run_id"], "status": "UNCONFIRMED"})
            return 1
        return int(not complete)

    def run(self):
        self.emit(now_ms(), "run_open")
        write_json(self.directory / "provenance.json", {"source": self.approval["source"],
                   "pins": self.approval["pins"], "profile": self.approval["profile"],
                   "binding": self.approval["hardware"], "approval_sha256": self.approval_hash,
                   "run_id": self.approval["run_id"], "sid": self.sid, "session": self.session,
                   "wrapper": self.wrapper, "supervisor": self.owner, "census_version": CENSUS_VERSION,
                   "approval_schema": CAPSULE_SCHEMA})
        try:
            self.active(self.preflight())
        except Exception as exc:
            # Preflight failure can precede creation of the initial-lease timer.
            try:
                self.stop(str(exc))
            except (OSError, ValueError) as stop_failure:
                self.uncertainty(str(stop_failure))
        try:
            self.cleanup()
        except Exception as exc:
            self.cancel.set()
            self.events.close()
            self.uncertainty(str(exc))
        return self.finish()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=(*PROFILES, "model"), required=True)
    parser.add_argument("--run-id")
    parser.add_argument("--approval", type=Path)
    parser.add_argument("--approval-sha")
    parser.add_argument("--sid")
    parser.add_argument("--offline-root", type=Path)
    args = parser.parse_args(argv)
    if args.mode == "model":
        print("HOLD: model execution is disabled", file=sys.stderr)
        return 3
    require(args.run_id and RUN.fullmatch(args.run_id) and args.approval and args.approval_sha
            and HEX.fullmatch(args.approval_sha), "approval identity required")
    offline = args.offline_root is not None
    if offline:
        require(sys.platform == "linux" and args.mode == "synthetic-periodic", "offline execution is synthetic Linux only")
        root = args.offline_root
    else:
        require(os.name == "nt" and HERE == Path(STAGING) and Path(sys.executable) == Path(PYTHON)
                and re.fullmatch(r"S-1-(?:[0-9]+-)*[0-9]+", args.sid or ""), "wrong Windows staging or SID")
        require(args.approval == Path(STAGING) / "approvals" / f"{args.run_id}.json", "wrong capsule path")
        root = Path(ROOT)
        check_unredirected(args.approval)
    raw = args.approval.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == args.approval_sha, "capsule hash mismatch")
    approval = capsule(parse(raw), args.mode, args.run_id, offline=offline)
    require(real_utc() < approval["expires_utc"], "approval expired")
    model = args.mode == MODEL
    check_unredirected(root)
    directory = root / args.run_id
    if model:
        directory.mkdir(mode=0o700)  # Claim the approval's RunId before touching the model.
    verified_pins(approval)
    if model:
        approved_files = {windows_path(p) for p in approval["pins"] if windows_path(p).is_relative_to(MODEL_BIN)}
        installed = set()
        for entry in Path(MODEL_BIN).rglob("*"):
            check_unredirected(entry)
            if entry.is_file():
                installed.add(windows_path(str(entry)))
        require(installed == approved_files, "unexpected model executable, DLL or rocBLAS tree")
        library = Path(MODEL_BIN / "rocblas/library")
        require(sum(file.stat().st_size for file in library.rglob("*") if file.is_file()) == 16956915,
                "rocBLAS library size mismatch")
    require(real_utc() < approval["expires_utc"], "approval expired during pin validation")
    if not model:
        directory.mkdir(mode=0o700)
    if os.name == "nt":
        import msvcrt
        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
    with os.fdopen(os.dup(sys.stdin.fileno()), "rb", buffering=0) as incoming, (
        os.fdopen(os.dup(sys.stdout.fileno()), "wb", buffering=0)) as outgoing:
        with (nullcontext(None) if offline else held_wrapper()) as wrapper, (
            verified_model(approval) if model else nullcontext(None)
        ) as model_pin:
            require(real_utc() < approval["expires_utc"], "approval expired before supervisor startup")
            return Run(directory, approval, args.approval_sha, args.sid, incoming, outgoing,
                       wrapper=wrapper, model_pin=model_pin).run()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
