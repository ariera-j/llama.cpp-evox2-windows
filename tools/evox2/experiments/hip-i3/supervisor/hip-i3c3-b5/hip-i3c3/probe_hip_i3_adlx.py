"""Collect an approved Windows ADLX probe with continuous clock anchors and an exit receipt."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

if __name__ == "__main__" and sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from hip_i3_contract import HEX, pinned, require
from hip_i3_live_adapter import Clock, Tail, make_clock_reader


def collect(exe, out, gpu_index):
    csv_path = out / "adlx.csv"
    tail = Tail(csv_path)
    clock = Clock()
    read_anchor = make_clock_reader()
    deadline = time.monotonic() + 30
    result = {"exit_code": None, "pid": None, "timed_out": False, "forced": False,
              "samples": 0, "error": None, "exit_confirmed": False}
    command = [str(exe), "--duration", "20", "--interval-ms", "2000", "--gpu-index",
               str(gpu_index), "--emit-pci-instance", "--output", str(csv_path)]
    with (out / "adlx.stdout.log").open("xb") as stdout, (out / "adlx.stderr.log").open("xb") as stderr, (
         out / "clock.jsonl").open("x", encoding="ascii") as anchors, (
         out / "arrivals.jsonl").open("x", encoding="ascii") as arrivals:
        process = None
        try:
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr)
            result["pid"] = process.pid
            try:
                index = 0
                while True:
                    if time.monotonic() >= deadline:
                        result["timed_out"] = True
                        raise TimeoutError("ADLX probe deadline expired")
                    code = process.poll()
                    anchor = read_anchor()
                    clock.add(anchor)
                    index += 1
                    anchors.write(json.dumps(anchor) + "\n")
                    anchors.flush()
                    if code not in (None, 0):
                        raise ValueError(f"ADLX exited with code {code}")
                    for _, origin in tail.poll(final=code == 0):
                        arrivals.write(json.dumps({"anchor": index, **origin}) + "\n")
                        result["samples"] += 1
                    arrivals.flush()
                    if code == 0:
                        require(result["samples"] > 0, "ADLX exited without samples")
                        break
                    try:
                        process.wait(timeout=0.05)
                    except subprocess.TimeoutExpired:
                        pass
            finally:
                if process.poll() is None:
                    result["forced"] = True
                    process.kill()
                result["exit_code"] = process.wait(timeout=2)
                result["exit_confirmed"] = True
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            result["error"] = str(exc)
        finally:
            tail.close()
            del process
            result["ok"] = (result["exit_code"] == 0 and result["exit_confirmed"] and
                            result["error"] is None and not result["forced"])
            with (out / "exit.json").open("x", encoding="utf-8") as receipt:
                json.dump(result | {"command": command}, receipt, indent=2)
                receipt.write("\n")
    return int(not result["ok"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--gpu-index", type=int, required=True)
    args = parser.parse_args()
    require(os.name == "nt", "Windows only")
    require(args.exe.is_absolute() and args.out.is_absolute(), "absolute paths required")
    require(HEX.fullmatch(args.sha256) and 0 <= args.gpu_index <= 63, "invalid hash or GPU index")
    pinned(args.exe, args.sha256)
    args.out.mkdir()
    return collect(args.exe, args.out, args.gpu_index)


if __name__ == "__main__":
    raise SystemExit(main())
