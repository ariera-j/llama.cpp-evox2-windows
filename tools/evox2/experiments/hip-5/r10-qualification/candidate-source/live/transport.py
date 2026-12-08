"""Bounded local pipes. Blocking reads and writes stay off the control loop."""
from collections import deque
import json
import os
from pathlib import Path
import queue
import subprocess
import threading

from run_pp import MAX_FRAME, OwnedProcess, creation_filetime, pp, tick
from run_limits import MemoryLimit, PipeLog, StreamLimit, windows_process_metrics
from supervisor import require

WRITE_AGE = 250
MAX_REQUEST = 4096
MAX_DIAGNOSTICS = 256
MAX_DIAGNOSTIC_BYTES = 256 * 1024


def wire(frame):
    return (json.dumps(frame, ensure_ascii=True, allow_nan=False) + "\n").encode("utf-8")


class Child:
    def __init__(self, argv, logdir, name, *, control=False, oneshot=False, owned=False):
        self.name = name
        self.oneshot = oneshot
        self.control = control
        self.received = queue.Queue(maxsize=1)
        self.outbox = queue.Queue(maxsize=8)
        self.failed = threading.Event()
        self.error = None
        self.thread = None
        self.pending = None
        self.pending_op = None
        self.serial = 0
        self.started = tick()
        self.diagnostics = deque(maxlen=MAX_DIAGNOSTICS)
        self.diagnostics_recorded = 0
        self.diagnostics_dropped = 0
        self.diagnostics_rejected = 0
        self.diagnostic_log = logdir / (name + ".qpc.jsonl")
        self.diagnostic_bytes = 0
        self.diagnostic_truncated = False
        self.cold_powershell = Path(argv[0]).name.casefold() == "powershell.exe"
        self.stdout_error = None
        self.errfile = (logdir / (name + ".stderr")).open("xb", buffering=0)
        try:
            self.process = subprocess.Popen(argv, cwd=Path(argv[0]).parent,
                                            stdin=subprocess.DEVNULL if oneshot else subprocess.PIPE,
                                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        except OSError:
            self.errfile.close()
            raise
        self.owner = None
        if owned:
            try:
                self.owner = OwnedProcess(self.process)
            except (OSError, ValueError):
                # Popen still holds the exact handle even if metadata collection failed.
                self.process.terminate()
                self.process.wait(timeout=3)
                for stream in (self.process.stdin, self.process.stdout, self.process.stderr, self.errfile):
                    if stream is not None:
                        stream.close()
                if os.name == "nt":
                    self.process._handle.Close()
                raise
        self.stderr = PipeLog(self.process.stderr, self.errfile, f"{name} stderr")
        self.memory = None
        self.memory_log = logdir / (name + ".memory.jsonl")
        self.reader = threading.Thread(target=self.read, args=(logdir / (name + ".stdout"),), daemon=True)
        self.reader.start()
        if not oneshot:
            self.thread = threading.Thread(target=self.write, daemon=True)
            self.thread.start()

    def fail(self, error):
        if not self.failed.is_set():
            self.error = f"{self.name}: {error}"
            self.failed.set()

    def read(self, path):
        try:
            limit = StreamLimit(f"{self.name} stdout")
            with path.open("xb", buffering=0) as raw:
                if self.oneshot:
                    data = bytearray()
                    while chunk := os.read(self.process.stdout.fileno(), 65536):
                        limit.write(raw, chunk)
                        data.extend(chunk)
                        require(len(data) <= MAX_FRAME, "oversized probe output")
                    require(data and data.endswith(b"\n"), "invalid probe output or EOF")
                    self.received.put_nowait((tick(), bytes(data)))
                    return
                pending = bytearray()
                while chunk := os.read(self.process.stdout.fileno(), 65536):
                    limit.write(raw, chunk)
                    pending.extend(chunk)
                    while (newline := pending.find(b"\n")) >= 0:
                        require(newline < MAX_FRAME, "oversized response")
                        frame = bytes(pending[:newline + 1])
                        del pending[:newline + 1]
                        if not self.control:
                            self.received.put_nowait((tick(), frame))
                    require(len(pending) < MAX_FRAME, "oversized response")
                require(not pending, "truncated response")
                if not self.control:
                    self.fail("producer pipe EOF")
        except (OSError, ValueError, queue.Full) as error:
            self.stdout_error = str(error) or "observer stdout protocol error"
            self.fail(str(error) or "unsolicited or queued observer output")
        finally:
            self.process.stdout.close()

    def write(self):
        try:
            with self.process.stdin as pipe:
                while True:
                    issued, frame = self.outbox.get()
                    if frame is None:
                        return
                    require(tick() - issued < WRITE_AGE, "control queue age exceeded")
                    rest = memoryview(frame)
                    while rest:
                        count = pipe.write(rest)
                        require(count is not None and count > 0, "short pipe write")
                        rest = rest[count:]
        except (OSError, ValueError) as error:
            self.fail(error)

    def healthy(self):
        self.stderr.check()
        if os.name == "nt" and self.process.poll() is None:
            handle = int(self.process._handle)
            if self.memory is None:
                self.memory = MemoryLimit(windows_process_metrics(handle), self.name,
                                          startup_ms=750 if self.cold_powershell else 0)
                self.filetime = creation_filetime(handle)
            def record(capture, private, working_set, handles):
                with self.memory_log.open("a", encoding="utf-8") as file:
                    file.write(json.dumps(dict(pid=self.process.pid, filetime=self.filetime, capture=capture,
                                               private=private, working_set=working_set, handles=handles)) + "\n")
            self.memory.sample(tick, emit=record)
        require(not self.failed.is_set(), self.error or self.name)
        require(self.oneshot or self.process.poll() is None, f"{self.name}: producer exited")

    def send(self, frame):
        self.healthy()
        data = wire(frame)
        require(len(data) <= (MAX_FRAME if self.control else MAX_REQUEST), "oversized outgoing frame")
        try:
            self.outbox.put_nowait((tick(), data))
        except queue.Full as error:
            raise ValueError(f"{self.name}: outbound queue full") from error

    def _record_diagnostic(self, *, issued, received, now, caller_now, timeout, violations,
                           request_id=None, op=None):
        entry = {
            "observer": self.name,
            "request_id": (None if self.oneshot else self.serial) if request_id is None else request_id,
            "op": ("oneshot" if self.oneshot else self.pending_op) if op is None else op,
            "issued": issued,
            "received": received,
            "now": now,
            "caller_now": caller_now,
            "timeout": timeout,
            "received_minus_issued": None if (issued is None or received is None) else received - issued,
            "now_minus_received": None if received is None else now - received,
            "write_age": WRITE_AGE,
            "ok": len(violations) == 0,
            "violations": list(violations),
        }
        if len(self.diagnostics) == MAX_DIAGNOSTICS:
            self.diagnostics_dropped += 1
        self.diagnostics.append(entry)
        self.diagnostics_recorded += 1
        if violations:
            self.diagnostics_rejected += 1
        if not self.diagnostic_truncated:
            line = (json.dumps(entry, ensure_ascii=True, allow_nan=False) + "\n").encode("utf-8")
            if self.diagnostic_bytes + len(line) <= MAX_DIAGNOSTIC_BYTES:
                try:
                    with self.diagnostic_log.open("ab") as file:
                        file.write(line)
                    self.diagnostic_bytes += len(line)
                except OSError:
                    self.diagnostic_truncated = True
            else:
                self.diagnostic_truncated = True
        return entry

    def diagnostic_summary(self):
        return {
            "recorded": self.diagnostics_recorded,
            "dropped": self.diagnostics_dropped,
            "rejected": self.diagnostics_rejected,
            "truncated": self.diagnostic_truncated,
            "last": self.diagnostics[-1] if self.diagnostics else None,
        }

    def request(self, op, **data):
        require(self.pending is None and self.received.empty(), f"{self.name}: unexpected response")
        self.serial += 1
        self.pending = tick()
        self.pending_op = op
        self.send(dict(id=self.serial, op=op, **data))

    def response(self, now, timeout, *, allow_exit=False):
        if allow_exit:
            self.stderr.check()
            require(self.stdout_error is None, f"{self.name}: {self.stdout_error}")
            if self.failed.is_set() and self.error != f"{self.name}: producer pipe EOF":
                require(False, self.error or self.name)
        else:
            self.healthy()
        issued = self.started if self.oneshot else self.pending
        if self.received.empty():
            if allow_exit and self.process.poll() is not None:
                self.reader.join(timeout=0.2)
                if self.received.empty():
                    require(False, f"{self.name}: exited without closed response (exit={self.process.returncode})")
            if self.received.empty():
                if issued is not None and now - issued >= timeout:
                    self._record_diagnostic(issued=issued, received=None, now=now, caller_now=now,
                                            timeout=timeout, violations=["response_timeout"])
                    require(False, f"{self.name}: response timeout")
                return None
        if self.oneshot and self.process.poll() is None:
            if now - issued >= timeout:
                self._record_diagnostic(issued=issued, received=None, now=now, caller_now=now,
                                        timeout=timeout, violations=["exit_timeout"])
                require(False, f"{self.name}: exit timeout")
            return None
        received, raw = self.received.get_nowait()
        check_now = tick()
        violations = []
        if issued is None:
            violations.append("issued_missing")
        else:
            if received < issued:
                violations.append("clock_regression")
            if received - issued >= timeout:
                violations.append("response_timeout")
        if check_now - received >= WRITE_AGE:
            violations.append("queue_delay")
        self._record_diagnostic(issued=issued, received=received, now=check_now, caller_now=now,
                                timeout=timeout, violations=violations)
        require(not violations,
                f"{self.name}: unsolicited or delayed response ({','.join(violations)}; "
                f"issued={issued}, received={received}, now={check_now}, timeout={timeout}, write_age={WRITE_AGE})")
        if self.oneshot:
            require(self.process.returncode == 0, f"{self.name}: probe EXIT {self.process.returncode}")
        frame = pp.parse_json(raw.decode("utf-8"))
        require(type(frame) is dict and (self.oneshot or frame["id"] == self.serial),
                f"{self.name}: wrong response id or shape")
        self.pending = None
        self.pending_op = None
        if self.memory is not None:
            self.memory.ready()
        return frame, received

    def close_input(self):
        if self.thread and self.thread.is_alive():
            try:
                self.outbox.put_nowait((tick(), None))
            except queue.Full:
                # On a blocked R1 pipe, lease expiry is independent of the writer.
                self.fail("unable to queue EOF")

    def join(self, timeout):
        code = self.process.wait(timeout=timeout)
        self.reader.join(timeout=1)
        if self.thread:
            self.close_input()
            self.thread.join(timeout=1)
        self.stderr.thread.join(timeout=1)
        if not self.stderr.thread.is_alive():
            self.errfile.close()
        require(not self.reader.is_alive() and not self.stderr.thread.is_alive() and
                (self.thread is None or not self.thread.is_alive()),
                f"{self.name}: pipe thread still alive")
        return code


class Tail:
    def __init__(self, path):
        self.path = path
        self.position = 0

    def read(self):
        if not self.path.exists():
            return
        with self.path.open("rb") as file:
            file.seek(self.position)
            for _ in range(32):
                raw = file.readline(MAX_FRAME + 1)
                require(len(raw) <= MAX_FRAME, "R1 log frame too large")
                if not raw.endswith(b"\n"):
                    break
                self.position = file.tell()
                yield pp.parse_json(raw.decode("utf-8"))


def close_owned(child, timeout):
    child.close_input()
    forced = False
    try:
        code = child.join(timeout)
    except subprocess.TimeoutExpired:
        forced = True
        if child.owner is None:
            child.process.terminate()
        else:
            child.owner.stop()
        code = child.join(3 if child.owner is not None else 5)
    result = {"name": child.name, "pid": child.process.pid, "exit": code, "forced": forced,
              "released": child.process.poll() is not None,
              "output_error": child.stdout_error or child.stderr.error}
    if child.owner is not None and os.name == "nt":
        result["identity_release"] = release_windows_child(child, code)
        result["released"] = result["identity_release"]["pid_state"] != "original_live"
    return result


def release_windows_child(child, code):
    """Verify the original process object before closing it, then classify the PID."""
    import ctypes as ct
    from ctypes import wintypes as w

    identity = child.owner.identity
    api = ct.WinDLL("kernel32", use_last_error=True)
    api.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    api.WaitForSingleObject.restype = w.DWORD
    api.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    api.OpenProcess.restype = w.HANDLE
    api.CloseHandle.argtypes = [w.HANDLE]
    api.CloseHandle.restype = w.BOOL
    api.GetProcessId.argtypes = [w.HANDLE]
    api.GetProcessId.restype = w.DWORD
    api.GetExitCodeProcess.argtypes = [w.HANDLE, ct.POINTER(w.DWORD)]
    api.GetExitCodeProcess.restype = w.BOOL
    handle = child.process._handle
    exit_code = w.DWORD()
    wait = api.WaitForSingleObject(int(handle), 0)
    require(wait == 0, f"original process not signaled: {wait}")
    require(api.GetProcessId(int(handle)) == identity.pid and creation_filetime(int(handle)) == identity.filetime,
            "original process identity differs from the owned handle")
    require(api.GetExitCodeProcess(int(handle), ct.byref(exit_code)), "original process exit code unavailable")
    require(exit_code.value == (code & 0xffffffff),
            f"original process exit code differs: Win32={exit_code.value}, Popen={code}")
    handle.Close()

    reopened = api.OpenProcess(0x101000, False, identity.pid)
    error = ct.get_last_error() if not reopened else 0
    row = {**vars(identity), "signal": True, "exit": code, "handle_closed": True,
           "pid_open_error": error}
    if not reopened:
        require(error == 87, f"PID query failed after release: {error}")
        return {**row, "pid_state": "absent"}
    try:
        reopened_birth = creation_filetime(reopened)
        state = api.WaitForSingleObject(reopened, 0)
        require(state in (0, 258), "reopened process wait failed")
        row.update(reopened_filetime=reopened_birth, reopened_signal=state == 0)
        if reopened_birth != identity.filetime:
            row["pid_state"] = "reused"
        else:
            row["pid_state"] = "exited_object" if state == 0 else "original_live"
    finally:
        require(api.CloseHandle(reopened), "PID verification handle close failed")
    return row
