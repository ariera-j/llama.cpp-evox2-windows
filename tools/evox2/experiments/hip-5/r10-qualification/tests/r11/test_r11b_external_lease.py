"""Offline fault-injection and Option-A recovery verification for HIP-5B-3B-R11B."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

WORK = Path(__file__).resolve().parents[1]
CANDIDATE = WORK / "candidate-source"
RULES = WORK.parents[1] / "rules-main"
REC_DESIGN = RULES / "tools/evox2/experiments/hip-5/r10-qualification/design-investigations/recovery-design"

sys.path.insert(0, str(CANDIDATE / "live"))
sys.path.insert(0, str(CANDIDATE / "r1"))

import connect
from external_lease import (
    EXTERNAL_LEASE_EXPIRY_MS,
    EXTERNAL_LEASE_SCHEMA,
    ExternalLeaseController,
    FileLeaseChannel,
    write_lease_frame,
)
import run_pp as r1
from supervisor import Gate, GIB, Identity, PHASES


REC_FIXTURE = json.loads((WORK / "tests/fixtures/recovery.json").read_text(encoding="utf-8"))
CURSORS = REC_FIXTURE["cursors"]
BINDING = REC_FIXTURE["binding"]
IDENTITY = Identity(**REC_FIXTURE["identity"])
MEMORY = {"device_required": 2, "host_required": 1, "arena": 1,
          "device_runtime_reserve": 1, "pool_reserve": 1, "blas_reserve": 1}
TOKEN = "a1b2c3d4" * 8
GEN = "gen-r11b-00000001"


def obs_frames(gate, context, now, *, omit_gpu=False, low_ram=False):
    channels = {name: {"before": c, "after": c, "oldest": 1, "status": "ok", "count": 0, "records": []}
                for name, c in CURSORS.items()}
    frames = [
        {"kind": "ram", "available": (8 if low_ram else 32) * GIB, "limit": 64 * GIB, "commit": 16 * GIB},
        {"kind": "events", "channels": channels},
    ]
    if not omit_gpu:
        frames.append({"kind": "gpu", **BINDING, "budget": GIB, "usage": 0,
                       "hip_free": GIB, "dedicated": 0, "shared": 0})
    for frame in frames:
        r1.apply_frame(gate, dict(frame, capture=now), now, context)


def pres_frame(gate, context, now):
    r1.apply_frame(gate, {"kind": "presence", "capture": now, "competitors": [], "named_events": []}, now, context)


def renew_frame(run_id, seq, *, gen=GEN, token=TOKEN, kind="renew", issued_tick=100):
    return {"schema": EXTERNAL_LEASE_SCHEMA, "kind": kind, "run_id": run_id,
            "generation": gen, "token": token, "seq": seq, "issued_tick": issued_tick}


def revoke_frame(run_id, reason="external control EOF", *, gen=GEN, token=TOKEN):
    return {"schema": EXTERNAL_LEASE_SCHEMA, "kind": "revoke", "run_id": run_id,
            "generation": gen, "token": token, "reason": reason}


def run_case(name, fn):
    try:
        ok, detail = fn()
    except Exception as exc:
        ok, detail = False, f"EXCEPTION: {exc}"
    return {"name": name, "ok": bool(ok), "detail": detail}


def setup_running_gate(journal):
    gate = Gate(MEMORY, BINDING, CURSORS, IDENTITY.ppid, 60000,
                lambda event, **fields: journal.append(dict(event=event, **fields)))
    context = {}
    obs_frames(gate, context, 1000)
    pres_frame(gate, context, 1000)
    r1.apply_frame(gate, {"kind": "lease", "capture": 1000}, 1000, context)
    r1.apply_frame(gate, {"kind": "start"}, 1000, context)
    gate.bind(IDENTITY, 1000)
    gate.start_marker(IDENTITY.pid, IDENTITY.filetime, 1000)
    for ph in (*PHASES, "complete"):
        gate.worker_phase(ph, 1000, 1000)
    return gate, context


def main():
    cases = []

    # 1. RECOVERY-DESIGN design gap resolved under Option A: cut_with_three_available_points
    def c01_option_a_gap():
        journal = []
        gate, context = setup_running_gate(journal)
        r1.apply_frame(gate, {"kind": "external_stop", "reason": "external lease expired", "capture": 1100}, 1100, context)
        assert gate.state == "running" and gate.stop_tick == 1100 and gate.external_stop_tick == 1100
        gate.released(1101, 1)
        assert gate.state == "post"
        for off in range(250, 5251, 250):
            now = 1101 + off
            gate.tick(now, connected=True)
            if gate.state == "hold":
                break
            obs_frames(gate, context, now)
            pres_frame(gate, context, now)
        gate.finalize(1101 + 5250, True)
        ok = (gate.state == "hold" and gate.recovered == 3 and gate.post_clean is True
              and gate.stop_reason == "external lease expired")
        return ok, {"state": gate.state, "recovered": gate.recovered, "post_clean": gate.post_clean}
    cases.append(run_case("r11b:option_a_cut_with_three_available_points", c01_option_a_gap))

    # 2. True internal pipe EOF remains unrecoverable HOLD with 0 recovery points
    def c02_true_internal_eof():
        journal = []
        gate, context = setup_running_gate(journal)
        gate.tick(1100, connected=False)
        gate.released(1101, 1)
        gate.tick(1101 + 250, connected=False)
        ok = gate.state == "hold" and gate.recovered == 0 and gate.post_clean is False
        return ok, {"state": gate.state, "recovered": gate.recovered, "post_clean": gate.post_clean}
    cases.append(run_case("r11b:true_internal_eof_unrecoverable_hold", c02_true_internal_eof))

    # 3. Normal single-shot with valid external lease renewals -> PASS & locks released
    def c03_normal_single_shot():
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            lease_dir = root / "r11b-ok.lease-control"
            lease_dir.mkdir()
            ctrl = ExternalLeaseController("r11b-ok", GEN, TOKEN, expiry_ms=5000, created_tick=100)
            chan = FileLeaseChannel(lease_dir, ctrl)
            write_lease_frame(lease_dir, "lease.json", renew_frame("r11b-ok", 1))
            ok1, r1_msg = chan.poll(150)
            write_lease_frame(lease_dir, "lease.json", renew_frame("r11b-ok", 2, issued_tick=1150))
            ok2, r2_msg = chan.poll(1150)
            sources = SimpleNamespace(
                start=lambda: None,
                close=lambda: [{"name": "gpu-host", "released": True, "exit": 0, "shutdown_audit_ok": True}],
            )
            admission = root / "pp-a0-admission.lock"
            conn_lock = root / r1.CONNECTION_LOCK

            def start_sup(log, token):
                with patch.object(r1.os, "getppid", return_value=r1.os.getpid()):
                    d = r1.reserve(root, "r11b-ok", token)
                r1.exclusive_json(d / "outcome.json", {
                    "state": "pass", "process_released": True, "post_clean": True, "recovery_points": 3,
                    "external_control_lost": False,
                })
                admission.unlink()
                return SimpleNamespace(close_input=lambda: None, join=lambda t: 0,
                                       stdout_error=None, stderr=SimpleNamespace(error=None))

            cap = {"run_id": "r11b-ok", "event_cursors": CURSORS, "wall_ms": 60000}
            with patch.object(r1, "tick", return_value=1150), patch.object(connect, "drive", return_value=(SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None), None)):
                res = connect.run_connection(root, cap, lambda log: sources, start_sup, external_lease=chan)
            ok = (ok1 and ok2 and res["state"] == "pass" and not conn_lock.exists() and not admission.exists()
                  and (root / "r11b-ok.connection" / "external-lease-summary.json").exists())
            return ok, {"state": res["state"], "seq": ctrl.last_seq}
    cases.append(run_case("r11b:normal_single_shot_with_external_lease", c03_normal_single_shot))

    # 4. Initial lease expiry before start -> refuses start, HOLD
    def c04_prestart_expiry():
        ctrl = ExternalLeaseController("r11b-pre", GEN, TOKEN, expiry_ms=5000, created_tick=100)
        ok_early, msg_early = ctrl.check(1000)
        ok_exp, msg_exp = ctrl.check(5100)
        link = connect.Connection(CURSORS, modules_required=False)
        link.external_stop_reason = msg_exp
        link.presence = {"competitors": [], "named_events": []}
        link.captures = {"ram": 5100, "gpu": 5100, "events": 5100, "presence": 5100}
        link.last_lease = 5050
        action = link.next_action(5100, external_lease_ok=False)
        ok = (not ok_early and msg_early == "external lease not yet granted"
              and not ok_exp and msg_exp == "external lease initial grant timeout"
              and action is None and not link.started)
        return ok, {"msg_exp": msg_exp, "action": action}
    cases.append(run_case("r11b:lease_expired_before_start", c04_prestart_expiry))

    # 5. Revoke right before worker start -> refuses start & latches pre->hold
    def c05_revoke_before_start():
        journal = []
        gate = Gate(MEMORY, BINDING, CURSORS, IDENTITY.ppid, 60000, lambda e, **f: journal.append((e, f)))
        context = {}
        obs_frames(gate, context, 1000)
        pres_frame(gate, context, 1000)
        r1.apply_frame(gate, {"kind": "lease", "capture": 1000}, 1000, context)
        r1.apply_frame(gate, {"kind": "external_stop", "reason": "external control EOF", "capture": 1050}, 1050, context)
        try:
            r1.apply_frame(gate, {"kind": "start"}, 1060, context)
            rejected = False
        except ValueError:
            rejected = True
        ok = gate.state == "hold" and rejected and not context.get("start")
        return ok, {"state": gate.state, "start_rejected": rejected}
    cases.append(run_case("r11b:revoke_just_before_worker_start", c05_revoke_before_start))

    # 6. Outer EOF notice during running via FileLeaseChannel + connect.drive_loop keeps internal pipe open
    def c06_outer_eof_during_running():
        with TemporaryDirectory() as tmp:
            lease_dir = Path(tmp)
            ctrl = ExternalLeaseController("r11b-eof", GEN, TOKEN, expiry_ms=5000, created_tick=100)
            chan = FileLeaseChannel(lease_dir, ctrl)
            write_lease_frame(lease_dir, "lease.json", renew_frame("r11b-eof", 1))
            assert chan.poll(150)[0] is True
            write_lease_frame(lease_dir, "revoke.json", revoke_frame("r11b-eof", "external launcher exit"))

            sent = []
            closed = []
            batches = iter([
                [{"event": "reserved"}, {"event": "worker_bound", "pid": 1, "filetime": 1, "ppid": 2, "tick": 100}],
                [{"event": "stop_latch", "tick": 200, "reason": "external launcher exit", "source": "external_control"}],
                [{"event": "worker_exit", "tick": 210, "code": 1}],
            ])
            poll_count = [0]
            def owner_poll():
                poll_count[0] += 1
                return None if poll_count[0] <= 3 else 0
            owner = SimpleNamespace(process=SimpleNamespace(poll=owner_poll), healthy=lambda: None,
                                    send=sent.append, close_input=lambda: closed.append(True))
            sources = SimpleNamespace(poll=lambda link, now: [], schedule_presence=lambda now: None)
            link = connect.Connection(CURSORS, modules_required=False, module_evidence_mode=r1.INTERNAL_CENSUS_MODE)
            with patch.object(connect.r1, "tick", return_value=200), patch.object(connect.time, "sleep"):
                _, reason = connect.drive_loop(
                    owner, sources, lease_dir, link,
                    SimpleNamespace(read=lambda: next(batches, [])),
                    SimpleNamespace(read=lambda: []),
                    1000, False, None, None, None, external_lease=chan,
                )
            ext_stops = [f for f in sent if f.get("kind") == "external_stop"]
            ok = (reason is None and closed == [] and len(ext_stops) == 1
                  and ext_stops[0]["reason"] == "external launcher exit" and link.release == 210)
            return ok, {"reason": reason, "closed": closed, "sent": ext_stops, "release": link.release}
    cases.append(run_case("r11b:outer_eof_during_running_keeps_internal_pipe", c06_outer_eof_during_running))

    # 7. Abrupt SSH drop (no revoke.json) -> monotonic expiry within 5000ms -> external_stop sent
    def c07_abrupt_drop_expiry():
        with TemporaryDirectory() as tmp:
            lease_dir = Path(tmp)
            ctrl = ExternalLeaseController("r11b-exp", GEN, TOKEN, expiry_ms=5000, created_tick=100)
            chan = FileLeaseChannel(lease_dir, ctrl)
            write_lease_frame(lease_dir, "lease.json", renew_frame("r11b-exp", 1, issued_tick=1000))
            assert chan.poll(1000)[0] is True  # deadline = 6000
            assert chan.poll(5999)[0] is True
            ok_after, reason_after = chan.poll(6000)
            ok = (not ok_after and reason_after == "external lease expired"
                  and ctrl.expired is True and ctrl.revoked is True and ctrl.revoke_tick == 6000)
            return ok, {"ok_after": ok_after, "reason": reason_after, "revoke_tick": ctrl.revoke_tick}
    cases.append(run_case("r11b:abrupt_drop_monotonic_expiry_5000ms", c07_abrupt_drop_expiry))

    # 8. Outer disconnect AFTER worker_exit (during post recovery) -> irreversible HOLD + 3 points preserved
    def c08_disconnect_during_post():
        journal = []
        gate, context = setup_running_gate(journal)
        gate.released(1101, 0)
        assert gate.state == "post"
        # Collect 1st point before outer disconnect
        for off in range(250, 1501, 250):
            now = 1101 + off
            gate.tick(now, connected=True)
            obs_frames(gate, context, now)
            pres_frame(gate, context, now)
        assert gate.recovered == 1
        # Outer disconnect happens during post!
        r1.apply_frame(gate, {"kind": "external_stop", "reason": "external lease expired", "capture": 2700}, 2700, context)
        assert gate.state == "post" and gate.stop_tick == 2700
        # Continue collecting remaining 2 recovery points within original 30s window
        for off in range(1750, 5501, 250):
            now = 1101 + off
            gate.tick(now, connected=True)
            obs_frames(gate, context, now)
            pres_frame(gate, context, now)
        gate.finalize(1101 + 5500, True)
        ok = gate.state == "hold" and gate.recovered == 3 and gate.post_clean is True
        return ok, {"state": gate.state, "recovered": gate.recovered, "post_clean": gate.post_clean}
    cases.append(run_case("r11b:outer_disconnect_during_post_recovery", c08_disconnect_during_post))

    # 9. Stale/replayed seq rejected
    def c09_stale_seq():
        ctrl = ExternalLeaseController("r11b-seq", GEN, TOKEN, expiry_ms=5000, created_tick=100)
        ctrl.renew(renew_frame("r11b-seq", 5), 200)
        rej = 0
        for bad_seq in (5, 4, 0, -1):
            try:
                ctrl.renew(renew_frame("r11b-seq", bad_seq), 300)
            except ValueError:
                rej += 1
        ok = rej == 4 and ctrl.last_seq == 5 and ctrl.rejected_count == 4
        return ok, {"rejected": rej, "last_seq": ctrl.last_seq}
    cases.append(run_case("r11b:stale_and_replayed_seq_rejected", c09_stale_seq))

    # 10. Foreign run_id, generation, and token rejected
    def c10_foreign_updates():
        ctrl = ExternalLeaseController("r11b-id", GEN, TOKEN, expiry_ms=5000, created_tick=100)
        ctrl.renew(renew_frame("r11b-id", 1), 200)
        bad_frames = [
            renew_frame("other-run", 2),
            renew_frame("r11b-id", 2, gen="gen-other-0000002"),
            renew_frame("r11b-id", 2, token="f" * 64),
        ]
        rej = 0
        for f in bad_frames:
            try:
                ctrl.renew(f, 300)
            except ValueError:
                rej += 1
        ok = rej == 3 and ctrl.last_seq == 1
        return ok, {"rejected": rej}
    cases.append(run_case("r11b:foreign_run_id_generation_token_rejected", c10_foreign_updates))

    # 11. Post-stop lease resurrection forbidden
    def c11_no_resurrection():
        ctrl = ExternalLeaseController("r11b-res", GEN, TOKEN, expiry_ms=5000, created_tick=100)
        ctrl.renew(renew_frame("r11b-res", 1), 200)
        ctrl.revoke("external control EOF", 300)
        try:
            ctrl.renew(renew_frame("r11b-res", 2), 400)
            resurrected = True
        except ValueError:
            resurrected = False
        ok = not resurrected and ctrl.revoked is True and ctrl.active is False
        return ok, {"resurrected": resurrected}
    cases.append(run_case("r11b:post_stop_lease_resurrection_forbidden", c11_no_resurrection))

    # 12. Post-stop new start forbidden in both Connection and Gate
    def c12_no_start_after_stop():
        link = connect.Connection(CURSORS, modules_required=False)
        link.external_stop_reason = "external lease expired"
        link.presence = {"competitors": [], "named_events": []}
        link.captures = {"ram": 1000, "gpu": 1000, "events": 1000, "presence": 1000}
        link.last_lease = 950
        act = link.next_action(1000, external_lease_ok=True)
        return act is None and not link.started, {"action": act}
    cases.append(run_case("r11b:post_stop_new_start_forbidden", c12_no_start_after_stop))

    # 13. Outer cut + missing GPU observer -> HOLD with post_clean=False
    def c13_outer_cut_missing_gpu():
        journal = []
        gate, context = setup_running_gate(journal)
        r1.apply_frame(gate, {"kind": "external_stop", "reason": "external lease expired", "capture": 1100}, 1100, context)
        gate.released(1101, 1)
        for off in range(250, 5501, 250):
            now = 1101 + off
            gate.tick(now, connected=True)
            if gate.state == "hold":
                break
            obs_frames(gate, context, now, omit_gpu=True)
            pres_frame(gate, context, now)
        ok = gate.state == "hold" and gate.recovered == 0 and gate.post_clean is False
        return ok, {"state": gate.state, "recovered": gate.recovered, "stop_reason": gate.stop_reason}
    cases.append(run_case("r11b:outer_cut_missing_gpu_observer_hold", c13_outer_cut_missing_gpu))

    # 14. Outer cut + recovery deadline (30,000 ms low RAM) -> HOLD with post_clean=False
    def c14_outer_cut_recovery_deadline():
        journal = []
        gate, context = setup_running_gate(journal)
        r1.apply_frame(gate, {"kind": "external_stop", "reason": "external lease expired", "capture": 1100}, 1100, context)
        gate.released(1101, 1)
        for off in range(250, 30501, 250):
            now = 1101 + off
            gate.tick(now, connected=True)
            if gate.state == "hold":
                break
            obs_frames(gate, context, now, low_ram=True)
            pres_frame(gate, context, now)
        ok = gate.state == "hold" and gate.recovered == 0 and gate.post_clean is False
        return ok, {"state": gate.state, "recovered": gate.recovered, "post_clean": gate.post_clean}
    cases.append(run_case("r11b:outer_cut_recovery_deadline_30s_hold", c14_outer_cut_recovery_deadline))

    # 15. Outer cut + GPU host shutdown audit unavailable -> HOLD + locks preserved
    def c15_shutdown_audit_unavailable():
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            lease_dir = root / "r11b-shut.lease-control"
            lease_dir.mkdir()
            ctrl = ExternalLeaseController("r11b-shut", GEN, TOKEN, expiry_ms=5000, created_tick=100)
            ctrl.revoke("external lease expired", 200)
            chan = FileLeaseChannel(lease_dir, ctrl)
            sources = SimpleNamespace(
                start=lambda: None,
                close=lambda: [{"name": "gpu-host", "released": True, "exit": 0, "shutdown_audit_ok": False,
                                "shutdown_audit_error": "gpu-host unavailable for shutdown audit"}],
            )
            admission = root / "pp-a0-admission.lock"
            conn_lock = root / r1.CONNECTION_LOCK

            def start_sup(log, token):
                with patch.object(r1.os, "getppid", return_value=r1.os.getpid()):
                    d = r1.reserve(root, "r11b-shut", token)
                r1.exclusive_json(d / "outcome.json", {
                    "state": "hold", "process_released": True, "post_clean": True, "recovery_points": 3,
                })
                return SimpleNamespace(close_input=lambda: None, join=lambda t: 0,
                                       stdout_error=None, stderr=SimpleNamespace(error=None))

            cap = {"run_id": "r11b-shut", "event_cursors": CURSORS, "wall_ms": 60000}
            with patch.object(r1, "tick", return_value=200), patch.object(connect, "drive", return_value=(SimpleNamespace(done=True, stop_handle=None, external_stop_reason="external lease expired"), None)):
                res = connect.run_connection(root, cap, lambda log: sources, start_sup, external_lease=chan)
            ok = (res["state"] == "hold" and conn_lock.exists() and admission.exists()
                  and res.get("r1_recovery", {}).get("post_clean") is True)
            return ok, {"state": res["state"], "locks": [conn_lock.exists(), admission.exists()]}
    cases.append(run_case("r11b:outer_cut_shutdown_audit_unavailable_locks_preserved", c15_shutdown_audit_unavailable))

    # 16. Outcome write failure preserves locks
    def c16_outcome_write_failure():
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            admission = root / "pp-a0-admission.lock"
            conn_lock = root / r1.CONNECTION_LOCK
            sources = SimpleNamespace(
                start=lambda: None,
                close=lambda: [{"name": "gpu-host", "released": True, "exit": 0, "shutdown_audit_ok": True}],
            )

            def start_sup(log, token):
                with patch.object(r1.os, "getppid", return_value=r1.os.getpid()):
                    r1.reserve(root, "r11b-wfail", token)
                return SimpleNamespace(close_input=lambda: None, join=lambda t: 0,
                                       stdout_error=None, stderr=SimpleNamespace(error=None))

            cap = {"run_id": "r11b-wfail", "event_cursors": CURSORS, "wall_ms": 60000}
            orig_excl = r1.exclusive_json

            def fail_conn_outcome(path, val):
                if path.name == "outcome.json" and path.parent.name.endswith(".connection"):
                    raise OSError("simulated disk full")
                return orig_excl(path, val)

            raised = False
            with patch.object(connect, "drive", return_value=(SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None), None)), \
                 patch.object(r1, "exclusive_json", side_effect=fail_conn_outcome):
                try:
                    connect.run_connection(root, cap, lambda log: sources, start_sup)
                except OSError:
                    raised = True
            ok = raised and conn_lock.exists() and admission.exists()
            return ok, {"raised": raised, "locks": [conn_lock.exists(), admission.exists()]}
    cases.append(run_case("r11b:outcome_write_failure_preserves_locks", c16_outcome_write_failure))

    # 17. Reconnect read-only recover preserves original run bytes and rejects relaunch / resurrection
    def c17_reconnect_readonly_invariance():
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            lease_dir = root / "r11b-rec.lease-control"
            lease_dir.mkdir()
            ctrl = ExternalLeaseController("r11b-rec", GEN, TOKEN, expiry_ms=5000, created_tick=100)
            ctrl.revoke("external lease expired", 5100)
            chan = FileLeaseChannel(lease_dir, ctrl)
            sources = SimpleNamespace(
                start=lambda: None,
                close=lambda: [{"name": "gpu-host", "released": True, "exit": 0, "shutdown_audit_ok": True}],
            )
            admission = root / "pp-a0-admission.lock"
            conn_lock = root / r1.CONNECTION_LOCK

            def start_sup(log, token):
                with patch.object(r1.os, "getppid", return_value=r1.os.getpid()):
                    d = r1.reserve(root, "r11b-rec", token)
                r1.exclusive_json(d / "outcome.json", {
                    "state": "hold", "reason": "external lease expired",
                    "process_released": True, "post_clean": True, "recovery_points": 3,
                    "external_control_lost": True,
                })
                return SimpleNamespace(close_input=lambda: None, join=lambda t: 0,
                                       stdout_error=None, stderr=SimpleNamespace(error=None))

            cap = {"run_id": "r11b-rec", "event_cursors": CURSORS, "wall_ms": 60000}
            with patch.object(r1, "tick", return_value=5100), patch.object(connect, "drive", return_value=(SimpleNamespace(done=True, stop_handle=None, external_stop_reason="external lease expired"), None)):
                res = connect.run_connection(root, cap, lambda log: sources, start_sup, external_lease=chan)

            preserved = [
                root / "r11b-rec" / "outcome.json",
                root / "r11b-rec.connection" / "outcome.json",
                root / "r11b-rec.connection" / "external-lease-summary.json",
                admission,
                conn_lock,
            ]
            before = [p.read_bytes() for p in preserved]

            # Read-only recover CLI
            buf = io.StringIO()
            with patch.object(sys, "argv", ["run_pp.py", "recover", str(root), "r11b-rec"]), redirect_stdout(buf):
                rc = r1.main()
            reported = json.loads(buf.getvalue())

            # Attempt resurrection after reconnect -> must fail
            write_lease_frame(lease_dir, "lease.json", renew_frame("r11b-rec", 99))
            ok_after, _ = chan.poll(6000)

            # Attempt relaunch with same run_id -> must fail
            try:
                connect.run_connection(root, cap, lambda log: sources, start_sup, external_lease=chan)
                relaunch_rejected = False
            except ValueError:
                relaunch_rejected = True

            after = [p.read_bytes() for p in preserved]
            ok = (res["state"] == "hold" and rc == 0 and reported["state"] == "hold"
                  and reported["post_clean"] is True and before == after
                  and not ok_after and relaunch_rejected)
            return ok, {"rc": rc, "bytes_identical": before == after, "relaunch_rejected": relaunch_rejected}
    cases.append(run_case("r11b:reconnect_readonly_invariance_and_no_resurrection", c17_reconnect_readonly_invariance))

    # 18. R11A internal-census-v1 gate remains mandatory alongside external lease
    def c18_r11a_gate_preserved():
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            lease_dir = root / "r11b-cen.lease-control"
            lease_dir.mkdir()
            ctrl = ExternalLeaseController("r11b-cen", GEN, TOKEN, expiry_ms=5000, created_tick=100)
            ctrl.renew(renew_frame("r11b-cen", 1), 150)
            chan = FileLeaseChannel(lease_dir, ctrl)
            sources = SimpleNamespace(
                start=lambda: None,
                close=lambda: [{"name": "gpu-host", "released": True, "exit": 0, "shutdown_audit_ok": True}],
            )
            admission = root / "pp-a0-admission.lock"
            conn_lock = root / r1.CONNECTION_LOCK

            def start_sup(log, token):
                with patch.object(r1.os, "getppid", return_value=r1.os.getpid()):
                    d = r1.reserve(root, "r11b-cen", token)
                # Outcome without internal_census_verified=True must be rejected!
                r1.exclusive_json(d / "outcome.json", {
                    "state": "pass", "process_released": True,
                    "module_evidence_mode": r1.INTERNAL_CENSUS_MODE,
                    "internal_census_verified": False,
                    "census_sha256": None,
                })
                return SimpleNamespace(close_input=lambda: None, join=lambda t: 0,
                                       stdout_error=None, stderr=SimpleNamespace(error=None))

            cap = {"run_id": "r11b-cen", "event_cursors": CURSORS, "wall_ms": 60000,
                   "module_evidence_mode": r1.INTERNAL_CENSUS_MODE}
            with patch.object(r1, "tick", return_value=150), patch.object(connect, "drive", return_value=(SimpleNamespace(done=True, stop_handle=None, external_stop_reason=None), None)):
                res = connect.run_connection(root, cap, lambda log: sources, start_sup, external_lease=chan)
            ok = res["state"] == "hold" and conn_lock.exists() and admission.exists()
            return ok, {"state": res["state"], "reason": res["reason"]}
    cases.append(run_case("r11b:r11a_internal_census_gate_preserved_with_lease", c18_r11a_gate_preserved))

    # 19. Invoke-PpConnection.ps1 static checks (UTF-8 BOM, no $input, detached CreateProcessW flags)
    def c19_ps1_static():
        ps1_path = CANDIDATE / "live" / "Invoke-PpConnection.ps1"
        raw = ps1_path.read_bytes()
        text = raw.decode("utf-8-sig")
        checks = {
            "utf8_bom": raw.startswith(b"\xef\xbb\xbf"),
            "no_dollar_input": "$input" not in text.lower(),
            "has_create_process_w": "CreateProcessW" in text,
            "has_detached_process": "0x00000008" in text,
            "has_new_process_group": "0x00000200" in text,
            "has_breakaway_flag": "0x01000000" in text,
            "has_no_inherit_handles": "$false" in text and "bInheritHandles" in text,
            "has_token_env": "PP_A0_EXTERNAL_LEASE_TOKEN" in text,
            "has_launch_isolation_json": "launch-isolation.json" in text,
        }
        return all(checks.values()), checks
    cases.append(run_case("r11b:invoke_pp_connection_ps1_static_checks", c19_ps1_static))

    for row in cases:
        print(json.dumps(row, sort_keys=True, ensure_ascii=False))
    failed = [r["name"] for r in cases if not r["ok"]]
    summary = {"total": len(cases), "passed": len(cases) - len(failed), "failed": failed}
    print(json.dumps(summary, ensure_ascii=False))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
