"""Read-only native RAM probe and a bounded subset of portable Gate tests."""
import argparse
import ctypes as ct
import json
import os
from pathlib import Path
import queue
import threading
import time

from run_pp import ram_monitor, tick
import test_supervisor as tests


def native_ram(count):
    if os.name != "nt":
        raise RuntimeError("Windows native RAM probe requires Windows")
    inbox = queue.Queue()
    stop = threading.Event()
    sampler = threading.Thread(target=ram_monitor, args=(inbox, stop), daemon=True)
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    kernel.QueryPerformanceCounter.argtypes = [ct.POINTER(ct.c_longlong)]
    kernel.QueryPerformanceFrequency.argtypes = [ct.POINTER(ct.c_longlong)]
    frequency = ct.c_longlong()
    if not kernel.QueryPerformanceFrequency(ct.byref(frequency)):
        raise ct.WinError(ct.get_last_error())
    page = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else None
    if page is None:
        # Windows Python exposes the OS page size here.
        import mmap
        page = mmap.PAGESIZE
    sampler.start()
    try:
        for _ in range(count):
            capture, frame = inbox.get(timeout=1)
            now = tick()
            qpc = ct.c_longlong()
            if not kernel.QueryPerformanceCounter(ct.byref(qpc)):
                raise ct.WinError(ct.get_last_error())
            if frame["kind"] != "ram" or not 0 <= now - capture < 1000:
                raise RuntimeError(frame)
            print(json.dumps(dict(frame, received_ms=now, qpc_ms=qpc.value * 1000 // frequency.value,
                                  utc_ns=time.time_ns(), page_size=page,
                                  pages={k: frame[k] // page for k in ("available","commit","limit")},
                                  byte_aligned=all(frame[k] % page == 0 for k in ("available","commit","limit")))),
                  flush=True)
    finally:
        stop.set()
        sampler.join(2)
        if sampler.is_alive():
            raise RuntimeError("native sampler did not stop")


def gate_subset():
    c = tests.check
    c("RAM-floor-equal", "True", lambda: tests.after_frame("equal", available=tests.RAM_FLOOR))
    c("RAM-floor-below", "RAM floor", lambda: tests.after_frame("stop", available=tests.RAM_FLOOR-1))
    c("commit-floor", "commit floor", lambda: tests.after_frame("stop", commit=30*tests.GIB))
    c("stale", "missing or stale ram", lambda: tests.timed(1100))
    c("monitor-stopped", "required monitor stopped", lambda: tests.timed(250, monitor_alive=False))
    c("wall-timeout", "wall timeout", lambda: tests.timed(15100))
    c("lease-expiry", "lease expired", lambda: tests.timed(5100))
    c("wrong-parent", "reject:owned worker parent mismatch", tests.wrong_parent)
    c("reused-identity", "reject:worker marker identity mismatch",
      lambda: tests.begin()[0].start_marker(42, 12346, 200))
    c("residual-event", "reject:occupancy", lambda: tests.begin(named=["Local\\orphan"]))
    c("failed-recovery", "hold", lambda: tests.complete(recovered=False)[0])
    c("short-child-and-owned-stop", "owned stop and short exit", tests.local_process)
    for result in tests.RESULTS:
        print(json.dumps(result))
    return int(any(result["status"] == "FAIL" for result in tests.RESULTS))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("ram", "gate"))
    args = parser.parse_args()
    return native_ram(25) if args.mode == "ram" else gate_subset()


if __name__ == "__main__":
    raise SystemExit(main())
