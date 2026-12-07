"""Bounded local pipes. Blocking reads and writes stay off the control loop."""
import json
import os
from pathlib import Path
import queue
import subprocess
import threading

from run_pp import MAX_FRAME, pp, tick
from supervisor import require

WRITE_AGE = 250
MAX_REQUEST = 4096


def wire(frame):
    return (json.dumps(frame, ensure_ascii=True, allow_nan=False) + "\n").encode("utf-8")


class Child:
    def __init__(self, argv, logdir, name, *, control=False, oneshot=False):
        self.name = name
        self.oneshot = oneshot
        self.control = control
        self.received = queue.Queue(maxsize=1)
        self.outbox = queue.Queue(maxsize=8)
        self.failed = threading.Event()
        self.error = None
        self.thread = None
        self.pending = None
        self.serial = 0
        self.started = tick()
        with (logdir / (name + ".stderr")).open("xb") as stderr:
            self.process = subprocess.Popen(argv, cwd=Path(argv[0]).parent,
                                            stdin=subprocess.DEVNULL if oneshot else subprocess.PIPE,
                                            stdout=subprocess.PIPE, stderr=stderr, bufsize=0)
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
            with path.open("xb", buffering=0) as raw:
                if self.oneshot:
                    data = bytearray()
                    while chunk := os.read(self.process.stdout.fileno(), 65536):
                        raw.write(chunk)
                        data.extend(chunk)
                        require(len(data) <= MAX_FRAME, "oversized probe output")
                    require(data and data.endswith(b"\n"), "invalid probe output or EOF")
                    self.received.put_nowait((tick(), bytes(data)))
                    return
                pending = bytearray()
                while chunk := os.read(self.process.stdout.fileno(), 65536):
                    raw.write(chunk)
                    require(raw.tell() <= 64 * MAX_FRAME, "observer output limit")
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

    def request(self, op, **data):
        require(self.pending is None and self.received.empty(), f"{self.name}: unexpected response")
        self.serial += 1
        self.pending = tick()
        self.send(dict(id=self.serial, op=op, **data))

    def response(self, now, timeout):
        self.healthy()
        issued = self.started if self.oneshot else self.pending
        if self.received.empty():
            require(issued is None or now - issued < timeout, f"{self.name}: response timeout")
            return None
        if self.oneshot and self.process.poll() is None:
            require(now - issued < timeout, f"{self.name}: exit timeout")
            return None
        received, raw = self.received.get_nowait()
        require(issued is not None and issued <= received and received - issued < timeout and
                tick() - received < WRITE_AGE, f"{self.name}: unsolicited or delayed response")
        if self.oneshot:
            require(self.process.returncode == 0, f"{self.name}: probe EXIT {self.process.returncode}")
        frame = pp.parse_json(raw.decode("utf-8"))
        require(type(frame) is dict and (self.oneshot or frame["id"] == self.serial),
                f"{self.name}: wrong response id or shape")
        self.pending = None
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
        require(not self.reader.is_alive() and (self.thread is None or not self.thread.is_alive()),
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
        child.process.terminate()
        code = child.join(5)
    return {"name": child.name, "pid": child.process.pid, "exit": code, "forced": forced,
            "released": child.process.poll() is not None}
