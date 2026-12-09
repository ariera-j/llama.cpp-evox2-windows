"""Single-run launcher and read-only recovery. See SUPERVISOR-DESIGN.md for observer protocol."""
import argparse
import csv
from collections import deque
import functools
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import queue
import re
import stat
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
PHASE = re.compile(r"PP-A0 phase=([a-z_]+) utc_ms=(\d+)(?: qpc=(\d+))?")
MAX_FRAME = 2**20
ADMISSION_LOCK = "pp-a0-admission.lock"
CONNECTION_LOCK = "pp-a0-connection.lock"
CONNECTOR_CANDIDATE = "outcome.candidate.json"
TERMINAL_CONFIRMATION = "terminal-confirmation.json"
TERMINAL_CONFIRMATION_SCHEMA = "pp-a0-terminal-confirmation-v1"
FINAL_PASS_STATES = ("pass", "perf_disturbance")
R1_CANDIDATE_STATES = ("candidate_pass", "candidate_perf_disturbance")
RAM_FENCE_MS = 100
INTERNAL_CENSUS_MODE = "internal-census-v1"
LEGACY_EXTERNAL_MODE = "legacy-external-v1"
CENSUS_SCHEMA = "pp-a0-module-census-v1"
CLOSURE_SCHEMA = "pp-a0-module-closure-v1"
CENSUS_FILENAME = "module-census.json"
CENSUS_TMP_FILENAME = "module-census.json.tmp"
CENSUS_MAX_MODULES = 512
CENSUS_MAX_UTF16_UNITS = 32768
CENSUS_MAX_BYTES = 256 * 1024
H3N_CORE = frozenset({"ggml.dll", "ggml-base.dll", "ggml-hip.dll", "amdhip64_7.dll", "hipblas.dll", "rocblas.dll"})
H3N_REMAINING = frozenset({"amd_comgr.dll", "rocm_kpack.dll", "rocsolver.dll", "libhipblaslt.dll", "origami.dll"})
H3N_ALL = H3N_CORE | H3N_REMAINING
CRT_REQUIRED = frozenset({"msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"})
OPENMP_REQUIRED = frozenset({"libomp140.x86_64.dll"})
MODULE_FAMILY = re.compile(r"^(?:ggml(?:[-_].*)?|amdhip.*|amd_comgr.*|(?:lib)?hipblas.*|"
                           r"rocblas.*|rocsolver.*|rocm_kpack.*|origami)\.dll$", re.I)
API_SET_PREFIXES = ("api-ms-win-", "ext-ms-")
UINT64_DEC = re.compile(r"[1-9][0-9]{0,19}")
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
            and not os.path.islink(path) and path.resolve() == path and path.stat().st_size == size
            and digest(path) == expected, f"file pin mismatch: {path}")


def module_evidence_mode(capsule):
    mode = capsule.get("module_evidence_mode", LEGACY_EXTERNAL_MODE)
    require(type(mode) is str and mode in (INTERNAL_CENSUS_MODE, LEGACY_EXTERNAL_MODE),
            f"unsupported module_evidence_mode: {mode}")
    return mode


def parse_uint64_str(value, label):
    require(type(value) is str and UINT64_DEC.fullmatch(value) is not None, f"invalid {label}")
    parsed = int(value)
    require(0 < parsed < 2**64, f"out-of-range {label}")
    return parsed


def is_api_set_name(name):
    return name.casefold().startswith(API_SET_PREFIXES)


def _is_windows_style_path(value):
    return "\\" in value or (len(value) >= 2 and value[1] == ":")


def _parse_module_path(value):
    require(type(value) is str and 0 < len(value) < CENSUS_MAX_UTF16_UNITS, "invalid module path length")
    require(all(ord(ch) >= 0x20 and ord(ch) != 0x7f for ch in value), "control character in module path")
    require(not value.startswith("\\\\?\\") and not value.startswith("\\??\\"),
            "device/alias prefix rejected in module path")
    if _is_windows_style_path(value):
        p = PureWindowsPath(value)
        require(p.is_absolute() and bool(p.drive) and ".." not in p.parts and "." not in p.parts,
                f"noncanonical Windows module path: {value}")
        return p, True
    p = Path(value)
    require(p.is_absolute() and ".." not in p.parts and "." not in p.parts, f"noncanonical module path: {value}")
    return p, False


def _paths_equal(left, right):
    left_win = isinstance(left, PureWindowsPath)
    right_win = isinstance(right, PureWindowsPath)
    if left_win and right_win:
        return left == right
    return os.path.normcase(str(left)) == os.path.normcase(str(right))


