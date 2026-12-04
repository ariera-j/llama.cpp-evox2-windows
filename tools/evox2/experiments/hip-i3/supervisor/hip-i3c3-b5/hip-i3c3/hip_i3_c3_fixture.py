"""B1-shaped protocol fixture. Only config, event handles, ticks and an exclusive log are used."""
import argparse
import json
import os
from pathlib import Path
import sys
import time

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from hip_i3_b1_interface import event_prefix
from hip_i3_c3_contract import PERIOD_MS, LIMITS
from hip_i3_contract import RUN, parse, require, pinned
from hip_i3_events import NamedEvents, now_ms


def parent_wait(config):
    from hip_i3_events import process_identity
    pid = config["supervisor_pid"]
    expected = [pid, config["supervisor_start_100ns"]]
    if os.name != "nt":
        require(process_identity() != expected and os.getppid() == pid, "invalid parent")
        proc = type("Parent", (), {"pid": pid})()
        require(process_identity(proc) == expected, "fixture parent identity mismatch")
        return lambda: os.getppid() == pid, lambda: None

    import ctypes as ct
    from ctypes import wintypes as w
    from hip_i3_events import check, kernel, native
    native(kernel, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
    handle = check(kernel.OpenProcess(0x101000, False, pid))
    try:
        proc = type("Parent", (), {"_handle": handle})()
        require(process_identity(proc) == expected, "fixture parent identity mismatch")
    except BaseException:
        kernel.CloseHandle(handle)
        raise
    return lambda: kernel.WaitForSingleObject(handle, 0) == 258, lambda: kernel.CloseHandle(handle)


def run(directory, run_id, config_sha):
    from hip_i3_events import process_identity
    config_path = directory / "driver-config.json"
    pinned(config_path, config_sha)
    config = parse(config_path.read_bytes())
    require(set(config) == set(LIMITS) | {"supervisor_pid", "supervisor_start_100ns"}
            and all(type(config[k]) is type(v) and config[k] == v for k, v in LIMITS.items()), "fixture config mismatch")
    pid, creation = process_identity()
    parent_alive, close_parent = parent_wait(config)
    launch = now_ms()
    events = None
    try:
        with (directory / "driver.jsonl").open("x", encoding="utf-8", newline="\n") as log:
            seq = 0

            def emit(kind, **fields):
                nonlocal seq
                seq += 1
                log.write(json.dumps({"schema": 1, "seq": seq, "kind": kind, "ticks_ms": now_ms(), **fields}) + "\n")
                log.flush()

            emit("limits", process=pid, config=config)
            events = NamedEvents(event_prefix(run_id), directory)
            emit("driver_ready", pid=pid, process_start_100ns=creation)
            max_beat = config["heartbeat_ms"]
            while parent_alive() and now_ms() - launch < max_beat and not events.signaled("stop"):
                if events.signaled("start"):
                    if events.signaled("stop") or not parent_alive() or not events.signaled("heartbeat"):
                        break
                    started = last_beat = now_ms()
                    emit("heartbeat_consumed")
                    print("fixture start", flush=True)
                    while True:
                        tick = now_ms()
                        if (not parent_alive() or events.signaled("stop") or tick - last_beat >= max_beat
                                or tick - launch >= config["wall_ms"]):
                            break
                        if tick - started >= PERIOD_MS:
                            emit("driver_end", exit_code=0)
                            return 0
                        if events.signaled("heartbeat"):
                            last_beat = now_ms()
                            emit("heartbeat_consumed")
                        time.sleep(0.005)
                    break
                time.sleep(0.005)
            emit("stopped")
            emit("driver_end", exit_code=2)
            return 2
    finally:
        if events is not None:
            events.close()
        close_parent()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("run_id")
    parser.add_argument("config_sha")
    if sys.argv[1:2] in (["model"], ["--mode=model"]) or sys.argv[1:3] == ["--mode", "model"]:
        return 3
    args = parser.parse_args()
    require(RUN.fullmatch(args.run_id) and args.directory.name == args.run_id, "invalid fixture run")
    return run(args.directory, args.run_id, args.config_sha)


if __name__ == "__main__":
    raise SystemExit(main())
