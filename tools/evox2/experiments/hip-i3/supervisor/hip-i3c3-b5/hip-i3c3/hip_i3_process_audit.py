"""Read-only Windows C3 interpreter census and replay contract."""
import argparse
from contextlib import ExitStack, contextmanager
import ctypes as ct
from ctypes import wintypes as w
import json
import ntpath
import os
from pathlib import Path, PureWindowsPath
import re
import sys
import time

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from hip_i3_c3_contract import PYTHON, ROOT
from hip_i3_contract import FULL, RUN, identity, integer, keys, require
from hip_i3_events import check, filetime_value, handle_identity, process_identity

CENSUS_VERSION = 1
PID_MAX = (1 << 32) - 1
MAX_ROWS = 16384
MAX_NATIVE_BUFFER = 65536
NO_MORE_FILES = 18
LENGTH_STATUSES = {0xC0000004, 0xC0000023, 0x80000005}
WRAPPER = "invoke-hipi3c3.ps1"
SUPERVISOR = "hip_i3_supervisor.py"
AUDITOR = "get-hipi3preaudit.ps1"
EVENTS = "watch-hipi3c3events.ps1"
COLLECTOR = "hip_i3_process_audit.py"
C0 = "invoke-hipi3c3c0a2.ps1"
ENTRIES = {WRAPPER, SUPERVISOR, AUDITOR, EVENTS, COLLECTOR, C0, "hip_i3_c3_fixture.py",
           "monitor-llamaprocess.ps1", "monitor-evox2ramdetail.ps1", "audit_hip_i3_c3.py",
           "run_hip_i3_load.py"}
STANDARD_ENTRIES = {"monitor-llamaprocess.ps1", "monitor-evox2ramdetail.ps1"}
PY_NAMES = re.compile(r"(?:python(?:[0-9]+(?:\.[0-9]+)?t?)?w?(?:_d)?|pyw?|py-manager|pypy(?:[0-9]+(?:\.[0-9]+)?)?w?)\.exe\Z")
PS_NAMES = {"powershell.exe", "pwsh.exe", "powershell_ise.exe"}
FAILURES = {"open", "identity", "owner", "image", "basic", "command", "argv", "race"}

# Windows ABI types with fixed widths so layout tests also work on Linux.
U32 = ct.c_uint32
I32 = ct.c_int32
PTR = ct.c_void_p


class ProcessEntry(ct.Structure):
    _fields_ = [("size", U32), ("usage", U32), ("pid", U32), ("heap", ct.c_size_t),
                ("module", U32), ("threads", U32), ("parent", U32), ("priority", I32),
                ("flags", U32), ("name", ct.c_uint16 * 260)]


class ProcessBasic(ct.Structure):
    _fields_ = [("exit_status", I32), ("peb", PTR), ("mask", ct.c_size_t),
                ("priority", I32), ("pid", ct.c_size_t), ("parent", ct.c_size_t)]


class UnicodeString(ct.Structure):
    _fields_ = [("length", ct.c_uint16), ("maximum", ct.c_uint16), ("pointer", PTR)]


class TokenUser(ct.Structure):
    _fields_ = [("sid", PTR), ("attributes", U32)]


class NativeFault(ValueError):
    def __init__(self, code=0):
        super().__init__("native process audit failed")
        self.code = code & PID_MAX


class CensusHold(ValueError):
    def __init__(self, state, detail):
        super().__init__(f"{state} / HOLD: {detail}")
        self.state = state


def native_require(condition):
    if not condition:
        raise NativeFault()


def last_error():
    return NativeFault(ct.get_last_error())


def buffer_slice(buffer, used, pointer, length, header):
    start = ct.addressof(buffer)
    native_require(header <= used <= ct.sizeof(buffer) and pointer is not None
                   and start + header <= pointer <= start + used and 0 <= length <= start + used - pointer)
    offset = pointer - start
    return bytes(buffer[offset:offset + length])