@functools.lru_cache(maxsize=1)
def windows_file_api():
    import ctypes as ct
    from ctypes import wintypes as w

    class ByHandleFileInfo(ct.Structure):
        _fields_ = [
            ("dwFileAttributes", w.DWORD),
            ("ftCreationTime", w.FILETIME),
            ("ftLastAccessTime", w.FILETIME),
            ("ftLastWriteTime", w.FILETIME),
            ("dwVolumeSerialNumber", w.DWORD),
            ("nFileSizeHigh", w.DWORD),
            ("nFileSizeLow", w.DWORD),
            ("nNumberOfLinks", w.DWORD),
            ("nFileIndexHigh", w.DWORD),
            ("nFileIndexLow", w.DWORD),
        ]

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = (w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE)
    kernel.CreateFileW.restype = w.HANDLE
    kernel.GetFileInformationByHandle.argtypes = (w.HANDLE, ct.POINTER(ByHandleFileInfo))
    kernel.GetFileInformationByHandle.restype = w.BOOL
    kernel.GetFinalPathNameByHandleW.argtypes = (w.HANDLE, w.LPWSTR, w.DWORD, w.DWORD)
    kernel.GetFinalPathNameByHandleW.restype = w.DWORD
    kernel.ReadFile.argtypes = (w.HANDLE, w.LPVOID, w.DWORD, ct.POINTER(w.DWORD), w.LPVOID)
    kernel.ReadFile.restype = w.BOOL
    kernel.CloseHandle.argtypes = (w.HANDLE,)
    kernel.CloseHandle.restype = w.BOOL
    kernel.GetFileAttributesW.argtypes = (w.LPCWSTR,)
    kernel.GetFileAttributesW.restype = w.DWORD
    kernel.GetFileType.argtypes = (w.HANDLE,)
    kernel.GetFileType.restype = w.DWORD
    return kernel, ByHandleFileInfo, w.HANDLE(-1).value


def check_no_reparse(path):
    p = Path(path)
    require(not os.path.islink(p), f"symlink rejected: {p}")
    if os.name == "nt":
        kernel, _, _ = windows_file_api()
        attrs = kernel.GetFileAttributesW(str(p))
        require(attrs != 0xFFFFFFFF and (attrs & 0x0400) == 0, f"reparse point rejected: {p}")
    require(p.is_file() and p.resolve(strict=True) == p, f"noncanonical or missing file: {p}")


class PinnedFileGuard:
    """Hold read-only handles on approved files from pre-launch pin check through post-run audit.

    Windows loader compatibility with FILE_SHARE_READ (denying write/delete) is unverified on
    EVO-X2 hardware and must be confirmed with a harmless Windows worker before live PP-A0 use.
    """

    def __init__(self):
        self._entries = []

    def pin(self, path, expected_bytes, expected_sha256):
        p = exact_path(path)
        require(re.fullmatch(r"[0-9a-f]{64}", expected_sha256) and type(expected_bytes) is int and expected_bytes > 0,
                f"invalid pin specification: {p}")
        check_no_reparse(p)
        if os.name == "nt":
            self._pin_windows(p, expected_bytes, expected_sha256)
        else:
            self._pin_posix(p, expected_bytes, expected_sha256)

    def _pin_posix(self, path, expected_bytes, expected_sha256):
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags)
        try:
            st = os.fstat(fd)
            require(stat.S_ISREG(st.st_mode) and st.st_size == expected_bytes, f"pinned file size mismatch: {path}")
            hasher = hashlib.sha256()
            os.lseek(fd, 0, os.SEEK_SET)
            while chunk := os.read(fd, 65536):
                hasher.update(chunk)
            require(hasher.hexdigest() == expected_sha256, f"pinned file SHA-256 mismatch: {path}")
            self._entries.append({
                "path": path,
                "handle": fd,
                "identity": (st.st_dev, st.st_ino),
                "bytes": expected_bytes,
                "sha256": expected_sha256,
            })
        except Exception:
            os.close(fd)
            raise

    def _pin_windows(self, path, expected_bytes, expected_sha256):
        import ctypes as ct
        from ctypes import wintypes as w

        kernel, ByHandleFileInfo, invalid_handle = windows_file_api()
        GENERIC_READ = 0x80000000
        FILE_SHARE_READ = 0x00000001
        OPEN_EXISTING = 3
        FILE_ATTRIBUTE_NORMAL = 0x00000080
        FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000

        handle = kernel.CreateFileW(
            str(path), GENERIC_READ, FILE_SHARE_READ, None, OPEN_EXISTING,
            FILE_ATTRIBUTE_NORMAL | FILE_FLAG_OPEN_REPARSE_POINT, None,
        )
        require(handle not in (None, invalid_handle), f"cannot pin file handle: {path}")
        try:
            info = ByHandleFileInfo()
            require(kernel.GetFileInformationByHandle(handle, ct.byref(info)) != 0,
                    f"GetFileInformationByHandle failed: {path}")
            require((info.dwFileAttributes & 0x0400) == 0, f"reparse point rejected on handle: {path}")
            size = (info.nFileSizeHigh << 32) | info.nFileSizeLow
            require(size == expected_bytes, f"pinned file size mismatch: {path}")
            buf = ct.create_unicode_buffer(32768)
            final_len = kernel.GetFinalPathNameByHandleW(handle, buf, len(buf), 0)
            require(0 < final_len < len(buf), f"GetFinalPathNameByHandleW failed: {path}")
            final_str = buf.value
            if final_str.startswith("\\\\?\\"):
                final_str = final_str[4:]
            require(PureWindowsPath(final_str) == PureWindowsPath(str(path)),
                    f"pinned file canonical path alias mismatch: {path}")
            hasher = hashlib.sha256()
            chunk_buf = (ct.c_ubyte * 65536)()
            read_bytes = w.DWORD(0)
            while True:
                ok = kernel.ReadFile(handle, chunk_buf, len(chunk_buf), ct.byref(read_bytes), None)
                require(ok != 0, f"ReadFile failed on pinned handle: {path}")
                if read_bytes.value == 0:
                    break
                hasher.update(bytes(chunk_buf[:read_bytes.value]))
            require(hasher.hexdigest() == expected_sha256, f"pinned file SHA-256 mismatch: {path}")
            identity = (int(info.dwVolumeSerialNumber), int(info.nFileIndexHigh), int(info.nFileIndexLow))
            self._entries.append({
                "path": path,
                "handle": handle,
                "identity": identity,
                "bytes": expected_bytes,
                "sha256": expected_sha256,
            })
        except Exception:
            kernel.CloseHandle(handle)
            raise

    def verify_unchanged(self):
        for entry in self._entries:
            path = entry["path"]
            check_no_reparse(path)
            if os.name == "nt":
                import ctypes as ct

                kernel, ByHandleFileInfo, invalid_handle = windows_file_api()
                handle = kernel.CreateFileW(str(path), 0x80000000, 0x00000001, None, 3, 0x00200080, None)
                require(handle not in (None, invalid_handle), f"TOCTOU re-open failed: {path}")
                try:
                    info = ByHandleFileInfo()
                    require(kernel.GetFileInformationByHandle(handle, ct.byref(info)) != 0,
                            f"TOCTOU GetFileInformationByHandle failed: {path}")
                    cur_id = (int(info.dwVolumeSerialNumber), int(info.nFileIndexHigh), int(info.nFileIndexLow))
                    cur_size = (info.nFileSizeHigh << 32) | info.nFileSizeLow
                    require((info.dwFileAttributes & 0x0400) == 0 and cur_id == entry["identity"]
                            and cur_size == entry["bytes"], f"TOCTOU file identity changed: {path}")
                finally:
                    kernel.CloseHandle(handle)
            else:
                st = os.lstat(path)
                require(stat.S_ISREG(st.st_mode) and (st.st_dev, st.st_ino) == entry["identity"]
                        and st.st_size == entry["bytes"], f"TOCTOU file identity changed: {path}")

    def close(self):
        if os.name == "nt":
            kernel, _, _ = windows_file_api()
            for entry in self._entries:
                kernel.CloseHandle(entry["handle"])
        else:
            for entry in self._entries:
                os.close(entry["handle"])
        self._entries.clear()


