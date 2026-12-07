"""Single-run launcher and read-only recovery. See SUPERVISOR-DESIGN.md for observer protocol."""
import argparse
import csv
from collections import deque
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import time

from run_limits import COMMIT_LIMIT, MemoryLimit, PipeLog, windows_process_metrics
from supervisor import Gate, Identity, EXIT_CONFIRM, GAPS, RECOVERY, require

sys.path.insert(0, str(Path(__file__).resolve().parent / "pp-a0"))
import pp_a0_io as pp

ROOT = Path(__file__).resolve().parent
RUN_ID = re.compile(r"[A-Za-z0-9_-]{1,80}")
MARKER = re.compile(r"PP-A0 start run_id=(\S+) process_index=(\d+) pid=(\d+) creation_filetime=(\d+) utc_ms=(\d+)")
PHASE = re.compile(r"PP-A0 phase=([a-z_]+) utc_ms=(\d+)")
MAX_FRAME = 2**20
CONNECTION_LOCK = "pp-a0-connection.lock"
RAM_FENCE_MS = 100
ENV_REQUIRED = {"GGML_CUDA_DISABLE_GRAPHS": "1"}
RUNTIME_ENV = ("PATH", "HIP_PATH", "ROCM_PATH", "HIP_DEVICE_LIB_PATH",
               "ROCBLAS_TENSILE_LIBPATH", "HIPBLASLT_TENSILE_LIBPATH")
ENV_ABSENT = ("GGML_HIP_FAST_TG_DIRECT_DOT", "GGML_HIP_FAST_TG_DIRECT_DOT_LOG", "GGML_HIP_FAST_TG_PROFILE",
              "GGML_CUDA_ENABLE_UNIFIED_MEMORY", "GGML_CUDA_ENABLE_MANAGED_MEMORY", "HIP_VISIBLE_DEVICES",
              "ROCR_VISIBLE_DEVICES", "CUDA_VISIBLE_DEVICES", "GPU_DEVICE_ORDINAL", "HSA_OVERRIDE_GFX_VERSION",
              "GGML_CUDA_DEVICES", "HIP_LAUNCH_BLOCKING", "AMD_SERIALIZE_COPY", "GGML_BACKEND_PATH",
              "GGML_CUDA_POOL_DEBUG")


def tick():
    return time.monotonic_ns() // 1_000_000


def digest(path):
    # Streaming SHA-256 helper adapted from HIP-4C-4-R2.
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def exact_path(path):
    p = Path(path)
    require(p.is_absolute() and p.resolve(strict=False) == p, f"noncanonical path: {p}")
    return p


def exclusive_json(path, value):
    with path.open("x", encoding="utf-8") as out:
        json.dump(value, out, ensure_ascii=False, allow_nan=False)
        out.write("\n")
        out.flush()
        os.fsync(out.fileno())


def pin_check(path, size, expected):
    require(re.fullmatch(r"[0-9a-f]{64}", expected) and type(size) is int and size > 0 and path.is_file()
            and path.resolve() == path and path.stat().st_size == size and digest(path) == expected,
            f"file pin mismatch: {path}")


def runtime_check(root, executable, pins):
    expected = {executable.relative_to(root).as_posix()}
    seen = set()
    for entry in pins:
        rel = entry["relative_path"].replace("\\", "/")
        path = root.joinpath(*rel.split("/"))
        require(path.is_relative_to(root) and ".." not in path.parts and rel not in seen, "invalid runtime pin path")
        pin_check(path, int(entry["bytes"]), entry["sha256"])
        expected.add(rel)
        seen.add(rel)
    require(len(pins) == 261 and sum(e["category"] == "dll" for e in pins) == 11 and
            sum(e["category"] == "data" for e in pins) == 250, "incomplete runtime inventory")
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    require(actual == expected, "runtime inventory contains extra or missing files")