def decode_command(buffer, used):
    header = ct.sizeof(UnicodeString)
    native_require(header <= used <= ct.sizeof(buffer))
    value = UnicodeString.from_buffer_copy(buffer)
    native_require(0 < value.length <= value.maximum and value.length % 2 == value.maximum % 2 == 0
                   and value.pointer is not None and value.pointer % 2 == 0)
    raw = buffer_slice(buffer, used, value.pointer, value.maximum, header)
    try:
        command = raw[:value.length].decode("utf-16-le")
    except UnicodeError:
        raise NativeFault() from None
    native_require(command.strip() and "\0" not in command)
    return command


def token_sid(buffer, used):
    header = ct.sizeof(TokenUser)
    native_require(header <= used <= ct.sizeof(buffer))
    pointer = TokenUser.from_buffer_copy(buffer).sid
    native_require(pointer is not None and pointer % 4 == 0)
    fixed = buffer_slice(buffer, used, pointer, 8, header)
    native_require(fixed[0] == 1 and fixed[1] <= 15)
    return buffer_slice(buffer, used, pointer, 8 + 4 * fixed[1], header)


def interpreter(name):
    return name in PS_NAMES or PY_NAMES.fullmatch(name) is not None


def census_entry(argv, name, root, parent, pinned_image):
    """Reduce parsed arguments to a finite vocabulary. Never return arbitrary text."""
    args = argv[1:]
    if name in PS_NAMES:
        flags = {"-noprofile", "-noninteractive", "-nologo", "-executionpolicy"}
        index = 0
        while index < len(args) and args[index].casefold() in flags:
            index += 2 if args[index].casefold() == "-executionpolicy" else 1
        script = index + 1 if index < len(args) and args[index].casefold() == "-file" else len(args)
    else:
        index = 0
        while index < len(args) and args[index] in {"-I", "-B", "-E", "-s", "-S", "-u", "-Xutf8", "-P"}:
            index += 1
        if index < len(args) and args[index] == "--":
            index += 1
        script = index
    candidate = args[script] if script < len(args) else ""
    entry = ntpath.basename(candidate.replace("/", "\\")).casefold()
    if entry not in ENTRIES:
        # Inline commands, interactive, modules, shell abbreviations, and ambiguous launch forms.
        suffix = ".ps1" if name in PS_NAMES else ".py"
        value = PureWindowsPath(candidate)
        direct = (name != "powershell_ise.exe" and candidate.casefold().endswith(suffix)
                  and value.is_absolute() and len(value.drive) == 2 and ".." not in value.parts
                  and not any(c in candidate[2:] for c in ':\r\n"<>|?*\0')
                  and "hip-i3c3" not in candidate.casefold()
                  and all(part == part.rstrip(" .") and not re.search(r"~[0-9]+", part)
                          for part in value.parts[1:]))
        if direct and not any(token in arg.casefold() for arg in args for token in ENTRIES):
            return {"kind": "other"}
        return {"kind": "opaque"}
    value = PureWindowsPath(candidate)
    expected = root / "standard" / entry if entry in STANDARD_ENTRIES else root / entry
    tail = args[script + 1:]

    def argument(flag):
        matches = [tail[i + 1] for i, arg in enumerate(tail[:-1]) if arg.casefold() == flag]
        return matches[0] if len(matches) == 1 else ""

    run_flag = "-runid" if name in PS_NAMES else "--run-id"
    token = argument(run_flag)
    run_id = token if RUN.fullmatch(token) else None
    role_value = argument("-auditrole" if name in PS_NAMES else "--role")
    role = role_value if role_value in {"pre", "post", "c0"} else None
    parent_flag = {AUDITOR: "-supervisorid", COLLECTOR: "--audit-pid", EVENTS: "-parentid"}.get(entry)
    bound = parent_flag is None or argument(parent_flag) == str(parent)
    if entry == EVENTS:
        bound = bound and run_id is not None and PureWindowsPath(argument("-rundirectory")) == ROOT / run_id
    return {"kind": "entry", "entry": entry, "fixed": value == expected and pinned_image,
            "run_id": run_id, "role": role, "bound": bound}


