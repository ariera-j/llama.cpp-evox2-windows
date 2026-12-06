"""Single-run launcher and read-only recovery. See SUPERVISOR-DESIGN.md for observer protocol."""
import argparse
import csv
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

from supervisor import Gate, Identity, EXIT_CONFIRM, GAPS, require

sys.path.insert(0, str(Path(__file__).resolve().parent / "pp-a0"))
import pp_a0_io as pp

ROOT = Path(__file__).resolve().parent
RUN_ID = re.compile(r"[A-Za-z0-9_-]{1,80}")
MARKER = re.compile(r"PP-A0 start run_id=(\S+) process_index=(\d+) pid=(\d+) creation_filetime=(\d+) utc_ms=(\d+)")
PHASE = re.compile(r"PP-A0 phase=([a-z_]+) utc_ms=(\d+)")
MAX_FRAME = 2**20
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


def reserve(root, run_id):
    require(type(run_id) is str and RUN_ID.fullmatch(run_id), "invalid run ID")
    directory = root / run_id
    directory.mkdir()
    try:
        exclusive_json(root / "pp-a0-admission.lock", {"run_id": run_id})
    except OSError:
        exclusive_json(directory / "outcome.json", {"state": "hold", "reason": "admission lock unavailable"})
        raise
    return directory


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
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        fn = kernel.GetProcessTimes
        fn.argtypes = [w.HANDLE] + [ct.POINTER(w.FILETIME)] * 4
        fn.restype = w.BOOL
        stamp = [w.FILETIME() for _ in range(4)]
        require(fn(int(self.handle), *(ct.byref(x) for x in stamp)), "GetProcessTimes failed")
        query = ct.WinDLL("ntdll").NtQueryInformationProcess
        query.argtypes = [w.HANDLE, w.ULONG, ct.c_void_p, w.ULONG, ct.c_void_p]
        query.restype = ct.c_long
        basic = Basic()
        require(query(int(self.handle), 0, ct.byref(basic), ct.sizeof(basic), None) == 0 and
                basic.pid == self.process.pid, "owned process parent query failed")
        return Identity(basic.pid, (stamp[0].dwHighDateTime << 32) | stamp[0].dwLowDateTime, basic.ppid)

    def stop(self):
        if self.process.poll() is None:
            require(self.read_identity() == self.identity, "refusing stop on changed process identity")
            # Windows Popen uses TerminateProcess on the original owned handle.
            self.process.terminate()


def ram_monitor(inbox, stop):
    # Same GetPerformanceInfo page counters as Monitor-Evox2RamDetail.ps1.
    import ctypes as ct
    from ctypes import wintypes as w

    class Performance(ct.Structure):
        _fields_ = [("cb", w.DWORD)] + [
            (name, ct.c_size_t) for name in ("commit", "limit", "peak", "physical", "available",
                                            "cache", "kernel", "paged", "nonpaged", "page")
        ] + [(name, w.DWORD) for name in ("handles", "processes", "threads")]
    try:
        call = ct.WinDLL("psapi", use_last_error=True).GetPerformanceInfo
        call.argtypes = [ct.POINTER(Performance), w.DWORD]
        call.restype = w.BOOL
        while not stop.is_set():
            info = Performance()
            info.cb = ct.sizeof(info)
            require(call(ct.byref(info), info.cb) and info.page > 0, "GetPerformanceInfo failed")
            capture = tick()
            frame = {"kind": "ram", "capture": capture, "available": info.available * info.page,
                     "commit": info.commit * info.page, "limit": info.limit * info.page}
            inbox.put((capture, frame), timeout=0.25)
            stop.wait(0.25)
    except (OSError, ValueError, AttributeError, queue.Full) as error:
        try:
            inbox.put((tick(), {"kind": "monitor_stop", "source": "native_ram", "error": str(error)}),
                      timeout=0.25)
        except queue.Full:
            pass  # The next tick rejects the expired native RAM sample.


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


def live(capsule, root, *, qualification=False):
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
    directory = reserve(root, run_id)
    if not qualification:
        try:
            argv, work = approved(capsule, root)
        except (OSError, ValueError, KeyError, TypeError) as error:
            exclusive_json(directory / "outcome.json", {"state": "hold", "reason": str(error)})
            raise
    work.parent.mkdir()
    owned = process = None
    stop_attempt = None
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
        if os.name == "nt" and not qualification:
            threading.Thread(target=ram_monitor, args=(inbox, ram_stop), daemon=True).start()
        read_stdout = (directory / "worker.stdout").open("rb")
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
                    if raw is None:
                        connected = False
                    gate.tick(now, connected=connected)
                    if isinstance(raw, dict):
                        raw_log.write((json.dumps(raw) + "\n").encode("utf-8"))
                        apply_frame(gate, raw, now, context)
                    elif raw:
                        raw_log.write(raw)
                        require(len(raw) <= MAX_FRAME and raw.endswith(b"\n") and now - receipt < GAPS["ram"],
                                "oversized, truncated or delayed observer frame")
                        frame = pp.parse_json(raw.decode("utf-8"))
                        require(qualification or frame["kind"] != "ram", "native RAM source cannot be substituted")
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
                                                       stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr)
                            owned = OwnedProcess(process)
                            gate.bind(owned.identity, tick())
                    if owned and gate.state == "running":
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
                            require(not line, "unconsumed or truncated worker stdout on exit")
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
            read_stdout.close()
            if owned and process.poll() is None and stop_attempt is None:
                try:
                    owned.stop()
                    process.wait(timeout=EXIT_CONFIRM / 1000)
                except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                    emit("release_unconfirmed", tick=tick(), reason=str(error))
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
        result = live(capsule, root, qualification=args.command == "qualify")
        print(json.dumps(result))
        return 0 if result["state"] in ("pass", "perf_disturbance") else 1
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"HOLD: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
