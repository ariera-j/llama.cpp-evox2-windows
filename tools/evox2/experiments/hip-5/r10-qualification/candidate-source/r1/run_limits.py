"""Resource limits for the PP-A0 controller and its own processes."""
import os
import threading


STREAM_LIMIT = 1024 * 1024
GROWTH_LIMIT = 64 * 1024 * 1024
COMMIT_LIMIT = 512 * 1024 * 1024
POLL_MS = 250
MISSING_MS = 1000


class StreamLimit:
    def __init__(self, label):
        self.label = label
        self.remaining = STREAM_LIMIT

    def write(self, target, chunk):
        allowed = min(self.remaining, len(chunk))
        if allowed and target.write(memoryview(chunk)[:allowed]) != allowed:
            raise OSError(f"{self.label}: short log write")
        self.remaining -= allowed
        if allowed != len(chunk):
            raise ValueError(f"{self.label}: output limit exceeded")


class PipeLog:
    def __init__(self, pipe, target, label):
        self.error = None
        self.thread = threading.Thread(target=self.drain, args=(pipe, target, label), daemon=True)
        self.thread.start()

    def drain(self, pipe, target, label):
        limit = StreamLimit(label)
        try:
            with pipe:
                while chunk := os.read(pipe.fileno(), 16384):
                    limit.write(target, chunk)
        except (OSError, ValueError) as error:
            self.error = str(error)

    def check(self):
        if self.error:
            raise ValueError(self.error)

    def finish(self, timeout):
        self.thread.join(timeout)
        if self.thread.is_alive():
            raise ValueError("pipe drain unconfirmed")
        self.check()


class MemoryLimit:
    def __init__(self, read, label, limit=GROWTH_LIMIT, *, startup_ms=0, absolute_limit=None):
        self.read = read
        self.label = label
        self.limit = limit
        self.absolute_limit = absolute_limit
        self.baseline = None
        self.last = None
        self.startup_ms = startup_ms
        self.power_shell_startup = startup_ms > 0
        self.first = None

    def ready(self):
        self.startup_ms = 0

    def sample(self, tick, *, emit=None):
        now = tick()
        if self.last is not None:
            if now - self.last >= MISSING_MS:
                raise ValueError(f"{self.label}: resource sample missing")
            if now - self.last < POLL_MS:
                return
        sample = self.read()
        end = tick()
        if end - now >= MISSING_MS or (self.last is not None and end - self.last >= MISSING_MS):
            raise ValueError(f"{self.label}: resource sample late")
        if self.first is None:
            self.first = end
        cold = self.baseline is None and self.power_shell_startup
        if self.baseline is None and end - self.first >= self.startup_ms:
            self.baseline = sample
        self.last = end
        if emit:
            emit(end, *sample)
        if cold and max(sample[:2]) >= 128 * 1024 * 1024:
            raise ValueError(f"{self.label}: PowerShell cold-start memory limit exceeded")
        if self.absolute_limit is not None and max(sample[:2]) > self.absolute_limit:
            raise ValueError(f"{self.label}: planned memory ceiling exceeded")
        if self.baseline is not None and self.limit is not None and any(
                value - base >= self.limit for value, base in zip(sample[:2], self.baseline[:2])):
            raise ValueError(f"{self.label}: memory growth limit exceeded")


def windows_process_metrics(handle):
    import ctypes as ct
    from ctypes import wintypes as w

    class Counters(ct.Structure):
        _fields_ = [("size", w.DWORD), ("faults", w.DWORD)] + [
            (name, ct.c_size_t) for name in
            ("peak_ws", "ws", "peak_pool", "pool", "peak_nonpaged", "nonpaged", "pagefile", "peak_pagefile", "private")
        ]

    memory = ct.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    memory.argtypes = [w.HANDLE, ct.POINTER(Counters), w.DWORD]
    memory.restype = w.BOOL
    handles = ct.WinDLL("kernel32", use_last_error=True).GetProcessHandleCount
    handles.argtypes = [w.HANDLE, ct.POINTER(w.DWORD)]
    handles.restype = w.BOOL

    def read():
        c = Counters()
        c.size = ct.sizeof(c)
        h = w.DWORD()
        if not memory(handle, ct.byref(c), c.size) or not handles(handle, ct.byref(h)):
            raise ct.WinError(ct.get_last_error())
        return c.private, c.ws, h.value

    return read


