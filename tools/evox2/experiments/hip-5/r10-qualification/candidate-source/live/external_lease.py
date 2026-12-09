"""Bounded outer SSH control lease bound to a single run ID and control generation.

This lease is separate from the internal R1 supervisor lease, observer freshness,
and worker wall timeout. Loss of the outer lease triggers an irreversible stop
latch while allowing surviving local Windows observers to complete bounded
recovery and evidence preservation.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from supervisor import require

EXTERNAL_LEASE_SCHEMA = "pp-a0-external-lease-v1"
CONTROL_HEARTBEAT_SCHEMA = "pp-a0-control-hb-v1"
EXTERNAL_LEASE_RENEW_MS = 1000
EXTERNAL_LEASE_EXPIRY_MS = 5000
EXTERNAL_LEASE_MIN_EXPIRY_MS = 1000
EXTERNAL_LEASE_MAX_EXPIRY_MS = EXTERNAL_LEASE_EXPIRY_MS
EXTERNAL_LEASE_MAX_BYTES = 4096
EXTERNAL_LEASE_MAX_SEQ = 100000
EXTERNAL_LEASE_MAX_EVENTS = 64
CONTROL_HEARTBEAT_MAX_LINE_BYTES = 512
CONTROL_HEARTBEAT_MAX_ACK_RTT_MS = 2000
GENERATION_RE = re.compile(r"[A-Za-z0-9_-]{8,64}")
TOKEN_RE = re.compile(r"[0-9a-f]{32,128}")
NONCE_RE = re.compile(r"[0-9a-f]{16,64}")


def _strict_parse_json(text):
    def pairs_hook(pairs):
        obj = {}
        for k, v in pairs:
            require(k not in obj, f"duplicate key in lease frame: {k}")
            obj[k] = v
        return obj

    def reject_const(val):
        raise ValueError(f"invalid JSON constant: {val}")

    return json.loads(text, object_pairs_hook=pairs_hook, parse_constant=reject_const)


class ExternalLeaseController:
    """Windows monotonic-clock state machine for a single outer SSH control session."""

    def __init__(self, run_id, generation, token, *, expiry_ms=EXTERNAL_LEASE_EXPIRY_MS, created_tick=0):
        require(type(run_id) is str and 1 <= len(run_id) <= 80, "invalid lease run_id")
        require(type(generation) is str and GENERATION_RE.fullmatch(generation) is not None,
                "invalid control generation")
        require(type(token) is str and TOKEN_RE.fullmatch(token) is not None, "invalid lease token")
        require(type(expiry_ms) is int and EXTERNAL_LEASE_MIN_EXPIRY_MS <= expiry_ms <= EXTERNAL_LEASE_MAX_EXPIRY_MS,
                "invalid external lease expiry_ms")
        require(type(created_tick) is int and created_tick >= 0, "invalid created_tick")
        self.run_id = run_id
        self.generation = generation
        self._token_digest = hashlib.sha256(token.encode("ascii")).hexdigest()
        self.expiry_ms = expiry_ms
        self.created_tick = created_tick
        self.active = False
        self.revoked = False
        self.expired = False
        self.last_seq = 0
        self.last_renew_tick = None
        self.deadline_tick = None
        self.revoke_tick = None
        self.revoke_reason = None
        self.rejected_count = 0
        self.events = []

    def _record(self, event, tick, **extra):
        if len(self.events) < EXTERNAL_LEASE_MAX_EVENTS:
            self.events.append({"event": event, "tick": tick, **extra})

    def _reject(self, tick, reason):
        self.rejected_count += 1
        self._record("rejected", tick, reason=reason)
        raise ValueError(reason)

    def _verify_identity(self, frame, now):
        if type(frame) is not dict:
            self._reject(now, "malformed external lease frame")
        if frame.get("schema") != EXTERNAL_LEASE_SCHEMA:
            self._reject(now, "external lease schema mismatch")
        if frame.get("run_id") != self.run_id:
            self._reject(now, "external lease run_id mismatch")
        if frame.get("generation") != self.generation:
            self._reject(now, "external lease generation mismatch")
        token = frame.get("token")
        if type(token) is not str or TOKEN_RE.fullmatch(token) is None or hashlib.sha256(token.encode("ascii")).hexdigest() != self._token_digest:
            self._reject(now, "external lease token mismatch")

    def renew(self, frame, now):
        require(type(now) is int and now >= self.created_tick, "non-monotonic lease clock")
        self._verify_identity(frame, now)
        if frame.get("kind") != "renew":
            self._reject(now, "unexpected external lease frame kind")
        self.check(now)
        if self.revoked:
            self._reject(now, self.revoke_reason)
        issued = frame.get("issued_tick")
        if type(issued) is not int or not 0 <= issued <= now or now - issued >= self.expiry_ms:
            self._reject(now, "external lease issuance time is stale or invalid")
        seq = frame.get("seq")
        if type(seq) is not int or not (1 <= seq <= EXTERNAL_LEASE_MAX_SEQ) or seq <= self.last_seq:
            self._reject(now, "stale or replayed external lease sequence")
        if self.last_renew_tick is not None and issued <= self.last_renew_tick:
            self._reject(now, "clock regression during external lease renewal")
        self.last_seq = seq
        self.last_renew_tick = issued
        self.deadline_tick = issued + self.expiry_ms
        self.active = True
        self._record("renewed", now, seq=seq, deadline=self.deadline_tick)

    def revoke(self, reason, now, *, frame=None):
        require(type(now) is int and now >= self.created_tick, "non-monotonic lease clock")
        if frame is not None:
            self._verify_identity(frame, now)
            if frame.get("kind") != "revoke":
                self._reject(now, "unexpected external revoke frame kind")
        if not self.revoked:
            self.revoked = True
            self.active = False
            self.revoke_tick = now
            self.revoke_reason = reason
            self._record("revoked", now, reason=reason)

    def check(self, now):
        require(type(now) is int and now >= self.created_tick, "non-monotonic lease clock")
        if self.revoked:
            return False, self.revoke_reason
        if not self.active:
            if now - self.created_tick >= self.expiry_ms:
                self.expired = True
                self.revoked = True
                self.revoke_tick = now
                self.revoke_reason = "external lease initial grant timeout"
                self._record("expired", now, reason=self.revoke_reason)
                return False, self.revoke_reason
            return False, "external lease not yet granted"
        if now >= self.deadline_tick:
            self.expired = True
            self.revoked = True
            self.active = False
            self.revoke_tick = now
            self.revoke_reason = "external lease expired"
            self._record("expired", now, deadline=self.deadline_tick)
            return False, self.revoke_reason
        return True, None

    def summary(self):
        return {
            "schema": EXTERNAL_LEASE_SCHEMA,
            "run_id": self.run_id,
            "generation": self.generation,
            "expiry_ms": self.expiry_ms,
            "created_tick": self.created_tick,
            "active": self.active,
            "revoked": self.revoked,
            "expired": self.expired,
            "last_seq": self.last_seq,
            "last_renew_tick": self.last_renew_tick,
            "deadline_tick": self.deadline_tick,
            "revoke_tick": self.revoke_tick,
            "revoke_reason": self.revoke_reason,
            "rejected_count": self.rejected_count,
            "events": list(self.events),
        }


class FileLeaseChannel:
    """Bounded two-file local control channel (lease.json + revoke.json) for detached launcher."""

    def __init__(self, directory, controller):
        self.dir = Path(directory)
        self.controller = controller
        self.lease_path = self.dir / "lease.json"
        self.revoke_path = self.dir / "revoke.json"
        self._last_lease_digest = None
        self._revoke_seen = False

    def _read_bounded_json(self, path):
        for entry in (path, *path.absolute().parents):
            status = entry.lstat()
            require(not stat.S_ISLNK(status.st_mode) and
                    not getattr(status, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                    f"symlink or reparse point rejected in lease channel: {entry}")
        if os.name == "nt":
            raw = self._read_windows(path)
        else:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                require(stat.S_ISREG(os.fstat(fd).st_mode), f"lease channel file is not regular: {path}")
                with os.fdopen(fd, "rb", closefd=False) as file:
                    raw = file.read(EXTERNAL_LEASE_MAX_BYTES + 1)
            finally:
                os.close(fd)
        require(0 < len(raw) <= EXTERNAL_LEASE_MAX_BYTES, f"lease file size out of bounds: {path}")
        frame = _strict_parse_json(raw.decode("utf-8"))
        require(type(frame) is dict, "malformed external lease frame")
        return raw, frame

    def _read_windows(self, path):
        import ctypes as ct
        from ctypes import wintypes as w
        from run_pp import windows_file_api

        kernel, info_type, invalid_handle = windows_file_api()
        # Allow atomic replacement and open the reparse point itself.
        handle = kernel.CreateFileW(str(path), 0x80000000, 7, None, 3, 0x00200000, None)
        if handle in (None, invalid_handle):
            raise ct.WinError(ct.get_last_error())
        try:
            info = info_type()
            require(kernel.GetFileType(handle) == 1 and
                    kernel.GetFileInformationByHandle(handle, ct.byref(info)) and
                    not info.dwFileAttributes & (stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_DIRECTORY),
                    f"lease channel file is not a regular disk file: {path}")
            final_path = ct.create_unicode_buffer(32768)
            size = kernel.GetFinalPathNameByHandleW(handle, final_path, len(final_path), 0)
            require(4 < size < len(final_path) and Path(final_path.value[4:]) == path.absolute(),
                    f"lease channel handle path mismatch: {path}")
            buffer = ct.create_string_buffer(EXTERNAL_LEASE_MAX_BYTES + 1)
            received = w.DWORD()
            if not kernel.ReadFile(handle, buffer, len(buffer), ct.byref(received), None):
                raise ct.WinError(ct.get_last_error())
            return buffer.raw[:received.value]
        finally:
            kernel.CloseHandle(handle)

    def confirm_no_revoke(self, now):
        """Check for revocation at publication without accepting a renewal."""
        require(not self.controller.revoked, self.controller.revoke_reason)
        try:
            _, frame = self._read_bounded_json(self.revoke_path)
        except FileNotFoundError:
            require(self.dir.is_dir(), "external lease directory unavailable")
            return
        reason = frame.get("reason")
        if not (type(reason) is str and 0 < len(reason) <= 256):
            reason = "external control EOF"
        self.controller.revoke(reason, now, frame=frame)
        raise ValueError(reason)

    def poll(self, now):
        self.controller.check(now)
        if not self._revoke_seen and os.path.lexists(self.revoke_path):
            try:
                _, frame = self._read_bounded_json(self.revoke_path)
                reason = frame.get("reason")
                if not (type(reason) is str and 0 < len(reason) <= 256):
                    reason = "external control EOF"
                self.controller.revoke(reason, now, frame=frame)
                self._revoke_seen = True
            except (OSError, ValueError, RecursionError):
                # Reject malformed or foreign revoke without crashing the supervisor loop.
                pass

        if os.path.lexists(self.lease_path):
            try:
                raw, frame = self._read_bounded_json(self.lease_path)
                digest = hashlib.sha256(raw).digest()
                if digest != self._last_lease_digest:
                    self.controller.renew(frame, now)
                    self._last_lease_digest = digest
            except (OSError, ValueError, RecursionError):
                # Invalid, stale, foreign, or post-stop renewal is rejected and counted.
                pass

        return self.controller.check(now)


def write_lease_frame(directory, filename, frame):
    """Atomically write a bounded lease or revoke frame without leaving partial files."""
    target = Path(directory) / filename
    tmp = Path(directory) / (filename + ".tmp")
    payload = (json.dumps(frame, ensure_ascii=True, allow_nan=False) + "\n").encode("utf-8")
    require(len(payload) <= EXTERNAL_LEASE_MAX_BYTES, "lease frame exceeds 4 KiB limit")
    with tmp.open("wb") as out:
        out.write(payload)
        out.flush()
        os.fsync(out.fileno())
    os.replace(tmp, target)


class ControlHeartbeatSession:
    """Bounded 1:1 challenge-response state machine binding lease renewal to live SSH control."""

    def __init__(self, run_id, generation, token, *, expiry_ms=EXTERNAL_LEASE_EXPIRY_MS,
                 max_ack_rtt_ms=CONTROL_HEARTBEAT_MAX_ACK_RTT_MS, created_tick=0):
        require(type(run_id) is str and 1 <= len(run_id) <= 80, "invalid heartbeat run_id")
        require(type(generation) is str and GENERATION_RE.fullmatch(generation) is not None,
                "invalid heartbeat generation")
        require(type(token) is str and TOKEN_RE.fullmatch(token) is not None, "invalid heartbeat token")
        require(type(expiry_ms) is int and EXTERNAL_LEASE_MIN_EXPIRY_MS <= expiry_ms <= EXTERNAL_LEASE_MAX_EXPIRY_MS,
                "invalid heartbeat expiry_ms")
        require(type(max_ack_rtt_ms) is int and 100 <= max_ack_rtt_ms < expiry_ms,
                "invalid heartbeat max_ack_rtt_ms")
        require(type(created_tick) is int and created_tick >= 0, "invalid heartbeat created_tick")
        self.run_id = run_id
        self.generation = generation
        self._token = token
        self.expiry_ms = expiry_ms
        self.max_ack_rtt_ms = max_ack_rtt_ms
        self.created_tick = created_tick
        self.next_seq = 1
        self.last_ack_seq = 0
        self.last_issued_tick = None
        self.deadline_tick = created_tick + expiry_ms
        self.pending = None
        self.stopped = False
        self.stop_reason = None
        self.rejected_count = 0

    def check_expired(self, now):
        require(type(now) is int and now >= self.created_tick, "non-monotonic heartbeat clock")
        if self.stopped:
            return True
        if now >= self.deadline_tick:
            self.stopped = True
            self.pending = None
            self.stop_reason = "external control heartbeat expired"
            return True
        return False

    def stop(self, reason, now):
        require(type(now) is int and now >= self.created_tick, "non-monotonic heartbeat clock")
        if not self.stopped:
            self.stopped = True
            self.pending = None
            self.stop_reason = reason

    def issue_challenge(self, now, nonce):
        require(type(now) is int and now >= self.created_tick, "non-monotonic heartbeat clock")
        if self.check_expired(now):
            raise ValueError(self.stop_reason)
        require(type(nonce) is str and NONCE_RE.fullmatch(nonce) is not None, "invalid challenge nonce")
        require(self.next_seq <= EXTERNAL_LEASE_MAX_SEQ, "heartbeat sequence limit exceeded")
        if self.last_issued_tick is not None:
            require(now > self.last_issued_tick, "non-increasing challenge tick")
        seq = self.next_seq
        self.next_seq += 1
        self.pending = {
            "schema": CONTROL_HEARTBEAT_SCHEMA,
            "kind": "challenge",
            "run_id": self.run_id,
            "generation": self.generation,
            "seq": seq,
            "nonce": nonce,
            "issued_tick": now,
        }
        return dict(self.pending)

    def accept_ack(self, raw_line, now):
        require(type(now) is int and now >= self.created_tick, "non-monotonic heartbeat clock")
        if self.check_expired(now):
            self.rejected_count += 1
            raise ValueError(self.stop_reason)
        if self.pending is None:
            self.rejected_count += 1
            raise ValueError("unsolicited control heartbeat ack")
        if type(raw_line) is str:
            raw_bytes = raw_line.encode("utf-8")
        elif type(raw_line) is bytes:
            raw_bytes = raw_line
        else:
            self.rejected_count += 1
            raise ValueError("invalid control heartbeat ack payload")
        if not (0 < len(raw_bytes) <= CONTROL_HEARTBEAT_MAX_LINE_BYTES):
            self.rejected_count += 1
            raise ValueError("control heartbeat ack size out of bounds")
        try:
            frame = _strict_parse_json(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError) as error:
            self.rejected_count += 1
            raise ValueError(f"malformed control heartbeat ack: {error}") from error
        if type(frame) is not dict:
            self.rejected_count += 1
            raise ValueError("malformed control heartbeat ack")
        expected = self.pending
        if (frame.get("schema") != CONTROL_HEARTBEAT_SCHEMA or
                frame.get("kind") != "ack" or
                frame.get("run_id") != self.run_id or
                frame.get("generation") != self.generation or
                frame.get("seq") != expected["seq"] or
                frame.get("nonce") != expected["nonce"] or
                frame.get("echo_issued_tick") != expected["issued_tick"]):
            self.rejected_count += 1
            raise ValueError("stale, replayed, or foreign control heartbeat ack")
        issued = expected["issued_tick"]
        rtt = now - issued
        if rtt < 0 or rtt > self.max_ack_rtt_ms or rtt >= self.expiry_ms:
            self.rejected_count += 1
            raise ValueError("delayed control heartbeat ack rejected")
        self.pending = None
        self.last_ack_seq = expected["seq"]
        self.last_issued_tick = issued
        self.deadline_tick = issued + self.expiry_ms
        return {
            "schema": EXTERNAL_LEASE_SCHEMA,
            "kind": "renew",
            "run_id": self.run_id,
            "generation": self.generation,
            "token": self._token,
            "seq": expected["seq"],
            "issued_tick": issued,
        }