def approved(capsule, root):
    plan = capsule["plan"]
    pp.validate_plan(plan)
    run_id, index = capsule["run_id"], capsule["process_index"]
    require(type(run_id) is str and RUN_ID.fullmatch(run_id) and
            pp.integer(index, 1, 2**32 - 1), "invalid run identity")
    exe = exact_path(capsule["executable"])
    require(exe.name == "evox2-pp-a0.exe", "invalid worker executable name")
    work = root / run_id / "worker" / run_id
    require(not work.exists(), "worker output already exists")
    argv = [str(exe), "run", *pp.config_args(plan["plan"]["config"]), run_id, str(index),
            str(exe.parent / "ggml-hip.dll"), str(work)]
    require(argv == capsule["argv"] and all(x.isascii() and all(32 <= ord(c) < 127 for c in x) for x in argv),
            "argv differs from the approved PP-A0 plan")
    expected_env = {key: os.environ.get(key) for key in RUNTIME_ENV}
    require(capsule["runtime_env"] == expected_env, "runtime search environment differs from approval")
    for key in ("weights_hash", "activation_hash"):
        require(pp.hex16(capsule[key]), f"invalid approved {key}")
    pins = capsule["build_pins"]
    required = {"exe", "ggml.lib", "ggml-base.lib", "ggml.h", "ggml-backend.h", "ggml-alloc.h"}
    require(set(pins) == required and capsule["source_sha"] == pp.SOURCE, "build identity incomplete")
    require(exe == exact_path(pins["exe"]["path"]), "EXE differs from build pin")
    for name, row in pins.items():
        path = exact_path(row["path"])
        require(name == "exe" or path.name == name, "build pin name mismatch")
        pin_check(path, row["bytes"], row["sha256"])
    with (ROOT / "pp-a0/h3n-expected-runtime.tsv").open(newline="", encoding="ascii") as file:
        runtime_check(exe.parent, exe, list(csv.DictReader(file, delimiter="\t")))
    return argv, work


def check_connection(root, run_id, token):
    path = root / CONNECTION_LOCK
    if token is None:
        require(not os.path.lexists(path), "connection lock already held")
        return
    owner = pp.read_json(path)
    require(owner["run_id"] == run_id and owner["token"] == token and owner["pid"] == os.getppid(),
            "connection lock has a different owner")


def reserve(root, run_id, connection_token=None):
    require(type(run_id) is str and RUN_ID.fullmatch(run_id), "invalid run ID")
    check_connection(root, run_id, connection_token)
    directory = root / run_id
    directory.mkdir()
    try:
        exclusive_json(root / "pp-a0-admission.lock", {"run_id": run_id})
        check_connection(root, run_id, connection_token)
    except (OSError, ValueError, KeyError, TypeError):
        exclusive_json(directory / "outcome.json", {"state": "hold", "reason": "admission lock unavailable"})
        raise
    return directory


def creation_filetime(handle):
    import ctypes as ct
    from ctypes import wintypes as w

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    fn = kernel.GetProcessTimes
    fn.argtypes = [w.HANDLE] + [ct.POINTER(w.FILETIME)] * 4
    fn.restype = w.BOOL
    stamp = [w.FILETIME() for _ in range(4)]
    require(fn(handle, *(ct.byref(x) for x in stamp)), "GetProcessTimes failed")
    return (stamp[0].dwHighDateTime << 32) | stamp[0].dwLowDateTime


