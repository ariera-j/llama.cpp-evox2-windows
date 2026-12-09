"""Finite single-shot outer SSH control driver for pp-a0-control-hb-v1.

Spawns one command (e.g., ssh to EVO-X2 running Invoke-PpConnection.ps1 -ExternalLease),
reads bounded stdout lines, and replies 1:1 with a bounded JSON ACK on stdin whenever
a valid pp-a0-control-hb-v1 challenge frame is observed. No unbounded queue is kept.
"""
import argparse
import json
import subprocess
import sys

CONTROL_HEARTBEAT_SCHEMA = "pp-a0-control-hb-v1"
MAX_STDOUT_LINE_BYTES = 4096
MAX_ACK_BYTES = 512


def build_ack_frame(challenge):
    if type(challenge) is not dict:
        return None
    if challenge.get("schema") != CONTROL_HEARTBEAT_SCHEMA or challenge.get("kind") != "challenge":
        return None
    run_id = challenge.get("run_id")
    generation = challenge.get("generation")
    seq = challenge.get("seq")
    nonce = challenge.get("nonce")
    issued_tick = challenge.get("issued_tick")
    if not (type(run_id) is str and type(generation) is str and type(seq) is int and
            type(nonce) is str and type(issued_tick) is int):
        return None
    return {
        "schema": CONTROL_HEARTBEAT_SCHEMA,
        "kind": "ack",
        "run_id": run_id,
        "generation": generation,
        "seq": seq,
        "nonce": nonce,
        "echo_issued_tick": issued_tick,
    }


def try_parse_challenge(line_bytes):
    if not line_bytes or len(line_bytes) > MAX_STDOUT_LINE_BYTES:
        return None
    stripped = line_bytes.strip()
    if not (stripped.startswith(b"{") and stripped.endswith(b"}")):
        return None
    try:
        frame = json.loads(stripped.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    return build_ack_frame(frame)


def run_driver(command, *, max_acks=100000, suppress_challenges=False, stdout_sink=None):
    if stdout_sink is None:
        stdout_sink = sys.stdout.buffer
    proc = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=None,
        bufsize=0,
    )
    ack_count = 0
    try:
        assert proc.stdout is not None and proc.stdin is not None
        while True:
            raw_line = proc.stdout.readline(MAX_STDOUT_LINE_BYTES + 1)
            if not raw_line:
                break
            ack = try_parse_challenge(raw_line)
            if ack is not None:
                if ack_count >= max_acks:
                    break
                payload = (json.dumps(ack, ensure_ascii=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
                if len(payload) > MAX_ACK_BYTES:
                    break
                try:
                    proc.stdin.write(payload)
                    proc.stdin.flush()
                except BrokenPipeError:
                    break
                ack_count += 1
                if not suppress_challenges:
                    stdout_sink.write(raw_line)
                    stdout_sink.flush()
            else:
                stdout_sink.write(raw_line)
                stdout_sink.flush()
    finally:
        if proc.stdin is not None:
            try:
                proc.stdin.close()
            except OSError:
                pass
        if proc.stdout is not None:
            try:
                proc.stdout.close()
            except OSError:
                pass
    return proc.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suppress-challenges", action="store_true",
                        help="Do not echo challenge frames to local stdout.")
    parser.add_argument("command", nargs=argparse.REMAINDER,
                        help="Command to execute (prefix with --).")
    args = parser.parse_args()
    cmd = list(args.command)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        print("ERROR: missing command after --", file=sys.stderr)
        return 2
    return run_driver(cmd, suppress_challenges=args.suppress_challenges)


if __name__ == "__main__":
    raise SystemExit(main())
