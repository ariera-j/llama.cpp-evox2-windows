"""Windows events and process identity, with a local-only filesystem fixture."""
import ctypes as ct
from ctypes import wintypes as w
import os
import time

SUFFIX = {"start": True, "stop": True, "heartbeat": False}


def now_ms():
    if os.name == "nt":
        return kernel.GetTickCount64()
    return time.monotonic_ns() // 1_000_000


if os.name == "nt":
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    advapi = ct.WinDLL("advapi32", use_last_error=True)

    class Attributes(ct.Structure):
        _fields_ = [("nLength", w.DWORD), ("lpSecurityDescriptor", ct.c_void_p), ("bInheritHandle", w.BOOL)]

    def native(dll, name, result, *args):
        fn = getattr(dll, name)
        fn.restype, fn.argtypes = result, args

    native(kernel, "GetTickCount64", ct.c_ulonglong)
    native(kernel, "GetCurrentProcess", w.HANDLE)
    native(kernel, "GetProcessId", w.DWORD, w.HANDLE)
    native(kernel, "GetProcessTimes", w.BOOL, w.HANDLE, *([ct.POINTER(w.FILETIME)] * 4))
    native(kernel, "CreateEventW", w.HANDLE, ct.POINTER(Attributes), w.BOOL, w.BOOL, w.LPCWSTR)
    native(kernel, "OpenEventW", w.HANDLE, w.DWORD, w.BOOL, w.LPCWSTR)
    native(kernel, "SetEvent", w.BOOL, w.HANDLE)
    native(kernel, "WaitForSingleObject", w.DWORD, w.HANDLE, w.DWORD)
    native(kernel, "TerminateProcess", w.BOOL, w.HANDLE, w.UINT)
    native(kernel, "CloseHandle", w.BOOL, w.HANDLE)
    native(kernel, "LocalFree", w.HLOCAL, w.HLOCAL)
    native(advapi, "ConvertStringSecurityDescriptorToSecurityDescriptorW", w.BOOL,
           w.LPCWSTR, w.DWORD, ct.POINTER(ct.c_void_p), ct.POINTER(w.DWORD))


def check(result):
    if not result:
        raise ct.WinError(ct.get_last_error())
    return result


def filetime_value(value):
    return (value.dwHighDateTime << 32) | value.dwLowDateTime


def handle_identity(handle):
    values = [w.FILETIME() for _ in range(4)]
    check(kernel.GetProcessTimes(handle, *[ct.byref(item) for item in values]))
    return [check(kernel.GetProcessId(handle)), filetime_value(values[0])]


def process_identity(process=None):
    if os.name == "nt":
        return handle_identity(kernel.GetCurrentProcess() if process is None else int(process._handle))
    pid = os.getpid() if process is None else process.pid
    with open(f"/proc/{pid}/stat", encoding="ascii") as stream:
        stat = stream.read()
    return [pid, int(stat.rsplit(")", 1)[1].split()[19])]


def terminate(process):
    if os.name == "nt":
        check(kernel.TerminateProcess(int(process._handle), 125))
    else:
        process.kill()


class NamedEvents:
    def __init__(self, prefix, directory, *, create=False, sid=None):
        self.handles = {}
        self.directory = directory
        self.create = create
        descriptor = ct.c_void_p()
        try:
            if os.name == "nt" and create:
                check(advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(
                    f"O:{sid}D:P(A;;GA;;;{sid})", 1, ct.byref(descriptor), None))
                attrs = Attributes(ct.sizeof(Attributes), descriptor, False)
            for name, manual in SUFFIX.items():
                if os.name == "nt":
                    full = prefix + "-" + name
                    if create:
                        ct.set_last_error(0)
                        handle = check(kernel.CreateEventW(ct.byref(attrs), manual, False, full))
                        self.handles[name] = handle
                        if ct.get_last_error() == 183:
                            raise ValueError(f"event collision: {name}")
                    else:
                        self.handles[name] = check(kernel.OpenEventW(0x100000, False, full))
                else:
                    path = directory / ("event-" + name)
                    if create:
                        with path.open("xb") as stream:
                            stream.write(b"0")
                    self.handles[name] = path
        except BaseException:
            self.close()
            raise
        finally:
            if descriptor.value:
                kernel.LocalFree(descriptor)

    def signal(self, name):
        if os.name == "nt":
            check(kernel.SetEvent(self.handles[name]))
        else:
            with self.handles[name].open("r+b") as stream:
                stream.write(b"1")

    def signaled(self, name):
        if os.name == "nt":
            result = kernel.WaitForSingleObject(self.handles[name], 0)
            if result not in (0, 258):
                raise ct.WinError(ct.get_last_error())
            return result == 0
        # The offline fixture approximates auto-reset. Windows tests check the native event.
        with self.handles[name].open("r+b") as stream:
            result = stream.read(1) == b"1"
            if result and name == "heartbeat":
                stream.seek(0)
                stream.write(b"0")
            return result

    def close(self):
        for handle in self.handles.values():
            if os.name == "nt":
                kernel.CloseHandle(handle)
            elif self.create:
                handle.unlink(missing_ok=True)
        self.handles.clear()