def windows_parent_metrics(expected_pid, expected_filetime, creation_filetime):
    """Observe the exact PowerShell that started this connector."""
    import ctypes as ct
    from ctypes import wintypes as w

    if expected_pid != os.getppid():
        raise ValueError("launch PowerShell parent mismatch")
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    kernel.OpenProcess.restype = w.HANDLE
    kernel.CloseHandle.argtypes = [w.HANDLE]
    kernel.CloseHandle.restype = w.BOOL
    handle = kernel.OpenProcess(0x1400 | 0x00100000, False, expected_pid)
    if not handle:
        raise ct.WinError(ct.get_last_error())
    try:
        if creation_filetime(handle) != expected_filetime:
            raise ValueError("launch PowerShell creation time mismatch")
        memory = windows_process_metrics(handle)
        wait = kernel.WaitForSingleObject
        wait.argtypes = [w.HANDLE, w.DWORD]
        wait.restype = w.DWORD
    except BaseException:
        kernel.CloseHandle(handle)
        raise

    def read():
        if wait(handle, 0) != 258:
            raise ValueError("launch PowerShell exited or unreadable")
        return memory()

    def close():
        if not kernel.CloseHandle(handle):
            raise ct.WinError(ct.get_last_error())

    return read, close


class WorkerStopHandle:
    """Duplicate only the live supervisor's original handle to its bound PP child."""
    def __init__(self, owner, row, creation_filetime):
        import ctypes as ct
        from ctypes import wintypes as w

        api = ct.WinDLL("kernel32", use_last_error=True)
        api.DuplicateHandle.argtypes = [w.HANDLE, w.HANDLE, w.HANDLE, ct.POINTER(w.HANDLE),
                                        w.DWORD, w.BOOL, w.DWORD]
        api.DuplicateHandle.restype = w.BOOL
        api.GetProcessId.argtypes = [w.HANDLE]
        api.GetProcessId.restype = w.DWORD
        api.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
        api.WaitForSingleObject.restype = w.DWORD
        api.TerminateProcess.argtypes = [w.HANDLE, w.UINT]
        api.TerminateProcess.restype = w.BOOL
        api.CloseHandle.argtypes = [w.HANDLE]
        api.CloseHandle.restype = w.BOOL
        if row["ppid"] != owner.pid:
            raise ValueError("worker handle was not published by its owner")
        handle = w.HANDLE()
        # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_TERMINATE
        if not api.DuplicateHandle(int(owner._handle), row["handle"], -1, ct.byref(handle), 0x101001, False, 0):
            raise ct.WinError(ct.get_last_error())
        self.api, self.handle = api, handle
        self.pid = row["pid"]
        try:
            if api.GetProcessId(handle) != self.pid or creation_filetime(handle) != row["filetime"]:
                raise ValueError("duplicated worker handle identity mismatch")
        except (OSError, ValueError):
            self.close()
            raise

    def stop_if_running(self):
        state = self.api.WaitForSingleObject(self.handle, 0)
        if state == 0:
            return False
        if state != 258:
            raise OSError("owned worker wait failed")
        if not self.api.TerminateProcess(self.handle, 1) and self.api.WaitForSingleObject(self.handle, 0) != 0:
            raise OSError("owned worker stop failed")
        if self.api.WaitForSingleObject(self.handle, 3000) != 0:
            raise OSError("fallback worker exit unconfirmed")
        return True

    def close(self):
        if not self.api.CloseHandle(self.handle):
            raise OSError("duplicated worker handle close failed")
