"""Harmless CPU child for supervisor qualification; no HIP or device imports."""
import json
import os
from pathlib import Path
import sys
import time


def filetime():
    if os.name != "nt":
        return int(Path("/proc/self/stat").read_text().rsplit(")", 1)[1].split()[19]) + 1
    import ctypes as c
    from ctypes import wintypes as w
    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = w.HANDLE
    times = kernel.GetProcessTimes
    times.argtypes = [w.HANDLE] + [c.POINTER(w.FILETIME)] * 4
    times.restype = w.BOOL
    result = [w.FILETIME() for _ in range(4)]
    if not times(kernel.GetCurrentProcess(), *(c.byref(x) for x in result)):
        raise c.WinError(c.get_last_error())
    return (result[0].dwHighDateTime << 32) | result[0].dwLowDateTime


def main():
    run_id, output, delay = sys.argv[1:]
    output = Path(output)
    output.mkdir()
    print(f"PP-A0 start run_id={run_id} process_index=1 pid={os.getpid()} "
          f"creation_filetime={filetime()} utc_ms={time.time_ns() // 1000000}", flush=True)
    for phase in ("backend_setup", "device_alloc", "fixture_upload", "measure", "validate",
                  "backend_teardown", "file_output", "complete"):
        if phase == "measure":
            time.sleep(int(delay) / 1000)
        print(f"PP-A0 phase={phase} utc_ms={time.time_ns() // 1000000}", flush=True)
    print("harmless qualification stderr", file=sys.stderr, flush=True)
    with (output / "qualification.json").open("x") as out:
        json.dump({"kind": "harmless-cpu-v1"}, out)


if __name__ == "__main__":
    main()