def current_process_birth():
    if os.name == "nt":
        # GetCurrentProcess is the pseudo-handle -1.
        return {"creation_filetime": creation_filetime(-1)}
    stat = Path("/proc/self/stat").read_text().rsplit(")", 1)[1].split()
    return {"start_ticks": int(stat[19]), "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip()}


class OwnedProcess:
    def __init__(self, process):
        self.process = process
        self.handle = process._handle if os.name == "nt" else None
        self.identity = self.read_identity()
        require(self.identity.ppid == os.getpid(), "unexpected parent for the owned child")

    def read_identity(self):
        if os.name != "nt":
            # Used only for the harmless local-process test. Read before polling/reaping.
            value = Path(f"/proc/{self.process.pid}/stat").read_text().rsplit(")", 1)[1].split()
            return Identity(self.process.pid, int(value[19]) + 1, int(value[1]))
        import ctypes as ct
        from ctypes import wintypes as w

        class Basic(ct.Structure):
            _fields_ = [("reserved1", ct.c_void_p), ("peb", ct.c_void_p), ("reserved2", ct.c_void_p * 2),
                        ("pid", ct.c_size_t), ("ppid", ct.c_size_t)]
        birth = creation_filetime(int(self.handle))
        query = ct.WinDLL("ntdll").NtQueryInformationProcess
        query.argtypes = [w.HANDLE, w.ULONG, ct.c_void_p, w.ULONG, ct.c_void_p]
        query.restype = ct.c_long
        basic = Basic()
        require(query(int(self.handle), 0, ct.byref(basic), ct.sizeof(basic), None) == 0 and
                basic.pid == self.process.pid, "owned process parent query failed")
        return Identity(basic.pid, birth, basic.ppid)

    def stop(self):
        if self.process.poll() is None:
            require(self.read_identity() == self.identity, "refusing stop on changed process identity")
            # Windows Popen uses TerminateProcess on the original owned handle.
            self.process.terminate()


class NativeRam:
    """One producer. The same mutex covers API acquisition through publication and finish."""
    def __init__(self, capacity=8, *, commit_limit=COMMIT_LIMIT - 1):
        self.commit_limit = commit_limit
        self.lock = threading.Lock()
        self.pending = deque()
        self.capacity = capacity
        self.published = self.applied = 0
        self.closed = False
        self.base_commit = None
        self.overflow = None
        self.thread = None

    def collect(self, read):
        with self.lock:
            if self.closed:
                return False
            try:
                frame = read()
                if self.base_commit is None:
                    self.base_commit = frame["commit"]
                require(frame["commit"] - self.base_commit <= self.commit_limit, "system commit growth limit exceeded")
            except Exception as error:
                frame = {"kind": "monitor_stop", "source": "native_ram", "capture": tick(), "error": str(error)}
            self.published += 1
            frame["sequence"] = self.published
            if len(self.pending) >= self.capacity:
                # Preserve the last acquired frame even though publication could not continue.
                self.overflow = frame
                return False
            self.pending.append(frame)
            return frame["kind"] == "ram"

    def take(self):
        if not self.lock.acquire(blocking=False):
            return None
        try:
            frames = tuple(self.pending)
            self.pending.clear()
            overflow, self.overflow = self.overflow, None
            high_water = self.published
            alive = self.thread is not None and self.thread.is_alive()
        finally:
            self.lock.release()
        return frames, overflow, high_water, alive

    def apply(self, gate, context, raw_log, frames, overflow, high_water):
        if overflow is not None:
            frames += (overflow,)
        for frame in frames:
            raw_log.write((json.dumps(frame) + "\n").encode("utf-8"))
        for frame in frames:
            require(type(frame["sequence"]) is int and frame["sequence"] == self.applied + 1,
                    "native RAM sequence gap or duplicate")
            self.applied += 1
            if gate.state != "hold":
                apply_frame(gate, frame, tick(), context)
        require(self.applied == high_water, "native RAM sequence high-water mismatch")
        require(overflow is None, "native RAM queue full")

    def poll(self, gate, context, raw_log):
        batch = self.take()
        if batch is not None:
            frames, overflow, high_water, alive = batch
            self.apply(gate, context, raw_log, frames, overflow, high_water)
            require(alive, "native RAM producer stopped")

    def record_shutdown(self, raw_log):
        batch = self.take()
        if batch is not None:
            frames, overflow, _, _ = batch
            if overflow is not None:
                frames += (overflow,)
            for frame in frames:
                raw_log.write((json.dumps({**frame, "after_stop": True}) + "\n").encode("utf-8"))

    def check_alive(self):
        require(self.thread is not None and self.thread.is_alive(), "native RAM producer stopped")

    def finish(self, gate, context, raw_log):
        require(gate.state == "post", "premature finish")
        remaining = RECOVERY - (tick() - gate.release_tick)
        gate.tick(tick())
        if gate.state == "hold":
            return
        require(self.lock.acquire(timeout=max(0, min(RAM_FENCE_MS, remaining)) / 1000),
                "native RAM finish synchronization timeout")
        try:
            # No acquisition can begin between this high-water and the closing decision.
            frames = tuple(self.pending)
            self.pending.clear()
            self.apply(gate, context, raw_log, frames, self.overflow, self.published)
            now = tick()
            gate.tick(now)
            if gate.state == "hold":
                return
            self.check_alive()
            stamp = None if gate.presence is None else gate.presence["capture"]
            if gate.recovered < 3 or stamp is None or stamp < max(gate.last.values()):
                gate.emit("finish_deferred", tick=now, streak=gate.recovered, ram_capture=gate.last["ram"],
                          ram_sequence=self.applied)
                return
            # Linearization point. From here onward the producer cannot start another acquisition.
            self.closed = True
        finally:
            self.lock.release()
        gate.emit("native_ram_closed", tick=now, sequence=self.applied, capture=gate.last["ram"])
        gate.close_recovery(tick())


def ram_monitor(inbox, stop):
    # Same GetPerformanceInfo page counters as Monitor-Evox2RamDetail.ps1.
    import ctypes as ct
    from ctypes import wintypes as w

    class Performance(ct.Structure):
        _fields_ = [("cb", w.DWORD)] + [
            (name, ct.c_size_t) for name in ("commit", "limit", "peak", "physical", "available",
                                            "cache", "kernel", "paged", "nonpaged", "page")
        ] + [(name, w.DWORD) for name in ("handles", "processes", "threads")]
    call = None

    def read():
        nonlocal call
        if call is None:
            call = ct.WinDLL("psapi", use_last_error=True).GetPerformanceInfo
            call.argtypes = [ct.POINTER(Performance), w.DWORD]
            call.restype = w.BOOL
        info = Performance()
        info.cb = ct.sizeof(info)
        require(call(ct.byref(info), info.cb) and info.page > 0, "GetPerformanceInfo failed")
        return {"kind": "ram", "capture": tick(), "available": info.available * info.page,
                "commit": info.commit * info.page, "limit": info.limit * info.page}

    if isinstance(inbox, NativeRam):
        while not stop.is_set() and inbox.collect(read):
            stop.wait(0.25)
        return

    try:
        while not stop.is_set():
            frame = read()
            inbox.put((frame["capture"], frame), timeout=0.25)
            stop.wait(0.25)
    except (OSError, ValueError, AttributeError, queue.Full) as error:
        try:
            inbox.put((tick(), {"kind": "monitor_stop", "source": "native_ram", "error": str(error)}),
                      timeout=0.25)
        except queue.Full:
            pass


def input_reader(inbox):
    # os.read avoids retaining CPython's buffered stdin lock during shutdown.
    pending = bytearray()
    try:
        while True:
            raw = os.read(0, 65536)
            if not raw:
                if pending:
                    inbox.put((tick(), bytes(pending)))
                break
            pending.extend(raw)
            while (newline := pending.find(b"\n")) >= 0:
                inbox.put((tick(), bytes(pending[:newline + 1])))
                del pending[:newline + 1]
            if len(pending) > MAX_FRAME:
                inbox.put((tick(), bytes(pending)))
                break
    finally:
        inbox.put((tick(), None))


def apply_frame(gate, frame, now, context):
    kind = frame["kind"]
    if kind == "lease":
        gate.login(now, frame["capture"])
    elif kind in GAPS:
        gate.sample(now, kind, frame)
    elif kind == "monitor_stop":
        detail = frame.get("error")
        if isinstance(detail, str) and 0 < len(detail) <= 512:
            gate.latch(now, detail, frame.get("capture"))
        else:
            gate.tick(now, monitor_alive=False)
    elif kind == "presence":
        context["presence"] = frame
        if gate.state == "post" and frame["capture"] > gate.release_tick:
            gate.recovery(now, frame)
    elif kind == "image_evidence":
        require(context.get("images") is None, "duplicate image evidence")
        context["images"] = frame
    elif kind == "start":
        require(not context.get("start") and gate.state == "pre", "duplicate worker launch")
        gate.admit(now, context["presence"])
        context["start"] = True
    elif kind == "finish":
        require(gate.state == "post" and gate.recovered >= 3, "premature finish")
        gate.close_recovery(now)
    else:
        raise ValueError("unknown control frame")


def worker_output(gate, line, capsule, now):
    if match := MARKER.fullmatch(line):
        run_id, index, pid, stamp, _ = match.groups()
        require(run_id == capsule["run_id"] and int(index) == capsule["process_index"], "worker run identity mismatch")
        gate.start_marker(int(pid), int(stamp), now)
    elif match := PHASE.fullmatch(line):
        gate.worker_phase(match[1], int(match[2]), now)
    elif line.startswith("PP-A0 start") or line.startswith("PP-A0 phase"):
        raise ValueError("malformed worker marker")


def audit_worker(capsule, work, owned, images):
    result = pp.audit(capsule["plan"], work)
    identity = owned.identity
    require(images and images["pid"] == identity.pid and str(images["filetime"]) == str(identity.filetime),
            "missing or foreign effective image evidence")
    runtime = Path(capsule["executable"]).parent
    with (ROOT / "pp-a0/h3n-expected-runtime.tsv").open(newline="", encoding="ascii") as file:
        dlls = {str(runtime / p["relative_path"]) for p in csv.DictReader(file, delimiter="\t")
                if p["category"] == "dll"}
    raw_paths = images["runtime_modules"]
    require(type(raw_paths) is list and all(type(x) is str for x in raw_paths), "invalid module evidence")
    actual = {os.path.normcase(str(Path(x))) for x in raw_paths}
    allowed = {os.path.normcase(str(Path(x))) for x in dlls}
    required = {os.path.normcase(str(runtime / name)) for name in ("ggml-base.dll", "ggml-hip.dll")}
    require(required <= actual <= allowed, "effective HIP/GGML image path mismatch")
    require((result["pid"], result["creation_filetime"]) == (identity.pid, str(identity.filetime)) and
            result["process_index"] == capsule["process_index"] and
            all(result[k] == capsule[k] for k in ("weights_hash", "activation_hash")), "worker output identity mismatch")
    return result["status"] == "PASS"


def live(capsule, root, *, qualification=False, connection_token=None):
    if qualification:
        require(capsule["qualification"] == "harmless-cpu-v1" and capsule["process_index"] == 1,
                "invalid harmless qualification capsule")
        run_id = capsule["run_id"]
        require(type(run_id) is str and RUN_ID.fullmatch(run_id), "invalid run ID")
        work = root / run_id / "worker" / run_id
        delay = capsule["delay_ms"]
        require(type(delay) is int and 0 <= delay <= 15000, "unbounded harmless worker")
        script = ROOT / "qualification_worker.py"
        require(digest(script) == capsule["worker_sha256"], "harmless worker pin mismatch")
        argv = [sys.executable, "-B", str(script), run_id, str(work), str(delay)]
    else:
        require(os.name == "nt", "live PP-A0 requires Windows")
        run_id = capsule["run_id"]
    directory = reserve(root, run_id, connection_token)
    if not qualification:
        try:
            argv, work = approved(capsule, root)
        except (OSError, ValueError, KeyError, TypeError) as error:
            exclusive_json(directory / "outcome.json", {"state": "hold", "reason": str(error)})
            raise
    work.parent.mkdir()
    owned = process = None
    stop_attempt = None
    drains = []
    exit_seen = None
    worker_memory = None
    context = {}
    outcome = {"state": "hold"}
    with (directory / "journal.jsonl").open("x", encoding="utf-8", buffering=1) as journal, (
            directory / "observer.raw.jsonl").open("xb", buffering=0) as raw_log, (
            directory / "worker.stdout").open("xb", buffering=0) as stdout, (
            directory / "worker.stderr").open("xb", buffering=0) as stderr:
        def emit(event, **fields):
            journal.write(json.dumps({"event": event, **fields}, ensure_ascii=False, allow_nan=False) + "\n")
            journal.flush()
            os.fsync(journal.fileno())

        memory = capsule["plan"]["plan"]["memory"]
        gate = Gate(memory, capsule["binding"], capsule["event_cursors"], os.getpid(), capsule["wall_ms"], emit)
        emit("reserved", tick=tick(), run_id=capsule["run_id"])
        exclusive_json(directory / "approved.json", capsule)
        inbox = queue.Queue(maxsize=128)
        ram_stop = threading.Event()
        threading.Thread(target=input_reader, args=(inbox,), daemon=True).start()
        native_ram = None
        own_memory = (MemoryLimit(windows_process_metrics(-1), "supervisor")
                      if os.name == "nt" else None)
        if not qualification or (os.name == "nt" and connection_token):
            native_ram = NativeRam(commit_limit=COMMIT_LIMIT - 1 if qualification else gate.charge)
            native_ram.thread = threading.Thread(target=ram_monitor, args=(native_ram, ram_stop), daemon=True)
            native_ram.thread.start()
        read_stdout = (directory / "worker.stdout").open("rb")
        def emit_memory(role, pid, tick, private, working_set, handles):
            emit("process_memory", role=role, pid=pid, tick=tick, private=private,
                 working_set=working_set, handles=handles)
        position = 0
        begun = tick()
        connected = True
        try:
            while gate.state not in ("hold", "pass", "perf_disturbance"):
                try:
                    receipt, raw = inbox.get(timeout=0.025)
                except queue.Empty:
                    raw = b""
                now = tick()
                try:
                    if own_memory is not None:
                        own_memory.sample(tick, emit=lambda *row: emit_memory("supervisor", os.getpid(), *row))
                    for drain in drains:
                        drain.check()
                    if raw is None:
                        connected = False
                    if native_ram is not None and raw is not None:
                        native_ram.poll(gate, context, raw_log)
                    now = tick()
                    gate.tick(now, connected=connected)
                    if raw:
                        raw_log.write(raw)
                        require(len(raw) <= MAX_FRAME and raw.endswith(b"\n") and now - receipt < GAPS["ram"],
                                "oversized, truncated or delayed observer frame")
                        frame = pp.parse_json(raw.decode("utf-8"))
                        require(native_ram is None or frame["kind"] != "ram", "native RAM source cannot be substituted")
                        if frame["kind"] == "finish" and native_ram is not None:
                            if gate.state != "hold":
                                native_ram.finish(gate, context, raw_log)
                        else:
                            apply_frame(gate, frame, now, context)
                    if gate.state == "pre" and now - begun >= 10000:
                        gate.latch(now, "preflight timeout")
                    if context.get("start") and not process and gate.stop_tick is None:
                        env = dict(os.environ)
                        require(not any(key in env for key in ENV_ABSENT) and
                                env.get("GGML_CUDA_CUBLAS_COMPUTE_TYPE", "f32") == "f32", "unsafe baseline environment")
                        if not qualification:
                            require({key: env.get(key) for key in RUNTIME_ENV} == capsule["runtime_env"],
                                    "runtime search environment changed before spawn")
                        env.update(ENV_REQUIRED)
                        now = tick()
                        gate.tick(now, connected=connected)
                        if gate.stop_tick is None:
                            gate.started = now
                            process = subprocess.Popen(argv, cwd=Path(argv[0]).parent, env=env,
                                                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                                       stderr=subprocess.PIPE, bufsize=0)
                            drains.append(PipeLog(process.stdout, stdout, "worker stdout"))
                            drains.append(PipeLog(process.stderr, stderr, "worker stderr"))
                            owned = OwnedProcess(process)
                            gate.bind(owned.identity, tick())
                            if os.name == "nt":
                                read_worker = windows_process_metrics(int(owned.handle))
                                if qualification:
                                    worker_memory = MemoryLimit(read_worker, "worker")
                                else:
                                    # Windows may charge the worker for both host and UMA device memory.
                                    worker_memory = MemoryLimit(read_worker, "worker", limit=None,
                                                                absolute_limit=gate.charge)
                                emit("worker_handle", tick=tick(), handle=int(owned.handle), **vars(owned.identity))
                    if owned and gate.state == "running":
                        if worker_memory is not None and process.poll() is None:
                            worker_memory.sample(tick, emit=lambda *row: emit_memory("worker", process.pid, *row))
                        read_stdout.seek(position)
                        for _ in range(128):
                            line = read_stdout.readline(65537)
                            require(len(line) < 65537, "oversized worker stdout line")
                            if not line.endswith(b"\n"):
                                break
                            position = read_stdout.tell()
                            worker_output(gate, line.decode("utf-8", errors="replace").rstrip("\r\n"), capsule, tick())
                        code = process.poll()
                        if code is not None:
                            exit_seen = tick() if exit_seen is None else exit_seen
                            require(tick() - exit_seen < 1000, "worker pipe drain timeout")
                            if any(drain.thread.is_alive() for drain in drains):
                                continue
                            for drain in drains:
                                drain.check()
                            # Re-read after both writers reached EOF, even if they ended during this tick.
                            if line or position != (directory / "worker.stdout").stat().st_size:
                                continue
                            gate.released(tick(), code)
                    if gate.state == "audit":
                        # Recovery evidence was closed by the finish frame.
                        try:
                            if qualification:
                                ok = pp.read_json(work / "qualification.json") == {"kind": "harmless-cpu-v1"}
                            else:
                                ok = audit_worker(capsule, work, owned, context.get("images"))
                        except (OSError, ValueError, KeyError, TypeError) as error:
                            emit("worker_audit_error", tick=tick(), reason=str(error))
                            ok = False
                        gate.finalize(tick(), ok)
                except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
                    gate.latch(tick(), str(error))
                if gate.stop_tick is not None and gate.state == "running":
                    if process is None:
                        break
                    if stop_attempt is None:
                        stop_attempt = tick()
                        emit("stop_requested", tick=stop_attempt, reason=gate.stop_reason)
                        try:
                            if owned is not None:
                                owned.stop()
                            elif os.name == "nt" and getattr(process, "_handle", None):
                                # Metadata query failed. The original CreateProcess handle is still owned.
                                emit("ownership_metadata_missing", tick=tick())
                                process.terminate()
                        except (ValueError, OSError) as error:
                            emit("stop_unconfirmed", tick=tick(), reason=str(error))
                    status = process.poll()
                    if status is not None and owned:
                        gate.released(tick(), status)
                    elif status is not None:
                        emit("release_without_identity", tick=tick(), code=status)
                        break
                    elif tick() - stop_attempt >= EXIT_CONFIRM:
                        emit("release_unconfirmed", tick=tick())
                        break
        finally:
            ram_stop.set()
            if native_ram is not None:
                native_ram.thread.join(timeout=RAM_FENCE_MS / 1000)
                if native_ram.thread.is_alive():
                    gate.latch(tick(), "native RAM producer release unconfirmed")
                    gate.state = "hold"
                elif not native_ram.closed:
                    try:
                        native_ram.record_shutdown(raw_log)
                    except OSError as error:
                        gate.latch(tick(), str(error))
            read_stdout.close()
            if owned and process.poll() is None and stop_attempt is None:
                try:
                    owned.stop()
                    process.wait(timeout=EXIT_CONFIRM / 1000)
                except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                    emit("release_unconfirmed", tick=tick(), reason=str(error))
            for drain in drains:
                try:
                    drain.finish(0.25)
                except ValueError as error:
                    gate.latch(tick(), str(error))
                    gate.state = "hold"
            outcome.update(state=gate.state if gate.state in ("pass", "perf_disturbance") else "hold",
                           reason=gate.stop_reason, process_released=gate.release_tick is not None)
            exclusive_json(directory / "outcome.json", outcome)
        if outcome["state"] in ("pass", "perf_disturbance"):
            (root / "pp-a0-admission.lock").unlink()
    return outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check", "live", "qualify", "recover"])
    parser.add_argument("root", type=Path)
    parser.add_argument("target")
    parser.add_argument("--approval-sha256")
    parser.add_argument("--connection-token")
    args = parser.parse_args()
    try:
        root = exact_path(args.root)
        if args.command == "recover":
            require(RUN_ID.fullmatch(args.target), "invalid run ID")
            directory = root / args.target
            require(directory.is_dir() and directory.resolve() == directory, "run unavailable")
            outcome = directory / "outcome.json"
            print(json.dumps(pp.read_json(outcome) if outcome.exists() else {"state": "in_progress_or_unconfirmed"}))
            return 0
        raw = Path(args.target).read_bytes()
        require(args.approval_sha256 and hashlib.sha256(raw).hexdigest() == args.approval_sha256,
                "capsule SHA-256 differs from approval")
        capsule = pp.parse_json(raw.decode("utf-8"))
        if args.command == "check":
            approved(capsule, root)
            print("Capsule and pins verified")
            return 0
        result = live(capsule, root, qualification=args.command == "qualify", connection_token=args.connection_token)
        print(json.dumps(result))
        return 0 if result["state"] in ("pass", "perf_disturbance") else 1
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"HOLD: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