def walked(first, next_, row, last):
    ok = first(row)
    if not ok:
        raise NativeFault(last())
    while ok:
        yield row
        ok = next_(row)
    code = last()
    if code != NO_MORE_FILES:
        raise NativeFault(code)


class Native:
    def __init__(self):
        native_require(ct.sizeof(PTR) == 8)
        from hip_i3_events import advapi, kernel, native
        self.kernel, self.advapi = kernel, advapi
        self.powershell = PureWindowsPath(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        self.ntdll = ct.WinDLL("ntdll.dll")
        self.shell = ct.WinDLL("shell32.dll", use_last_error=True)
        native(kernel, "GetSystemTimeAsFileTime", None, ct.POINTER(w.FILETIME))
        native(kernel, "CreateToolhelp32Snapshot", PTR, U32, U32)
        native(kernel, "Process32FirstW", w.BOOL, PTR, ct.POINTER(ProcessEntry))
        native(kernel, "Process32NextW", w.BOOL, PTR, ct.POINTER(ProcessEntry))
        native(kernel, "OpenProcess", PTR, U32, w.BOOL, U32)
        native(kernel, "GetExitCodeProcess", w.BOOL, PTR, ct.POINTER(U32))
        native(kernel, "QueryFullProcessImageNameW", w.BOOL, PTR, U32, w.LPWSTR, ct.POINTER(U32))
        native(self.ntdll, "NtQueryInformationProcess", I32, PTR, U32, PTR, U32, ct.POINTER(U32))
        native(advapi, "OpenProcessToken", w.BOOL, PTR, U32, ct.POINTER(PTR))
        native(advapi, "GetTokenInformation", w.BOOL, PTR, U32, PTR, U32, ct.POINTER(U32))
        native(self.shell, "CommandLineToArgvW", ct.POINTER(w.LPWSTR), w.LPCWSTR, ct.POINTER(I32))

    def clock(self):
        stamp = w.FILETIME()
        self.kernel.GetSystemTimeAsFileTime(ct.byref(stamp))
        return filetime_value(stamp)

    @contextmanager
    def handle(self, handle):
        if not handle or handle == PTR(-1).value:
            raise last_error()
        try:
            yield handle
        finally:
            if not self.kernel.CloseHandle(handle):
                raise last_error()

    def snapshot(self):
        candidates, pids = {}, set()
        with self.handle(self.kernel.CreateToolhelp32Snapshot(2, 0)) as snapshot:
            item = ProcessEntry()
            item.size = ct.sizeof(item)
            for row in walked(lambda r: self.kernel.Process32FirstW(snapshot, ct.byref(r)),
                              lambda r: self.kernel.Process32NextW(snapshot, ct.byref(r)), item, ct.get_last_error):
                native_require(row.size == ct.sizeof(row) and row.pid not in pids and len(pids) < MAX_ROWS)
                pids.add(row.pid)
                name = bytes(row.name).decode("utf-16-le", "surrogatepass").partition("\0")[0].casefold()
                native_require(0 < len(name) < len(row.name))
                if interpreter(name):
                    candidates[row.pid] = (row.parent, name)
        return candidates, len(pids)

    def open(self, pid):
        return self.handle(self.kernel.OpenProcess(0x1000, False, pid))

    def ident(self, handle):
        try:
            return handle_identity(handle)
        except OSError:
            raise last_error() from None

    def alive(self, handle):
        exit_code = U32()
        if not self.kernel.GetExitCodeProcess(handle, ct.byref(exit_code)):
            raise last_error()
        return exit_code.value == 259

    def image(self, handle):
        size = U32(32768)
        path = ct.create_unicode_buffer(size.value)
        if not self.kernel.QueryFullProcessImageNameW(handle, 0, path, ct.byref(size)):
            raise last_error()
        native_require(0 < size.value < len(path) and path[size.value] == "\0"
                       and "\0" not in path[:size.value] and ntpath.isabs(path[:size.value]))
        return path[:size.value]

    def pinned_image(self, image, name):
        return PureWindowsPath(image) == (self.powershell if name in PS_NAMES else PYTHON)

    def basic(self, handle):
        value, used = ProcessBasic(), U32()
        status = self.ntdll.NtQueryInformationProcess(handle, 0, ct.byref(value), ct.sizeof(value), ct.byref(used))
        if status:
            raise NativeFault(status)
        native_require(used.value == ct.sizeof(value) and 0 < value.pid <= PID_MAX and 0 <= value.parent <= PID_MAX)
        return value.pid, value.parent

    def command(self, handle):
        used = U32()
        query = self.ntdll.NtQueryInformationProcess
        status = query(handle, 60, None, 0, ct.byref(used))
        if (status & PID_MAX) not in LENGTH_STATUSES:
            raise NativeFault(status)
        native_require(ct.sizeof(UnicodeString) < used.value <= MAX_NATIVE_BUFFER)
        buffer = ct.create_string_buffer(used.value)
        status = query(handle, 60, buffer, len(buffer), ct.byref(used))
        if status:
            raise NativeFault(status)
        return decode_command(buffer, used.value)

    def owner(self, handle):
        token = PTR()
        if not self.advapi.OpenProcessToken(handle, 8, ct.byref(token)):
            raise last_error()
        with self.handle(token.value):
            used = U32()
            query = self.advapi.GetTokenInformation
            if query(token, 1, None, 0, ct.byref(used)) or ct.get_last_error() != 122:
                raise last_error()
            native_require(ct.sizeof(TokenUser) < used.value <= MAX_NATIVE_BUFFER)
            buffer = ct.create_string_buffer(used.value)
            if not query(token, 1, buffer, len(buffer), ct.byref(used)):
                raise last_error()
            return token_sid(buffer, used.value)

    def argv(self, command):
        count = I32()
        values = self.shell.CommandLineToArgvW(command, ct.byref(count))
        if not values:
            raise last_error()
        try:
            native_require(0 < count.value <= len(command))
            return [values[i] for i in range(count.value)]
        finally:
            if self.kernel.LocalFree(ct.cast(values, PTR)):
                raise last_error()


def collect(api, run_id, role, audit_pid, self_ident, root):
    began = api.clock()
    first, count = api.snapshot()
    rows, held = [], {}
    with ExitStack() as handles:
        own = api.owner(handles.enter_context(api.open(self_ident[0])))
        for pid, (parent, name) in sorted(first.items()):
            row = dict(pid=pid, parent=parent, image=name, creation=None, owner="unknown", selector=None, failure=None)
            rows.append(row)
            try:
                step = "open"
                handle = handles.enter_context(api.open(pid))
                step = "owner"
                row["owner"] = "same" if api.owner(handle) == own else "different"
                step = "identity"
                actual_pid, creation = api.ident(handle)
                native_require(actual_pid == pid and 0 < creation < began and api.alive(handle))
                row["creation"] = creation
                step = "image"
                image = api.image(handle)
                native_require(ntpath.basename(image).casefold() == name)
                step = "basic"
                native_require(api.basic(handle) == (pid, parent))
                step = "command"
                command = api.command(handle)
                step = "argv"
                row["selector"] = census_entry(api.argv(command), name, root, parent, api.pinned_image(image, name))
                held[pid] = handle
            except NativeFault as exc:
                row["failure"] = [step, exc.code]
        second, check_count = api.snapshot()
        for row in rows:
            pid = row["pid"]
            if pid not in held:
                continue
            try:
                native_require(second.get(pid) == first[pid] and api.alive(held[pid])
                               and api.ident(held[pid]) == [pid, row["creation"]])
            except NativeFault as exc:
                row["failure"] = ["race", exc.code]
                row["selector"] = None
        ended = api.clock()
    return dict(version=CENSUS_VERSION, run_id=run_id, role=role, audit_pid=audit_pid, collector=self_ident,
                began=began, ended=ended, counts=[count, check_count], terminal=[NO_MORE_FILES, NO_MORE_FILES],
                rows=rows, recheck=[[pid, parent, name] for pid, (parent, name) in sorted(second.items())])


@contextmanager
def held_wrapper():
    api = Native()
    own_pid, parent = api.basic(api.kernel.GetCurrentProcess())
    native_require(own_pid == os.getpid() and parent == os.getppid())
    with api.open(parent) as handle:
        wrapper = api.ident(handle)
        native_require(wrapper[0] == parent and api.alive(handle))
        yield wrapper


def validate_census(data, run_id, role, auditor, *, owner=None, wrapper=None, event_worker=None):
    keys(data, {"version", "run_id", "role", "audit_pid", "collector", "began", "ended",
                "counts", "terminal", "rows", "recheck"}, "native census")
    require(type(data["version"]) is int and data["version"] == CENSUS_VERSION
            and data["run_id"] == run_id and data["role"] == role
            and integer(data["audit_pid"], 1, PID_MAX, "audit PID") == auditor[0], "native census binding")
    require(role in ("pre", "post", "c0") and type(run_id) is str and RUN.fullmatch(run_id),
            "invalid native audit role or run ID")
    require(role == "c0" or (owner is not None and wrapper is not None), "missing held supervisor or wrapper")
    require(role == "post" or event_worker is None, "event worker outside post-audit")
    begin = integer(data["began"], 1, FULL, "census start")
    integer(data["ended"], begin, FULL, "census end")
    require(type(data["terminal"]) is list and len(data["terminal"]) == 2
            and all(type(code) is int and code == NO_MORE_FILES for code in data["terminal"]),
            "UNKNOWN / HOLD: native enumeration incomplete")
    require(type(data["counts"]) is list and len(data["counts"]) == 2, "native enumeration counts")
    require(type(data["rows"]) is list and type(data["recheck"]) is list, "native enumeration missing")
    for count, rows in zip(data["counts"], (data["rows"], data["recheck"])):
        integer(count, max(1, len(rows)), MAX_ROWS, "native enumeration count")
    require(type(data["collector"]) is list and len(data["collector"]) == 2, "collector identity missing")
    collector = identity(*data["collector"])
    expected = {COLLECTOR: (collector, auditor[0], role)}
    if role == "c0":
        expected[C0] = (auditor, None, None)
    else:
        expected |= {WRAPPER: (wrapper, None, None), SUPERVISOR: (owner, wrapper[0], None),
                     AUDITOR: (auditor, owner[0], role)}
        if event_worker is not None:
            expected[EVENTS] = (event_worker, owner[0], None)
    observed, accepted = {}, {}
    residual, unknown = [], []
    for row in data["rows"]:
        keys(row, {"pid", "parent", "image", "creation", "owner", "selector", "failure"}, "native process row")
        pid = integer(row["pid"], 1, PID_MAX, "census PID")
        parent = integer(row["parent"], 0, PID_MAX, "census parent")
        name = row["image"]
        require(type(name) is str and interpreter(name) and pid not in observed, "invalid or duplicate interpreter")
        observed[pid] = [pid, parent, name]
        require(row["owner"] in ("same", "different", "unknown"), "invalid token owner relation")
        creation = row["creation"]
        if creation is not None:
            integer(creation, 1, begin - 1, "census FILETIME")
        failure, selector = row["failure"], row["selector"]
        if failure is not None:
            require(type(failure) is list and len(failure) == 2 and failure[0] in FAILURES
                    and selector is None, "invalid native failure")
            integer(failure[1], 0, PID_MAX, "native failure code")
            if failure[0] in ("open", "owner"):
                require(creation is None and row["owner"] == "unknown", "invalid unavailable owner evidence")
            else:
                require(row["owner"] != "unknown" and (creation is None) == (failure[0] == "identity"),
                        "incorrect partial process evidence")
            unknown.append(pid)
            continue
        require(creation is not None and row["owner"] != "unknown" and type(selector) is dict,
                "native interpreter evidence missing")
        kind = selector.get("kind")
        if kind in ("other", "opaque"):
            keys(selector, {"kind"}, "non-entry selector")
            if kind == "opaque":
                unknown.append(pid)
            continue
        keys(selector, {"kind", "entry", "fixed", "run_id", "role", "bound"}, "entry selector")
        entry, token = selector["entry"], selector["run_id"]
        require(kind == "entry" and type(entry) is str and entry in ENTRIES
                and type(selector["fixed"]) is bool and type(selector["bound"]) is bool
                and selector["role"] in (None, "pre", "post", "c0")
                and (token is None or (type(token) is str and RUN.fullmatch(token))), "invalid entry selector")
        rule = expected.get(entry)
        right_image = name == ("powershell.exe" if entry.endswith(".ps1") else "python.exe")
        if (rule is None or entry in accepted or row["owner"] != "same" or not right_image
                or not selector["fixed"] or not selector["bound"] or token != run_id or [pid, creation] != rule[0]
                or (rule[1] is not None and parent != rule[1]) or selector["role"] != rule[2]):
            residual.append(pid)
        else:
            accepted[entry] = creation
    if unknown:
        detail = f"interpreter evidence unavailable for PIDs {unknown}"
        if residual:
            detail += f". Unexpected C3 processes also present at PIDs {residual}"
        raise CensusHold("UNKNOWN", detail)
    for item in data["recheck"]:
        require(type(item) is list and len(item) == 3, "invalid recheck interpreter")
        integer(item[0], 1, PID_MAX, "recheck PID")
        integer(item[1], 0, PID_MAX, "recheck parent")
        require(type(item[2]) is str and interpreter(item[2]), "invalid recheck image")
    if list(observed.values()) != data["recheck"]:
        raise CensusHold("UNKNOWN", "interpreter inventory changed")
    if residual:
        raise CensusHold("RESIDUAL", f"unexpected C3 process PIDs {residual}")
    if set(accepted) != set(expected):
        raise CensusHold("UNKNOWN", "current C3 census incomplete")
    require(accepted[COLLECTOR] >= auditor[1] and (role == "c0" or (
        owner[1] >= wrapper[1] and auditor[1] >= owner[1]
        and (event_worker is None or event_worker[1] >= owner[1]))), "current C3 process creation order")
    return collector


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--role", choices=("pre", "post", "c0"), required=True)
    parser.add_argument("--audit-pid", type=int, required=True)
    args = parser.parse_args()
    require(os.name == "nt" and RUN.fullmatch(args.run_id) and args.audit_pid == os.getppid(),
            "invalid native audit invocation")
    api = Native()
    own = process_identity()
    # Advance past the collector's creation tick before taking the first snapshot.
    deadline = time.monotonic() + 0.25
    while api.clock() <= own[1]:
        native_require(time.monotonic() < deadline)
        time.sleep(0.005)
    result = collect(api, args.run_id, args.role, args.audit_pid, own,
                     PureWindowsPath(Path(__file__).resolve().parent))
    if args.role == "c0":
        try:
            with api.open(args.audit_pid) as parent:
                auditor = api.ident(parent)
                native_require(auditor[0] == args.audit_pid and api.alive(parent))
                validate_census(result, args.run_id, "c0", auditor)
        except ValueError as exc:
            result["c0_stop"] = str(exc)
        else:
            result["c0_stop"] = None
    print(json.dumps(result, ensure_ascii=True, separators=(",", ":")))


if __name__ == "__main__":
    try:
        main()
    except NativeFault as exc:
        print(f"UNKNOWN / HOLD: native census unavailable ({exc.code})", file=sys.stderr)
        raise SystemExit(1)
    except Exception:
        # Native errors and argument data can include private process information.
        print("UNKNOWN / HOLD: native census unavailable", file=sys.stderr)
        raise SystemExit(1)