def h3n_runtime_inventory(runtime_dir):
    with (ROOT / "pp-a0/h3n-expected-runtime.tsv").open(newline="", encoding="ascii") as file:
        rows = [row for row in csv.DictReader(file, delimiter="\t") if row["category"] == "dll"]
    if _is_windows_style_path(str(runtime_dir)):
        base = PureWindowsPath(str(runtime_dir))
    else:
        base = Path(runtime_dir)
    return {row["relative_path"].casefold(): base / row["relative_path"] for row in rows}


def validate_closure_spec(spec, runtime_inventory):
    pp.keys(spec, ("schema", "h3n_required", "external_required", "optional_delay_imports"))
    require(spec["schema"] == CLOSURE_SCHEMA, "module closure schema mismatch")
    h3n_req = spec["h3n_required"]
    require(type(h3n_req) is list and all(type(x) is str for x in h3n_req), "invalid h3n_required list")
    h3n_lower = [x.casefold() for x in h3n_req]
    require(len(h3n_lower) == len(set(h3n_lower)) and set(h3n_lower) == H3N_ALL
            and H3N_ALL <= runtime_inventory.keys(), "h3n required closure must contain all 11 h3n DLLs")
    ext_req = spec["external_required"]
    require(type(ext_req) is dict and len(ext_req) > 0, "external_required closure missing")
    ucrt_hosts = 0
    for key, entry in ext_req.items():
        require(type(key) is str and key == key.casefold() and key.endswith(".dll")
                and not is_api_set_name(key), f"invalid external closure DLL key: {key}")
        pp.keys(entry, ("path", "origin", "version", "bytes", "sha256", "role"))
        parsed_path, _ = _parse_module_path(entry["path"])
        require(parsed_path.name.casefold() == key, f"external closure path filename mismatch: {key}")
        require(type(entry["origin"]) is str and bool(entry["origin"].strip()), f"missing origin: {key}")
        require(type(entry["version"]) is str and bool(entry["version"].strip()), f"missing version: {key}")
        require(entry["role"] in ("crt", "ucrt-host", "openmp"), f"invalid role for {key}")
        require(type(entry["bytes"]) is int and entry["bytes"] > 0, f"invalid bytes for {key}")
        require(type(entry["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]) is not None,
                f"invalid sha256 pin for {key}")
        if entry["role"] == "ucrt-host":
            ucrt_hosts += 1
    require(CRT_REQUIRED <= ext_req.keys(), "MSVC CRT closure incomplete")
    require(OPENMP_REQUIRED <= ext_req.keys(), "OpenMP closure incomplete")
    require(ucrt_hosts >= 1, "UCRT real host missing from closure")
    opt = spec["optional_delay_imports"]
    require(type(opt) is list and all(type(x) is str and x.casefold().endswith(".dll") for x in opt)
            and len({x.casefold() for x in opt}) == len(opt), "invalid optional_delay_imports")
    return ext_req


def verify_module_closure(paths, runtime_inventory, external_required):
    require(type(paths) is list and 0 < len(paths) <= CENSUS_MAX_MODULES, "module list empty or exceeds 512 limit")
    selected_h3n = {}
    selected_ext = {}
    seen_basenames = {}
    for value in paths:
        parsed_path, _ = _parse_module_path(value)
        name = parsed_path.name.casefold()
        require(bool(name), "empty module filename")
        require(not is_api_set_name(name), f"API-set name cannot be real module evidence: {name}")
        if name in seen_basenames:
            require(_paths_equal(seen_basenames[name], parsed_path),
                    f"duplicate module basename with different path: {name}")
        else:
            seen_basenames[name] = parsed_path
        if name in runtime_inventory or MODULE_FAMILY.fullmatch(name):
            require(name not in selected_h3n, f"duplicate h3n module in snapshot: {name}")
            require(name in runtime_inventory and _paths_equal(parsed_path, runtime_inventory[name]),
                    f"effective h3n module path mismatch: {name}")
            selected_h3n[name] = value
        if name in external_required:
            require(name not in selected_ext, f"duplicate external module in snapshot: {name}")
            expected_path, _ = _parse_module_path(external_required[name]["path"])
            require(_paths_equal(parsed_path, expected_path), f"effective external module path mismatch: {name}")
            selected_ext[name] = value
    missing_h3n = sorted(H3N_ALL - selected_h3n.keys())
    require(not missing_h3n, f"incomplete h3n closure in snapshot: {missing_h3n}")
    missing_ext = sorted(set(external_required.keys()) - selected_ext.keys())
    require(not missing_ext, f"incomplete CRT/UCRT/OpenMP closure in snapshot: {missing_ext}")
    return {"h3n": sorted(selected_h3n.values()), "external": sorted(selected_ext.values())}


def runtime_check(root, executable, pins, *, file_guard=None):
    expected = {executable.relative_to(root).as_posix()}
    seen = set()
    for entry in pins:
        rel = entry["relative_path"].replace("\\", "/")
        path = root.joinpath(*rel.split("/"))
        require(path.is_relative_to(root) and ".." not in path.parts and rel not in seen, "invalid runtime pin path")
        if file_guard is not None and entry["category"] == "dll":
            file_guard.pin(path, int(entry["bytes"]), entry["sha256"])
        else:
            pin_check(path, int(entry["bytes"]), entry["sha256"])
        expected.add(rel)
        seen.add(rel)
    require(len(pins) == 261 and sum(e["category"] == "dll" for e in pins) == 11 and
            sum(e["category"] == "data" for e in pins) == 250, "incomplete runtime inventory")
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    require(actual == expected, "runtime inventory contains extra or missing files")


def approved(capsule, root, *, file_guard=None):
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
        if file_guard is not None and name == "exe":
            file_guard.pin(path, row["bytes"], row["sha256"])
        else:
            pin_check(path, row["bytes"], row["sha256"])
    with (ROOT / "pp-a0/h3n-expected-runtime.tsv").open(newline="", encoding="ascii") as file:
        runtime_check(exe.parent, exe, list(csv.DictReader(file, delimiter="\t")), file_guard=file_guard)
    mode = module_evidence_mode(capsule)
    if mode == INTERNAL_CENSUS_MODE:
        require("module_closure" in capsule, "internal census capsule missing module_closure")
        runtime_inv = h3n_runtime_inventory(exe.parent)
        ext_req = validate_closure_spec(capsule["module_closure"], runtime_inv)
        for entry in ext_req.values():
            ext_path = exact_path(entry["path"])
            if file_guard is not None:
                file_guard.pin(ext_path, entry["bytes"], entry["sha256"])
            else:
                pin_check(ext_path, entry["bytes"], entry["sha256"])
    return argv, work


def check_connection(root, run_id, token):
    path = root / CONNECTION_LOCK
    if token is None:
        require(not os.path.lexists(path), "connection lock already held")
        return
    check_no_reparse(path)
    owner = pp.read_json(path)
    require(owner["run_id"] == run_id and owner["token"] == token and owner["pid"] == os.getppid(),
            "connection lock has a different owner")


def reserve(root, run_id, connection_token=None):
    require(type(run_id) is str and RUN_ID.fullmatch(run_id), "invalid run ID")
    check_connection(root, run_id, connection_token)
    directory = root / run_id
    directory.mkdir()
    if connection_token is not None:
        lock_record = {
            "run_id": run_id,
            "connection_token": connection_token,
            "owner_mode": "connector_deferred",
            "pid": os.getpid(),
            "created_utc_ns": time.time_ns(),
            **current_process_birth(),
        }
    else:
        lock_record = {"run_id": run_id}
    try:
        exclusive_json(root / ADMISSION_LOCK, lock_record)
        check_connection(root, run_id, connection_token)
    except (OSError, ValueError, KeyError, TypeError):
        hold_record = {"state": "hold", "reason": "admission lock unavailable"}
        if connection_token is not None:
            hold_record.update(candidate_state="hold", final_authority="connector", admission_lock_deferred=True)
        exclusive_json(directory / "outcome.json", hold_record)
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
    elif kind == "external_stop":
        detail = frame.get("reason")
        if not (isinstance(detail, str) and 0 < len(detail) <= 512):
            detail = "external control lost"
        gate.external_stop(now, detail, frame.get("capture"))
    elif kind == "presence":
        context["presence"] = frame
        if gate.state == "post" and frame["capture"] > gate.release_tick:
            gate.recovery(now, frame)
    elif kind == "image_evidence":
        require(context.get("module_evidence_mode") != INTERNAL_CENSUS_MODE,
                "external image_evidence rejected in internal-census-v1 mode")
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


def worker_output(gate, line, capsule, now, phase_qpc=None, emit=None):
    if match := MARKER.fullmatch(line):
        run_id, index, pid, stamp, _ = match.groups()
        require(run_id == capsule["run_id"] and int(index) == capsule["process_index"], "worker run identity mismatch")
        gate.start_marker(int(pid), int(stamp), now)
    elif match := PHASE.fullmatch(line):
        name, utc_str, qpc_str = match.groups()
        if qpc_str is not None:
            require(name in ("validate", "backend_teardown"), f"unexpected QPC on phase {name}")
            qpc_val = parse_uint64_str(qpc_str, f"{name} marker QPC")
            if phase_qpc is not None:
                require(name not in phase_qpc, f"duplicate QPC marker for {name}")
                phase_qpc[name] = qpc_val
            if emit is not None:
                emit("worker_phase_qpc", tick=now, phase=name, qpc=qpc_str)
        gate.worker_phase(name, int(utc_str), now)
    elif line.startswith("PP-A0 start") or line.startswith("PP-A0 phase"):
        raise ValueError("malformed worker marker")


def audit_internal_census(capsule, work, owned, phase_qpc, *, file_guard=None):
    tmp_path = work / CENSUS_TMP_FILENAME
    require(not os.path.lexists(tmp_path), "unrenamed module census temporary file present")
    census_path = work / CENSUS_FILENAME
    require(os.path.lexists(census_path), "missing internal module-census.json sidecar")
    check_no_reparse(census_path)
    st = census_path.stat()
    require(0 < st.st_size <= CENSUS_MAX_BYTES, "module-census.json empty or exceeds 256 KiB limit")
    raw = census_path.read_bytes()
    require(len(raw) == st.st_size and len(raw) <= CENSUS_MAX_BYTES, "module-census.json size mismatch")
    census_sha256 = hashlib.sha256(raw).hexdigest()
    doc = pp.parse_json(raw.decode("utf-8"))
    pp.keys(doc, (
        "schema", "run_id", "process_index", "pid", "creation_filetime",
        "qpc_frequency_hz", "validate_qpc", "capture_begin_qpc", "capture_end_qpc", "teardown_qpc",
        "capture_ms", "enumeration_passes", "module_count", "modules",
    ))
    identity = owned.identity
    require(doc["schema"] == CENSUS_SCHEMA, "module-census.json schema mismatch")
    require(doc["run_id"] == capsule["run_id"], "module-census.json run_id mismatch")
    require(doc["process_index"] == capsule["process_index"], "module-census.json process_index mismatch")
    require(doc["pid"] == identity.pid, "module-census.json PID mismatch")
    ft = parse_uint64_str(doc["creation_filetime"], "creation_filetime")
    require(ft == identity.filetime, "module-census.json Creation FILETIME mismatch")
    qpc_freq = parse_uint64_str(doc["qpc_frequency_hz"], "qpc_frequency_hz")
    validate_qpc = parse_uint64_str(doc["validate_qpc"], "validate_qpc")
    begin_qpc = parse_uint64_str(doc["capture_begin_qpc"], "capture_begin_qpc")
    end_qpc = parse_uint64_str(doc["capture_end_qpc"], "capture_end_qpc")
    teardown_qpc = parse_uint64_str(doc["teardown_qpc"], "teardown_qpc")
    require(qpc_freq > 0, "invalid QPC frequency")
    require(validate_qpc < begin_qpc <= end_qpc < teardown_qpc,
            "module-census.json violates strict QPC order validate < begin <= end < teardown")
    require(type(phase_qpc) is dict and "validate" in phase_qpc and "backend_teardown" in phase_qpc,
            "missing worker stdout QPC markers for validate/backend_teardown")
    require(phase_qpc["validate"] == validate_qpc, "validate QPC marker differs from module-census.json")
    require(phase_qpc["backend_teardown"] == teardown_qpc, "backend_teardown QPC marker differs from module-census.json")
    require(pp.number(doc["capture_ms"]), "invalid module-census.json capture_ms")
    require(type(doc["enumeration_passes"]) is int and doc["enumeration_passes"] == 2,
            "module-census.json requires 2-pass handle consistency check")
    modules = doc["modules"]
    require(type(modules) is list and type(doc["module_count"]) is int and doc["module_count"] == len(modules),
            "module-census.json module_count mismatch")
    runtime_dir = PureWindowsPath(capsule["executable"]).parent if _is_windows_style_path(capsule["executable"]) else Path(capsule["executable"]).parent
    runtime_inv = h3n_runtime_inventory(runtime_dir)
    ext_req = validate_closure_spec(capsule["module_closure"], runtime_inv)
    verified = verify_module_closure(modules, runtime_inv, ext_req)
    if file_guard is not None:
        file_guard.verify_unchanged()
    return {
        "schema": "pp-a0-census-audit-v1",
        "mode": INTERNAL_CENSUS_MODE,
        "verified": True,
        "sidecar_sha256": census_sha256,
        "sidecar_bytes": len(raw),
        "pid": identity.pid,
        "creation_filetime": str(identity.filetime),
        "qpc_frequency_hz": doc["qpc_frequency_hz"],
        "validate_qpc": doc["validate_qpc"],
        "capture_begin_qpc": doc["capture_begin_qpc"],
        "capture_end_qpc": doc["capture_end_qpc"],
        "teardown_qpc": doc["teardown_qpc"],
        "capture_ms": doc["capture_ms"],
        "module_count": doc["module_count"],
        "verified_modules": verified,
        "toctou_guard_verified": file_guard is not None,
    }


def audit_worker_detailed(capsule, work, owned, images, *, phase_qpc=None, file_guard=None):
    mode = module_evidence_mode(capsule)
    if mode == INTERNAL_CENSUS_MODE:
        require(images is None, "external image_evidence is forbidden in internal-census-v1 mode")
        try:
            census_audit = audit_internal_census(capsule, work, owned, phase_qpc, file_guard=file_guard)
        except (OSError, ValueError, KeyError, TypeError) as error:
            return False, {"mode": mode, "failure_class": "evidence_fail", "error": str(error), "census": None}
        try:
            result = pp.audit(capsule["plan"], work)
            identity = owned.identity
            require((result["pid"], result["creation_filetime"]) == (identity.pid, str(identity.filetime)) and
                    result["process_index"] == capsule["process_index"] and
                    all(result[k] == capsule[k] for k in ("weights_hash", "activation_hash")),
                    "worker output identity mismatch")
        except (OSError, ValueError, KeyError, TypeError) as error:
            return False, {"mode": mode, "failure_class": "evidence_fail", "error": str(error), "census": census_audit}
        if result["status"] != "PASS":
            return False, {"mode": mode, "failure_class": "numeric_fail", "error": "numeric comparison failed",
                           "census": census_audit}
        return True, {"mode": mode, "failure_class": None, "error": None, "census": census_audit}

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
    passed = result["status"] == "PASS"
    return passed, {"mode": mode, "failure_class": None if passed else "numeric_fail", "error": None, "census": None}


def audit_worker(capsule, work, owned, images, *, phase_qpc=None, file_guard=None):
    passed, detail = audit_worker_detailed(capsule, work, owned, images, phase_qpc=phase_qpc, file_guard=file_guard)
    if not passed and detail["failure_class"] == "evidence_fail":
        raise ValueError(detail["error"])
    return passed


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
    mode = LEGACY_EXTERNAL_MODE if qualification else module_evidence_mode(capsule)
    file_guard = PinnedFileGuard() if (not qualification and mode == INTERNAL_CENSUS_MODE) else None
    if not qualification:
        try:
            argv, work = approved(capsule, root, file_guard=file_guard)
        except (OSError, ValueError, KeyError, TypeError) as error:
            if file_guard is not None:
                file_guard.close()
            fail_outcome = {"state": "hold", "reason": str(error),
                            "module_evidence_mode": mode,
                            "audit_failure_class": "evidence_fail",
                            "internal_census_verified": False}
            if connection_token is not None:
                fail_outcome.update(candidate_state="hold", final_authority="connector", admission_lock_deferred=True)
            exclusive_json(directory / "outcome.json", fail_outcome)
            raise
    work.parent.mkdir()
    owned = process = None
    stop_attempt = None
    drains = []
    exit_seen = None
    worker_memory = None
    phase_qpc = {}
    audit_detail = {"mode": mode, "failure_class": None, "error": None, "census": None}
    context = {"module_evidence_mode": mode}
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
                            worker_output(gate, line.decode("utf-8", errors="replace").rstrip("\r\n"),
                                          capsule, tick(), phase_qpc=phase_qpc, emit=emit)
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
                                ok, audit_detail = audit_worker_detailed(
                                    capsule, work, owned, context.get("images"),
                                    phase_qpc=phase_qpc, file_guard=file_guard,
                                )
                                if audit_detail.get("census") is not None:
                                    exclusive_json(directory / "census-audit.json", audit_detail["census"])
                                    emit("internal_census_verified", tick=tick(),
                                         sidecar_sha256=audit_detail["census"]["sidecar_sha256"],
                                         module_count=audit_detail["census"]["module_count"])
                                if not ok:
                                    emit("worker_audit_error", tick=tick(),
                                         failure_class=audit_detail.get("failure_class"),
                                         reason=audit_detail.get("error") or "worker audit failed")
                        except (OSError, ValueError, KeyError, TypeError) as error:
                            audit_detail = {"mode": mode, "failure_class": "evidence_fail",
                                            "error": str(error), "census": None}
                            emit("worker_audit_error", tick=tick(), failure_class="evidence_fail", reason=str(error))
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
            if file_guard is not None:
                file_guard.close()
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
            failure_class = audit_detail.get("failure_class")
            if gate.stop_tick is not None and failure_class is None:
                failure_class = "monitor_fail"
            census_info = audit_detail.get("census")
            internal_state = gate.state if gate.state in FINAL_PASS_STATES else "hold"
            if connection_token is not None:
                reported_state = f"candidate_{internal_state}" if internal_state in FINAL_PASS_STATES else "hold"
            else:
                reported_state = internal_state
            outcome.update(
                state=reported_state,
                reason=gate.stop_reason or audit_detail.get("error"),
                process_released=gate.release_tick is not None,
                post_clean=gate.post_clean,
                recovery_points=gate.recovered,
                external_control_lost=gate.external_stop_tick is not None,
                module_evidence_mode=mode,
                audit_failure_class=failure_class,
                internal_census_verified=bool(census_info and census_info.get("verified") is True),
                census_sha256=None if census_info is None else census_info.get("sidecar_sha256"),
            )
            if connection_token is not None:
                outcome.update(
                    candidate_state=internal_state,
                    final_authority="connector",
                    admission_lock_deferred=True,
                )
            exclusive_json(directory / "outcome.json", outcome)
        if connection_token is None and outcome["state"] in FINAL_PASS_STATES:
            (root / ADMISSION_LOCK).unlink()
    return outcome


def _inspect_lock_readonly(path, run_id):
    exists = os.path.lexists(path)
    if not exists:
        return {"exists": False, "belongs_to_run": False, "corrupt_or_foreign": False}
    try:
        check_no_reparse(path)
        doc = pp.read_json(path)
        if type(doc) is not dict:
            return {"exists": True, "belongs_to_run": None, "corrupt_or_foreign": True}
        belongs = doc.get("run_id") == run_id
        return {"exists": True, "belongs_to_run": belongs, "corrupt_or_foreign": False}
    except (OSError, ValueError, KeyError, TypeError):
        return {"exists": True, "belongs_to_run": None, "corrupt_or_foreign": True}


def _read_json_readonly(path):
    if not os.path.lexists(path):
        return None, None
    try:
        check_no_reparse(path)
        doc = pp.read_json(path)
        require(type(doc) is dict, f"non-object JSON: {path.name}")
        return doc, None
    except (OSError, ValueError, KeyError, TypeError) as error:
        return None, str(error)


def read_terminal_document(path):
    check_no_reparse(path)
    with path.open("rb") as file:
        status = os.fstat(file.fileno())
        require(stat.S_ISREG(status.st_mode), f"terminal document not a regular file: {path.name}")
        data = file.read(MAX_FRAME + 1)
    require(0 < len(data) <= MAX_FRAME, f"terminal document size out of bounds: {path.name}")
    doc = pp.parse_json(data.decode("utf-8"))
    require(type(doc) is dict, f"non-object terminal document: {path.name}")
    return doc, {"sha256": hashlib.sha256(data).hexdigest(), "device": str(status.st_dev), "inode": str(status.st_ino)}


def confirmed_connector_candidate(conn_dir, run_id):
    candidate, identity = read_terminal_document(conn_dir / CONNECTOR_CANDIDATE)
    proof, _ = read_terminal_document(conn_dir / TERMINAL_CONFIRMATION)
    state = proof["state"]
    require(proof["schema"] == TERMINAL_CONFIRMATION_SCHEMA and proof["run_id"] == candidate["run_id"] == run_id
            and proof["candidate"] == identity and state in FINAL_PASS_STATES
            and candidate["state"] == candidate["r1_candidate_state"] == f"candidate_{state}"
            and candidate["connection_owner"]["run_id"] == run_id
            and candidate["authority"] == "connector_candidate",
            "terminal confirmation does not match connector candidate")
    start, end, checked = (proof[key] for key in ("publish_start_tick", "publish_end_tick", "revoke_checked_tick"))
    require(all(type(t) is int for t in (start, end, checked)) and 0 <= start <= end <= checked,
            "invalid terminal publication timestamps")
    lease = proof["lease"]
    summary = candidate.get("external_lease")
    if summary is None:
        require(lease is None, "unexpected terminal lease")
    else:
        issued, seq, deadline = (lease[key] for key in ("issued_tick", "seq", "deadline_tick"))
        require(lease["run_id"] == summary["run_id"] == run_id and lease["generation"] == summary["generation"]
                and all(type(t) is int for t in (issued, seq, deadline)) and summary["last_seq"] <= seq
                and summary["last_renew_tick"] <= issued <= start and checked < deadline
                and deadline == issued + summary["expiry_ms"], "invalid terminal lease or deadline exceeded")
    return {
        **candidate,
        "state": state,
        "authority": "connector_outcome",
        "terminal_commit_point": "terminal_confirmation_publish",
        "terminal_confirmation": proof,
    }


def interpret_run_outcome(root, run_id):
    """Read-only authoritative outcome interpretation shared by recover, connector, and launcher."""
    require(type(run_id) is str and RUN_ID.fullmatch(run_id), "invalid run ID")
    directory = root / run_id
    conn_dir = root / (run_id + ".connection")
    dir_exists = os.path.lexists(directory)
    conn_exists = os.path.lexists(conn_dir)
    require(dir_exists or conn_exists, "run unavailable")
    if dir_exists:
        require(not os.path.islink(directory) and directory.is_dir() and directory.resolve() == directory,
                "run unavailable")
    if conn_exists:
        require(not os.path.islink(conn_dir) and conn_dir.is_dir() and conn_dir.resolve() == conn_dir,
                "connection log unavailable")

    r1_outcome, r1_error = _read_json_readonly(directory / "outcome.json") if dir_exists else (None, None)
    is_connector = conn_exists or (
        isinstance(r1_outcome, dict) and (
            r1_outcome.get("final_authority") == "connector"
            or r1_outcome.get("state") in R1_CANDIDATE_STATES
        )
    )
    if not is_connector:
        if r1_error is not None:
            return {"state": "hold", "reason": f"R1 outcome unreadable: {r1_error}", "authority": "r1_corrupt"}
        return r1_outcome if r1_outcome is not None else {"state": "in_progress_or_unconfirmed"}

    adm_lock = _inspect_lock_readonly(root / ADMISSION_LOCK, run_id)
    conn_lock = _inspect_lock_readonly(root / CONNECTION_LOCK, run_id)
    locks = {"admission": adm_lock, "connection": conn_lock}

    if conn_exists and os.path.lexists(conn_dir / "lock-release-hold.json"):
        hold_doc, hold_err = _read_json_readonly(conn_dir / "lock-release-hold.json")
        if hold_doc is None:
            return {
                "state": "hold",
                "reason": f"lock-release-hold unreadable: {hold_err}",
                "authority": "connector_lock_release_hold",
                "locks": locks,
                "r1_outcome": r1_outcome,
            }
        return {
            **hold_doc,
            "state": "hold",
            "authority": "connector_lock_release_hold",
            "locks": locks,
            "r1_outcome": r1_outcome,
        }

    conn_outcome, conn_err = _read_json_readonly(conn_dir / "outcome.json") if conn_exists else (None, None)
    if conn_err is not None:
        return {
            "state": "hold",
            "reason": f"connector outcome unreadable: {conn_err}",
            "authority": "connector_corrupt",
            "locks": locks,
            "r1_outcome": r1_outcome,
        }
    conn_state = conn_outcome.get("state") if conn_outcome is not None else None
    if conn_state == "hold":
        reported = {
            **conn_outcome,
            "state": "hold",
            "authority": "connector_outcome",
            "locks": locks,
            "r1_outcome": r1_outcome,
        }
        if "post_clean" not in reported:
            if isinstance(conn_outcome.get("r1_recovery"), dict) and "post_clean" in conn_outcome["r1_recovery"]:
                reported["post_clean"] = conn_outcome["r1_recovery"]["post_clean"]
            elif isinstance(r1_outcome, dict) and "post_clean" in r1_outcome:
                reported["post_clean"] = r1_outcome["post_clean"]
        return reported

    if conn_outcome is not None:
        return {
            "state": "hold",
            "reason": "connector outcome predates terminal confirmation or has an invalid state",
            "authority": "connector_unconfirmed",
            "locks": locks,
            "r1_outcome": r1_outcome,
        }

    try:
        terminal = confirmed_connector_candidate(conn_dir, run_id)
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
        return {
            "state": "hold",
            "reason": f"terminal publication unconfirmed: {error}",
            "in_progress_or_unconfirmed": True,
            "authority": "connector_unconfirmed",
            "locks": locks,
            "r1_outcome": r1_outcome,
        }

    if any(lock["exists"] and lock["belongs_to_run"] is not False for lock in locks.values()):
        terminal.update(state="hold", terminal_commit_state=terminal["state"],
                        reason="post-commit lock cleanup incomplete",
                        authority="connector_post_commit_cleanup_incomplete")
    return {**terminal, "locks": locks, "r1_outcome": r1_outcome}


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
            print(json.dumps(interpret_run_outcome(root, args.target)))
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
        return 0 if result["state"] in (*FINAL_PASS_STATES, *R1_CANDIDATE_STATES) else 1
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"HOLD: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
