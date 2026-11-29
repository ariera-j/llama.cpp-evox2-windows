"""No model, driver DLL, or GPU API. Match the B1 handshake and identity fields."""
import sys
import time
from pathlib import Path

from hip_i3_contract import parse
from hip_i3_events import NamedEvents, now_ms, process_identity


def main(directory, prefix, behavior):
    config = parse((directory / "driver-config.json").read_bytes())
    pid, creation = process_identity()
    with (directory / "driver.jsonl").open("x", encoding="utf-8", newline="\n") as log:
        import json
        events = NamedEvents(prefix, directory)
        try:
            log.write(json.dumps({"kind": "driver_ready", "pid": pid,
                                  "process_start_100ns": creation, "ticks_ms": now_ms()}) + "\n")
            log.flush()
            wait_start = now_ms()
            while not events.signaled("start"):
                if events.signaled("stop") or now_ms() - wait_start >= config["heartbeat_ms"]:
                    return 2
                time.sleep(0.005)
            if events.signaled("stop") or not events.signaled("heartbeat"):
                return 2
            print("dummy start", flush=True)
            if behavior == "hang":
                time.sleep(60)
                return 2
            started = last_beat = now_ms()
            while now_ms() - started < (160 if behavior == "normal" else 60000):
                tick = now_ms()
                if (events.signaled("stop") or tick - last_beat >= config["heartbeat_ms"]
                        or tick - wait_start >= config["wall_ms"]):
                    return 2
                if events.signaled("heartbeat"):
                    last_beat = tick
                time.sleep(0.005)
            log.write(json.dumps({"kind": "driver_end", "exit_code": 0, "ticks_ms": now_ms()}) + "\n")
            return 0
        finally:
            events.close()


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1]), sys.argv[2], sys.argv[3]))
