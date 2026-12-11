"""Single-run external connection for the unchanged R1 supervisor."""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

STAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STAGE / "r1"))

import run_pp as r1
from supervisor import GAPS, RAM_FLOOR, RECOVERY, fresh, require, uint
from run_limits import MemoryLimit, WorkerStopHandle, windows_parent_metrics, windows_process_metrics
from events import EventAudit
from adapters import (CORE, PMODE_SPAN, bracket, dll_inventory, filetime, gpu, module_evidence, pmode,
                      presence, validate_binding)
from external_lease import EXTERNAL_LEASE_EXPIRY_MS, ExternalLeaseController, FileLeaseChannel
from transport import Child, Tail, close_owned

GPU_POLL_INTERVAL_MS = 1400
PMODE_POLL_INTERVAL_MS = 1400
PMODE_RESPONSE_TIMEOUT_MS = PMODE_SPAN
MAX_PMODE_TASK_LIMIT = 96
PREPARATION_MS = 12000


def required_pmode_task_limit(wall_ms):
    return 1 + math.ceil((wall_ms + RECOVERY + PREPARATION_MS) / PMODE_POLL_INTERVAL_MS)


class Connection:
    def __init__(self, cursors, *, modules_required=True, module_evidence_mode=r1.LEGACY_EXTERNAL_MODE):
        require(module_evidence_mode in (r1.INTERNAL_CENSUS_MODE, r1.LEGACY_EXTERNAL_MODE),
                f"unsupported module_evidence_mode: {module_evidence_mode}")
        if module_evidence_mode == r1.INTERNAL_CENSUS_MODE:
            require(not modules_required, "internal-census-v1 forbids external module observer wait")
        self.events = EventAudit(cursors)
        self.module_evidence_mode = module_evidence_mode
        self.stop_handle = None
        self.done = False
        self.started = False
        self.images = not modules_required
        self.captures = {}
        self.received = {}
        self.presence = None
        self.release = None
        self.identity = None
        self.streak = 0
        self.tail_after = None
        self.retry_after = -1
        self.last_lease = None
        self.external_stop_reason = None
        self.external_stop_sent = False

    def observation(self, frame, now):
        require(not self.done, "connection observation window closed")
        role, capture = frame["kind"], frame["capture"]
        require(fresh(now, capture, GAPS.get(role, GAPS["ram"])) and
                capture > self.captures.get(role, -1), f"invalid {role} capture")
        if role == "events":
            labels = self.events.ingest(frame["channels"])
            require(not any(row["class"] == "safety_hold" for row in labels), "unqualified event")
        if role == "presence":
            self.presence = frame
            for row in frame["competitors"]:
                owned = self.identity
                require(owned and (row["pid"], filetime(row["creation_filetime"])) ==
                        (owned["pid"], owned["filetime"]), "foreign competitor")
        self.captures[role] = capture
        self.received[role] = now

    def status(self, row):
        event = row["event"]
        if event == "stop_latch":
            if row.get("source") == "external_control" or (
                self.external_stop_reason is not None and row["reason"] == self.external_stop_reason
            ):
                self.external_stop_reason = self.external_stop_reason or row["reason"]
                return
            raise ValueError("R1 stop latch: " + row["reason"])
        if event == "worker_bound":
            self.identity = row
        elif event == "worker_exit":
            self.release = row["tick"]
            if self.external_stop_reason is None:
                require(self.images, "worker exited without effective module evidence")
        elif event == "finish_deferred":
            require(self.done and self.release is not None, "unexpected finish deferral")
            self.done = False
            self.retry_after = row["tick"]
            self.streak = row["streak"]
            self.tail_after = row["tick"] if self.streak >= 3 else None
        elif event == "recovery":
            self.streak = row["streak"]
            if self.streak < 3:
                self.tail_after = None
            elif self.tail_after is None:
                self.tail_after = row["tick"]

    def ready(self, now):
        return all(fresh(now, self.captures.get(role), gap) for role, gap in
                   {**GAPS, "presence": GAPS["ram"]}.items())

    def next_action(self, now, healthy=True, *, external_lease_ok=True):
        require(healthy and (self.release is None or now - self.release < RECOVERY),
                "producer stopped or recovery deadline")
        if self.done:
            return None
        if self.started:
            require(self.ready(now), "required producer stale")
        if self.ready(now) and (self.last_lease is None or now - self.last_lease >= 1000):
            self.last_lease = now
            return {"kind": "lease", "capture": now}
        if (not self.started and self.external_stop_reason is None and external_lease_ok and
                self.ready(now) and self.last_lease is not None and
                not self.events.pending and not self.presence["competitors"] and not self.presence["named_events"]):
            self.started = True
            return {"kind": "start"}
        if self.tail_after is not None and self.ready(now) and not self.events.pending:
            last = self.captures
            if (min(last[k] for k in ("gpu", "events", "pmode")) > self.tail_after and
                    last["presence"] > self.retry_after and
                    last["presence"] >= max(last["ram"], self.received["gpu"], self.received["events"],
                                            self.received["pmode"]) and
                    not self.presence["competitors"] and not self.presence["named_events"]):
                self.done = True
                return {"kind": "finish"}
        return None


def load_approved(path, expected):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, f"approval hash mismatch: {path.name}")
    return r1.pp.parse_json(data.decode("utf-8"))


def ps(power, filename, *args):
    return [str(power), "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
            "-File", str(filename), *args]


class WindowsSources:
    def __init__(self, cfg, capsule, log):
        self.cfg, self.log, self.capsule = cfg, log, capsule
        self.children = []
        self.active = {}
        self.due = {}
        self.host_data = self.probe_data = None
        self.last_presence = None
        self.gpu_captures = None
        self.host_admission_capture = None
        self.pmode_capture = None
        self.pmode_state_write = None
        self.pmode_captured_at = None
        self.module_snapshot = None
        self.startup_audit = None
        self.shutdown_audit = None
        self.shutdown_audit_ok = False
        self.shutdown_audit_error = None
        self.pmode_startup_audit = None
        self.pmode_shutdown_audit = None
        self.pmode_shutdown_audit_ok = False
        self.pmode_shutdown_audit_error = None
        self.goal = STAGE / "live"
        self.pdh_source = self.goal / "PpGpuPdh.cs"
        self.pmode_helper = self.goal / "PModeTaskObservation.ps1"
        self.pmode_script = self.goal / "Read-PpPModeObserver.ps1"
        self.gpu_host_script = self.goal / "Read-PpGpuHost.ps1"
        self.presence_script = self.goal / "Observe-PpPresence.ps1"
        self.power = r1.exact_path(cfg["powershell"]["path"])
        validate_binding(capsule["binding"], cfg["hardware"])
        require(cfg.get("pmode_task_option_b_approved") is True, "P-MODE scheduled task Option B approval missing")
        self.pmode_task_limit = cfg.get("pmode_task_limit")
        min_limit = required_pmode_task_limit(capsule["wall_ms"])
        require(type(self.pmode_task_limit) is int and min_limit <= self.pmode_task_limit <= MAX_PMODE_TASK_LIMIT,
                f"invalid or insufficient PModeTaskLimit (need {min_limit}..{MAX_PMODE_TASK_LIMIT})")
        self.runtime = dll_inventory(Path(capsule["executable"]).parent, r1.ROOT / "pp-a0/h3n-expected-runtime.tsv")
        self.mode = r1.module_evidence_mode(capsule)
        cfg_mode = cfg.get("module_evidence_mode", r1.LEGACY_EXTERNAL_MODE)
        require(cfg_mode == self.mode, "connector config and capsule module_evidence_mode mismatch")
        if self.mode == r1.INTERNAL_CENSUS_MODE:
            require(cfg.get("required_modules") is None,
                    "internal-census-v1 forbids legacy required_modules in connector config")
            require("module_closure" in capsule, "internal-census-v1 capsule missing module_closure")
            r1.validate_closure_spec(capsule["module_closure"], self.runtime)
            self.required = set(r1.H3N_ALL)
        else:
            require(cfg.get("legacy_module_observer_explicitly_approved") is True,
                    "legacy external module observer is disabled unless explicitly approved")
            self.required = set(cfg["required_modules"])
            require(CORE <= self.required <= self.runtime.keys(), "approved runtime closure incomplete")
        self.standard = r1.exact_path(cfg["standard"])
        standard_modules = {self.standard / name for name in
                            ("Evox2.Common.psm1", "Evox2.OsStartup.psm1", "Evox2.RuntimeDependencies.psm1")}
        probe_dir = r1.exact_path(cfg["probe"]["path"]).parent
        hip_dll = r1.exact_path(cfg["hardware"]["probe_hip_path"])
        require(hip_dll == probe_dir / "amdhip64_7.dll", "HIP probe DLL must be staged beside probe")
        pinned = {}
        for row in [cfg["powershell"], cfg["probe"], *cfg["source_pins"]]:
            file = r1.exact_path(row["path"])
            require(file not in pinned, "duplicate observer pin")
            r1.pin_check(file, row["bytes"], row["sha256"])
            pinned[file] = row["sha256"]
        probe_dlls = {hip_dll, probe_dir / "amd_comgr.dll", probe_dir / "rocm_kpack.dll"}
        host_scripts = {self.pdh_source, self.pmode_helper, self.pmode_script,
                        self.gpu_host_script, self.presence_script}
        require(standard_modules | probe_dlls | host_scripts <= pinned.keys(),
                "GPU probe and module dependency pins incomplete")
        with (r1.ROOT / "pp-a0/h3n-expected-runtime.tsv").open(newline="", encoding="ascii") as file:
            published = {row["relative_path"]: row["sha256"] for row in csv.DictReader(file, delimiter="\t")
                         if row["category"] == "dll"}
        require(all(pinned[file] == published[file.name] for file in probe_dlls), "read-only probe HIP pin mismatch")
        require(cfg["probe"]["sha256"] == "e7fe46edec68437704e3ef1bc58ed8dec17d88bb1e243045130703420574ca49",
                "read-only B1-2C probe identity differs from qualified binary")
        binding_pin = cfg["boot_qualification"]
        binding_path = r1.exact_path(binding_pin["path"])
        r1.pin_check(binding_path, binding_pin["bytes"], binding_pin["sha256"])
        proof = load_approved(binding_path, binding_pin["sha256"])
        hardware = cfg["hardware"]
        require(proof["binding"] == capsule["binding"] and proof["hardware"] == hardware and
                proof["probe_sha256"] == cfg["probe"]["sha256"] and proof["wddm_physical_adapters"] == 1 and
                proof["wddm_bdf"] == proof["setupapi_bdf"] == proof["hip_bdf"] == hardware["bdf"] and
                proof["read_only_repeated_probe_approved"] is True,
                "current boot GPU qualification missing or mismatched")

    def start(self):
        # Create all persistent observers before arming R1. Failures retain the connection log.
        commands = {
            "presence": ps(self.power, self.presence_script),
            "gpu-host": ps(self.power, self.gpu_host_script, "-PdhSource", str(self.pdh_source)),
            "pmode": ps(self.power, self.pmode_script, "-Standard", str(self.standard),
                        "-PModeTaskLimit", str(self.pmode_task_limit),
                        "-TaskTimeoutMs", str(PMODE_RESPONSE_TIMEOUT_MS)),
        }
        if getattr(self, "mode", r1.LEGACY_EXTERNAL_MODE) != r1.INTERNAL_CENSUS_MODE:
            commands["modules"] = ps(self.power, self.presence_script, "-Modules")
        for role, argv in commands.items():
            child = Child(argv, self.log, role, owned=(role in ("gpu-host", "pmode")))
            self.active[role] = child
            self.children.append(child)
        self.active["presence"].request("configure", events=self.cfg["event_names"])
        self.active["gpu-host"].request("ready")
        self.active["pmode"].request("ready")
        waiting = {"presence", "gpu-host", "pmode"}
        deadline = r1.tick() + 5000
        while r1.tick() < deadline:
            for observer in self.active.values():
                observer.healthy()
            for role in sorted(waiting):
                response = self.active[role].response(r1.tick(), 5000)
                if response:
                    require(response[0]["kind"] == "ready", f"{role} initialization rejected")
                    waiting.remove(role)
                    if role == "gpu-host":
                        startup_audit = response[0].get("startup_audit")
                        require(type(startup_audit) is dict and startup_audit.get("ok") is True,
                                "GPU host startup audit failed")
                        boot = startup_audit.get("boot") or {}
                        require(boot.get("filetime") == self.capsule["binding"]["boot"],
                                "GPU host startup boot identity mismatch")
                        self.startup_audit = startup_audit
                        r1.exclusive_json(self.log / "pdh-init.json", response[0]["pdh_init"])
                        r1.exclusive_json(self.log / "gpu-host-startup-audit.json", startup_audit)
                    elif role == "pmode":
                        startup_audit = response[0].get("startup_audit")
                        require(type(startup_audit) is dict and startup_audit.get("ok") is True,
                                "P-MODE observer startup audit failed")
                        boot = startup_audit.get("boot") or {}
                        direct = startup_audit.get("direct_probe_check") or {}
                        require(boot.get("filetime") == self.capsule["binding"]["boot"],
                                "P-MODE observer startup boot identity mismatch")
                        require(direct.get("checked") is True and direct.get("probe_succeeded") is False and
                                direct.get("open_result") == 5,
                                "P-MODE observer initial direct WMI check unexpected")
                        self.pmode_startup_audit = startup_audit
                        r1.exclusive_json(self.log / "pmode-startup-audit.json", startup_audit)
            if not waiting:
                break
            time.sleep(0.01)
        require(not waiting, "observer initialization timeout")
        self.confirm_host_before_probe()

    def admission_fresh(self, now):
        return (fresh(now, self.host_admission_capture, GAPS["gpu"]) and
                fresh(now, self.pmode_capture, GAPS["pmode"]))

    def confirm_host_before_probe(self, *, checkpoint=None):
        suffix = "admission" if checkpoint is None else "admission-refresh"
        host = self.active["gpu-host"]
        pmode_child = self.active["pmode"]
        host.request("sample")
        pmode_child.request("sample")
        self.due["pmode"] = r1.tick() + PMODE_POLL_INTERVAL_MS
        host_ok = False
        pmode_ok = False
        binding = self.capsule["binding"]
        while not (host_ok and pmode_ok):
            if checkpoint is not None:
                checkpoint()
            now = r1.tick()
            for observer in self.active.values():
                observer.healthy()
            if not host_ok:
                response = host.response(now, 1000)
                if response:
                    row, received = response
                    begin, end = bracket(row, received, 1000)
                    require(row["kind"] == "gpu_host" and row["boot"] == row["boot_end"] == binding["boot"] and
                            row["segment"] == "local" and end - begin <= 1000,
                            "GPU host admission sample differs from current boot or segment")
                    r1.exclusive_json(self.log / f"gpu-host-{suffix}.json", row)
                    self.host_admission_capture = begin
                    host_ok = True
            if not pmode_ok:
                response = pmode_child.response(now, PMODE_RESPONSE_TIMEOUT_MS)
                if response:
                    row, received = response
                    frame = pmode(row, binding, received, previous=self.pmode_capture,
                                  previous_state_write=self.pmode_state_write,
                                  previous_captured_at=self.pmode_captured_at)
                    self.pmode_capture = frame["capture"]
                    self.pmode_state_write = frame["state_write_utc"]
                    self.pmode_captured_at = frame["captured_at"]
                    r1.exclusive_json(self.log / f"pmode-{suffix}.json", row)
                    pmode_ok = True
            if not (host_ok and pmode_ok):
                time.sleep(0.01)
        require(self.admission_fresh(r1.tick()), "GPU host or P-MODE admission sample stale")

    def stop_probe(self):
        child = self.active.get("gpu-probe")
        if child is not None:
            row = close_owned(child, 0)
            del self.active["gpu-probe"]
            r1.exclusive_json(self.log / "probe-stop.json", row)
            require(row["released"], "GPU probe stop did not release the original process")

    def one_shot(self, role, argv, now):
        child = Child(argv, self.log, f"{role}-{now}", oneshot=True, owned=(role == "gpu-probe"))
        self.active[role] = child
        return child

    def once_result(self, role, now, timeout):
        child = self.active[role]
        result = child.response(now, timeout)
        if result is not None:
            if role == "gpu-probe":
                require(child.owner is not None, "GPU probe ownership missing")
                identity = child.owner.identity
                raw = result[0]
                pid = raw.get("pid")
                require(uint(pid) and pid > 0, "invalid GPU probe PID")
                stamp = raw.get("creation_filetime")
                if type(stamp) is str:
                    stamp = filetime(stamp)
                require(uint(stamp) and stamp > 0, "invalid Creation FILETIME")
                require(pid == identity.pid and stamp == identity.filetime,
                        "probe self identity differs from the owned handle")
            release = close_owned(child, 0)
            del self.active[role]
            with (self.log / "probe-exits.jsonl").open("a", encoding="utf-8") as file:
                file.write(json.dumps(release) + "\n")
            require(release["released"] and not release["forced"] and release["exit"] == 0 and
                    not release["output_error"], f"{role}: exit, release or output unconfirmed")
        return result

    def poll(self, link, now):
        for child in self.active.values():
            child.healthy()
        p = self.active["presence"]
        response = p.response(now, 900)
        if response:
            record, received = response
            normalized = presence(record, received)
            self.log_timing(record, received)
            yield normalized
        mode = getattr(self, "mode", r1.LEGACY_EXTERNAL_MODE)
        if mode == r1.INTERNAL_CENSUS_MODE:
            require("modules" not in self.active, "external modules observer forbidden in internal-census-v1 mode")
        else:
            m = self.active["modules"]
            response = m.response(now, 900)
            if response:
                record, received = response
                bracket(record, received, GAPS["ram"])
                if record["kind"] == "missing":
                    require(link.images, "short-lived worker module evidence missing")
                else:
                    evidence = module_evidence(record, link.identity, self.runtime, self.required, received)
                    # validate follows the measured dispatches, including possible late module loads.
                    if evidence and self.module_snapshot is not None and record["capture"] >= self.module_snapshot:
                        yield evidence
            if link.identity and not link.images and not link.release and m.pending is None and now >= self.due.get("modules", 0):
                m.request("sample", pid=link.identity["pid"], filetime=str(link.identity["filetime"]))
                self.due["modules"] = now + 50

        host = self.active["gpu-host"]
        if self.host_data is None:
            response = host.response(now, 1000)
            if response:
                self.host_data = response[0]
        if "gpu-probe" in self.active:
            response = self.once_result("gpu-probe", now, 3000)
            if response:
                raw, received = response
                self.probe_data = {"capture": self.probe_start, "end": received, "raw": raw}
        if self.host_data is not None and self.probe_data is not None:
            frame = gpu(self.probe_data, self.host_data, self.capsule["binding"], self.cfg["hardware"],
                        r1.tick(), previous=self.gpu_captures)
            self.gpu_captures = (self.probe_data["capture"], self.host_data["capture"])
            self.host_data = self.probe_data = None
            yield frame
        if ("gpu-probe" not in self.active and self.probe_data is None and self.host_data is None and
                host.pending is None and self.when_due(link, "gpu", now)):
            self.probe_start = r1.tick()
            high, low = self.cfg["hardware"]["luid"]
            self.one_shot("gpu-probe", [self.cfg["probe"]["path"], str(high), str(low), self.cfg["hardware"]["bdf"]], now)
            host.request("sample")
            self.due["gpu"] = now + GPU_POLL_INTERVAL_MS

        pmode_child = self.active["pmode"]
        if pmode_child.pending is not None:
            response = pmode_child.response(now, PMODE_RESPONSE_TIMEOUT_MS)
            if response:
                record, received = response
                frame = pmode(record, self.capsule["binding"], received,
                              previous=self.pmode_capture,
                              previous_state_write=self.pmode_state_write,
                              previous_captured_at=self.pmode_captured_at)
                self.pmode_capture = frame["capture"]
                self.pmode_state_write = frame["state_write_utc"]
                self.pmode_captured_at = frame["captured_at"]
                yield frame
        if pmode_child.pending is None and self.when_due(link, "pmode", now):
            pmode_child.request("sample")
            self.due["pmode"] = now + PMODE_POLL_INTERVAL_MS

        if "events" in self.active:
            response = self.once_result("events", now, 3000)
            if response:
                frame, _ = response
                require(frame["kind"] == "events", "wrong event frame")
                yield frame
        if "events" not in self.active and self.when_due(link, "events", now):
            cursors = link.events.cursors
            self.one_shot("events", ps(self.power, r1.ROOT / "Read-PpEventDelta.ps1",
                                       "-SystemBefore", str(cursors["System"]),
                                       "-ApplicationBefore", str(cursors["Application"])), now)
            self.due["events"] = now + 1400

    def schedule_presence(self, now):
        p = self.active["presence"]
        if p.pending is None and now >= self.due.get("presence", 0):
            p.request("sample")
            self.due["presence"] = now + 250

    def verify_finish(self):
        require(self.active["presence"].pending is None and self.active["gpu-host"].pending is None and
                self.active["pmode"].pending is None and
                "events" not in self.active and "gpu-probe" not in self.active, "observer tail outstanding")
        for observer in self.active.values():
            observer.healthy()

    def when_due(self, link, role, now):
        if link.tail_after is not None and link.captures.get(role, 0) > link.tail_after:
            return False
        return now >= self.due.get(role, 0)

    def log_timing(self, record, received):
        start, end = record["capture"], record["end"]
        row = {"capture": start, "end": end, "receive": received, "duration_ms": end - start,
               "capture_to_receive_ms": received - start, "delivery_ms": received - end,
               "interval_ms": None if self.last_presence is None else start - self.last_presence}
        self.last_presence = start
        with (self.log / "presence-timing.jsonl").open("a", encoding="utf-8") as file:
            file.write(json.dumps(row) + "\n")

    def shutdown_audited_observer(self, child, label, filename, timeout=2000):
        error_msg = None
        audit_doc = None
        if (child.process.poll() is not None or child.failed.is_set() or
                child.pending is not None or not child.received.empty()):
            return False, f"{label} unavailable for shutdown audit", None
        try:
            child.request("shutdown")
            deadline = r1.tick() + timeout
            while r1.tick() < deadline:
                response = child.response(r1.tick(), timeout, allow_exit=True)
                if response:
                    frame, _ = response
                    require(frame.get("kind") == "closed", f"unexpected {label} shutdown response")
                    audit = frame.get("shutdown_audit")
                    require(type(audit) is dict and audit.get("ok") is True and
                            audit.get("matched_startup") is True,
                            f"{label} shutdown audit rejected")
                    boot = audit.get("boot") or {}
                    require(boot.get("filetime") == self.capsule["binding"]["boot"],
                            f"{label} shutdown boot identity mismatch")
                    audit_doc = audit
                    r1.exclusive_json(self.log / filename, audit)
                    return True, None, audit_doc
                time.sleep(0.01)
            error_msg = f"{label} shutdown audit timeout"
        except (OSError, ValueError, KeyError, TypeError) as error:
            error_msg = str(error)
        return False, error_msg, audit_doc

    def shutdown_gpu_host(self, child, timeout=2000):
        ok, err, audit = self.shutdown_audited_observer(child, "gpu-host", "gpu-host-shutdown-audit.json", timeout)
        self.shutdown_audit_ok = ok
        self.shutdown_audit_error = err
        self.shutdown_audit = audit

    def shutdown_pmode(self, child, timeout=2000):
        ok, err, audit = self.shutdown_audited_observer(child, "pmode", "pmode-shutdown-audit.json", timeout)
        self.pmode_shutdown_audit_ok = ok
        self.pmode_shutdown_audit_error = err
        self.pmode_shutdown_audit = audit

    def close(self):
        rows = []
        for child in [*self.children, *(x for x in self.active.values() if x.oneshot)]:
            try:
                if child.name == "gpu-host":
                    self.shutdown_gpu_host(child)
                elif child.name == "pmode":
                    self.shutdown_pmode(child)
                row = close_owned(child, 1)
                row["qpc_diagnostics"] = child.diagnostic_summary()
                if child.name == "gpu-host":
                    row["shutdown_audit_ok"] = self.shutdown_audit_ok
                    if self.shutdown_audit_error is not None:
                        row["shutdown_audit_error"] = self.shutdown_audit_error
                elif child.name == "pmode":
                    row["shutdown_audit_ok"] = self.pmode_shutdown_audit_ok
                    if self.pmode_shutdown_audit_error is not None:
                        row["shutdown_audit_error"] = self.pmode_shutdown_audit_error
            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                row = {"name": child.name, "pid": child.process.pid, "released": False, "error": str(error)}
                if child.name == "gpu-host":
                    row["shutdown_audit_ok"] = False
                    row["shutdown_audit_error"] = self.shutdown_audit_error or str(error)
                elif child.name == "pmode":
                    row["shutdown_audit_ok"] = False
                    row["shutdown_audit_error"] = self.pmode_shutdown_audit_error or str(error)
            rows.append(row)
        return rows


def drive(owner, sources, run_dir, cursors, *, qualify=False, wall_ms=60000, parent=None,
          module_evidence_mode=r1.LEGACY_EXTERNAL_MODE, external_lease=None):
    modules_required = (not qualify) and (module_evidence_mode != r1.INTERNAL_CENSUS_MODE)
    link = Connection(cursors, modules_required=modules_required, module_evidence_mode=module_evidence_mode)
    journal = Tail(run_dir / "journal.jsonl")
    observations = Tail(run_dir / "observer.raw.jsonl")
    deadline = r1.tick() + PREPARATION_MS + wall_ms + RECOVERY + 5000
    own_memory = MemoryLimit(windows_process_metrics(-1), "connector") if os.name == "nt" else None
    with (run_dir.parent / (run_dir.name + ".process-memory.jsonl")).open("x", encoding="utf-8") as memory_log:
        return drive_loop(owner, sources, run_dir, link, journal, observations, deadline, qualify,
                          own_memory, parent, memory_log, external_lease=external_lease)


def drive_loop(owner, sources, run_dir, link, journal, observations, deadline, qualify, own_memory, parent, memory_log,
               *, external_lease=None):
    reason = None
    reserved_at = None
    startup_checked = False
    preparation_deadline = min(deadline, r1.tick() + PREPARATION_MS)

    def sample_managers():
        owner.healthy()
        for role, guard in (("connector", own_memory), ("launch_powershell", parent)):
            if guard is not None:
                def emit(capture, private, working_set, handles):
                    memory_log.write(json.dumps(dict(role=role, capture=capture, private=private,
                                                     working_set=working_set, handles=handles)) + "\n")
                guard.sample(r1.tick, emit=emit)

    def read_journal():
        nonlocal reserved_at
        for row in journal.read():
            if row["event"] == "reserved":
                reserved_at = row["tick"]
            if row["event"] == "worker_handle" and os.name == "nt":
                require(link.stop_handle is None and link.identity and
                        all(row[key] == link.identity[key] for key in ("pid", "ppid", "filetime")),
                        "worker stop handle identity differs from bound worker")
                link.stop_handle = WorkerStopHandle(owner.process, row, r1.creation_filetime)
            if row["event"] == "worker_phase" and row["phase"] == "validate":
                sources.module_snapshot = row["tick"]
            if not link.done or row["event"] == "finish_deferred":
                link.status(row)

    def read_ram(*, refreshing=False):
        for row in observations.read():
            if row["kind"] != "ram":
                continue
            now = r1.tick()
            previous = link.captures.get("ram", reserved_at)
            link.observation(row, now)
            if refreshing:
                require(fresh(row["capture"], previous, GAPS["ram"]), "missing or stale ram")
                require(row["available"] >= RAM_FLOOR, "RAM floor")
                require(row["limit"] - row["commit"] >= RAM_FLOOR, "commit floor")
        if refreshing:
            require(fresh(r1.tick(), link.captures.get("ram", reserved_at), GAPS["ram"]),
                    "missing or stale ram")

    def refresh_checkpoint():
        now = r1.tick()
        require(now < preparation_deadline, "startup preparation deadline")
        sample_managers()
        read_journal()
        if external_lease is not None:
            ok, failure = external_lease.poll(r1.tick())
            require(ok, failure)
        read_ram(refreshing=True)

    try:
        while owner.process.poll() is None:
            now = r1.tick()
            require(now < deadline, "connection deadline")
            if not startup_checked:
                require(now < preparation_deadline, "startup preparation deadline")
            sample_managers()
            read_journal()
            lease_ok = True
            if external_lease is not None:
                lease_ok, lease_reason = external_lease.poll(now)
                if external_lease.controller.revoked and link.external_stop_reason is None:
                    link.external_stop_reason = lease_reason
                if not startup_checked and link.external_stop_reason is not None:
                    require(False, link.external_stop_reason)
                if reserved_at is not None and link.external_stop_reason is not None and not link.external_stop_sent:
                    if not link.done:
                        owner.send({"kind": "external_stop", "reason": link.external_stop_reason, "capture": now})
                        link.external_stop_sent = True
            if reserved_at is None:
                # Polling sources also schedules probes. Only service the existing children here.
                for child in sources.children:
                    child.healthy()
            if not link.done and reserved_at is not None:
                if not startup_checked:
                    if isinstance(sources, WindowsSources) and not sources.admission_fresh(r1.tick()):
                        sources.confirm_host_before_probe(checkpoint=refresh_checkpoint)
                        refresh_checkpoint()
                        now = r1.tick()
                    startup_checked = True
                read_ram()
                for frame in sources.poll(link, now):
                    role = frame["kind"]
                    if role == "image_evidence":
                        require(link.module_evidence_mode != r1.INTERNAL_CENSUS_MODE,
                                "external image_evidence forbidden in internal-census-v1 mode")
                        require(not qualify and not link.images, "unexpected image evidence")
                        link.images = True
                    else:
                        require(role in ("presence", "gpu", "events", "pmode") or qualify and role == "ram",
                                "external RAM/control injection")
                        if role != "ram":
                            link.observation(frame, r1.tick())
                    owner.send(frame)
                if action := link.next_action(r1.tick(), external_lease_ok=lease_ok):
                    if action["kind"] == "start" and external_lease is not None:
                        now = r1.tick()
                        lease_ok, lease_reason = external_lease.poll(now)
                        if not lease_ok:
                            link.external_stop_reason = lease_reason
                            owner.send({"kind": "external_stop", "reason": lease_reason, "capture": now})
                            link.external_stop_sent = True
                            continue
                    if action["kind"] == "finish":
                        sources.verify_finish()
                    owner.send(action)
                if not link.done:
                    sources.schedule_presence(r1.tick())
            if link.done:
                # Keep stdin open through the R1 audit. Producers have no route into the closed window.
                for child in getattr(sources, "children", ()):
                    if child.failed.is_set() or child.process.poll() is not None:
                        require((run_dir / "outcome.json").exists(), "producer exited before R1 outcome")
                    else:
                        child.healthy()
            time.sleep(0.01)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        reason = str(error)
        if owner.process.poll() is None:
            try:
                owner.send({"kind": "monitor_stop", "source": "connection", "error": reason})
            except (OSError, ValueError):
                pass
        owner.close_input()
        if isinstance(sources, WindowsSources):
            try:
                sources.stop_probe()
            except (OSError, ValueError, subprocess.TimeoutExpired) as stop_error:
                reason = f"{reason}; probe stop: {stop_error}"
    return link, reason


class ConnectionLock:
    def __init__(self, root, run_id):
        self.path = root / r1.CONNECTION_LOCK
        self.record = {"run_id": run_id, "pid": os.getpid(), "token": uuid.uuid4().hex,
                       "created_utc_ns": time.time_ns(), **r1.current_process_birth()}
        r1.exclusive_json(self.path, self.record)
        status = self.path.stat(follow_symlinks=False)
        self.identity = status.st_dev, status.st_ino

    @property
    def token(self):
        return self.record["token"]

    def verify(self):
        r1.check_no_reparse(self.path)
        status = self.path.stat(follow_symlinks=False)
        require((status.st_dev, status.st_ino) == self.identity and r1.pp.read_json(self.path) == self.record,
                "connection lock ownership unconfirmed")

    def release(self):
        self.verify()
        self.path.unlink()


def verify_admission_lock(path, run_id, token):
    r1.check_no_reparse(path)
    status = path.stat(follow_symlinks=False)
    record = r1.pp.read_json(path)
    require(type(record) is dict and record.get("run_id") == run_id and
            record.get("connection_token") == token and
            record.get("owner_mode") == "connector_deferred",
            "R1 admission lock ownership unconfirmed")
    return (status.st_dev, status.st_ino), record


def release_admission_lock(path, expected_identity, expected_record):
    r1.check_no_reparse(path)
    status = path.stat(follow_symlinks=False)
    require((status.st_dev, status.st_ino) == expected_identity and r1.pp.read_json(path) == expected_record,
            "R1 admission lock identity changed before release")
    path.unlink()


def publish_exclusive_file(staging, target):
    """Publish an already fsynced file without overwriting."""
    if os.name == "nt":
        os.rename(staging, target)
    else:
        os.link(staging, target)
        try:
            os.unlink(staging)
        except OSError:
            pass


def run_connection(root, capsule, make_sources, start_supervisor, *, parent=None, qualification=False,
                   external_lease=None):
    run_id = capsule["run_id"]
    run_dir = root / run_id
    log = root / (run_id + ".connection")
    admission = root / r1.ADMISSION_LOCK
    conn_lock_path = root / r1.CONNECTION_LOCK
    require(not any(os.path.lexists(path) for path in (run_dir, log, admission, conn_lock_path)),
            "prior run or admission lock")
    lock = ConnectionLock(root, run_id)
    log.mkdir()
    owner = None
    sources = None
    reason = None
    link = None
    owner_end = None
    fallback = None
    mode = r1.LEGACY_EXTERNAL_MODE if qualification else r1.module_evidence_mode(capsule)
    try:
        require(not os.path.lexists(admission), "R1 admission lock already held")
        sources = make_sources(log)
        sources.start()
        owner = start_supervisor(log, lock.token)
        drive_kwargs = {"wall_ms": capsule["wall_ms"], "parent": parent, "qualify": qualification}
        if mode == r1.INTERNAL_CENSUS_MODE:
            drive_kwargs["module_evidence_mode"] = mode
        if external_lease is not None:
            drive_kwargs["external_lease"] = external_lease
        link, reason = drive(owner, sources, run_dir, capsule["event_cursors"], **drive_kwargs)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        reason = str(error)
    finally:
        if owner:
            owner.close_input()
            try:
                code = owner.join(2 if reason and link and link.stop_handle is not None else 12)
                owner_end = {"released": True, "exit": code}
                error = owner.stdout_error or owner.stderr.error
                if error and reason is None:
                    reason = error
            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                owner_end = {"released": False, "error": str(error)}
        if link and link.stop_handle is not None:
            fallback = {"pid": link.stop_handle.pid}
            try:
                fallback["forced"] = link.stop_handle.stop_if_running()
                fallback["worker_exit_confirmed"] = True
                if fallback["forced"] and owner_end and not owner_end["released"]:
                    try:
                        code = owner.join(6)
                        owner_end = {"released": True, "exit": code, "after_fallback": True}
                    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                        owner_end["after_fallback_error"] = str(error)
                if fallback["forced"] and reason is None:
                    reason = "worker remained live after supervisor stopped responding"
            except OSError as error:
                fallback["error"] = str(error)
                if reason is None:
                    reason = str(error)
            finally:
                try:
                    link.stop_handle.close()
                except OSError as error:
                    if reason is None:
                        reason = str(error)
        cleanup = []
        if sources is not None:
            try:
                cleanup = sources.close()
            except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
                if reason is None:
                    reason = f"observer cleanup: {error}"
    result = {"state": "hold", "reason": reason, "supervisor": owner_end, "producers": cleanup,
              "connection_owner": lock.record, "worker_fallback": fallback, "authority": "connector_outcome"}
    if external_lease is not None:
        lease_ok, lease_reason = external_lease.poll(r1.tick())
        if not lease_ok and result["reason"] is None:
            result["reason"] = lease_reason
    if link is not None and getattr(link, "external_stop_reason", None) is not None:
        if result["reason"] is None:
            result["reason"] = link.external_stop_reason
        if (run_dir / "outcome.json").exists():
            try:
                r1_out = r1.pp.read_json(run_dir / "outcome.json")
                result["r1_recovery"] = {
                    "state": r1_out.get("state"),
                    "post_clean": r1_out.get("post_clean"),
                    "recovery_points": r1_out.get("recovery_points"),
                    "process_released": r1_out.get("process_released"),
                }
            except (OSError, ValueError, KeyError, TypeError):
                pass

    summary_written = False
    committed = False
    admission_identity = None
    admission_record = None
    staging = log / "outcome.staging.json"
    confirmation_staging = log / "terminal-confirmation.staging.json"
    try:
        external_lost = (link is not None and getattr(link, "external_stop_reason", None) is not None) or (
            external_lease is not None and external_lease.controller.revoked
        )
        if (not result["reason"] and not external_lost and link and link.done and owner_end and
                owner_end.get("released") is True and owner_end.get("exit") == 0):
            r1.check_no_reparse(run_dir / "outcome.json")
            outcome = r1.pp.read_json(run_dir / "outcome.json")
            require(type(outcome) is dict, "R1 candidate outcome malformed")
            require(outcome.get("final_authority") == "connector" and
                    outcome.get("admission_lock_deferred") is True,
                    "R1 outcome is not a deferred connector candidate")
            require(outcome.get("state") in r1.R1_CANDIDATE_STATES and
                    outcome.get("candidate_state") in r1.FINAL_PASS_STATES and
                    outcome.get("state") == f"candidate_{outcome.get('candidate_state')}",
                    "R1 candidate safety outcome unconfirmed")
            require(outcome.get("process_released") is True and
                    outcome.get("post_clean") is True and
                    type(outcome.get("recovery_points")) is int and outcome.get("recovery_points") >= 3 and
                    outcome.get("external_control_lost") is False,
                    "R1 worker release or recovery unconfirmed")
            if not qualification and mode == r1.INTERNAL_CENSUS_MODE:
                require(outcome.get("module_evidence_mode") == r1.INTERNAL_CENSUS_MODE and
                        outcome.get("internal_census_verified") is True and
                        outcome.get("audit_failure_class") is None and
                        bool(re.fullmatch(r"[0-9a-f]{64}", str(outcome.get("census_sha256", "")))),
                        "R1 internal module census verification unconfirmed")
            require(bool(cleanup) and all(row["released"] is True and not row.get("forced") and row.get("exit") == 0
                                          and not row.get("output_error")
                                          and (row.get("name") not in ("gpu-host", "pmode") or row.get("shutdown_audit_ok") is True)
                                          for row in cleanup), "observer clean release or shutdown audit unconfirmed")
            admission_identity, admission_record = verify_admission_lock(admission, run_id, lock.token)
            lock.verify()
            if external_lease is not None:
                lease_ok, lease_reason = external_lease.poll(r1.tick())
                require(lease_ok, lease_reason)
                lease_summary = external_lease.controller.summary()
                result["external_lease"] = lease_summary
                try:
                    r1.exclusive_json(log / "external-lease-summary.json", lease_summary)
                except OSError as error:
                    raise ValueError(f"external lease summary write: {error}") from error
                summary_written = True
            candidate = {
                **result,
                "run_id": run_id,
                "state": outcome["state"],
                "r1_candidate_state": outcome["state"],
                "authority": "connector_candidate",
            }
            r1.exclusive_json(staging, candidate)
            _, identity = r1.read_terminal_document(staging)
            attempt = {"lease": None}
            result["terminal_attempt"] = attempt
            if external_lease is not None:
                lease_ok, lease_reason = external_lease.poll(r1.tick())
                require(lease_ok, lease_reason)
                controller = external_lease.controller
                require(controller.run_id == run_id, "terminal lease run ID mismatch")
                attempt["lease"] = {
                    "run_id": controller.run_id,
                    "generation": controller.generation,
                    "seq": controller.last_seq,
                    "issued_tick": controller.last_renew_tick,
                    "deadline_tick": controller.deadline_tick,
                }
                deadline = controller.deadline_tick
            start = r1.tick()
            attempt["publish_start_tick"] = start
            if external_lease is not None:
                require(start < deadline, "fixed external lease expired before candidate publication")
            publish_exclusive_file(staging, log / r1.CONNECTOR_CANDIDATE)
            end = r1.tick()
            attempt["publish_end_tick"] = end
            require(start <= end, "terminal publication clock regressed")
            if external_lease is not None:
                require(end < deadline, "fixed external lease expired during candidate publication")
                external_lease.confirm_no_revoke(end)
                checked = r1.tick()
                attempt["revoke_checked_tick"] = checked
                require(end <= checked < deadline, "fixed external lease expired or clock regressed during revoke check")
            else:
                attempt["revoke_checked_tick"] = end
            require(verify_admission_lock(admission, run_id, lock.token) == (admission_identity, admission_record),
                    "R1 admission lock changed during candidate publication")
            lock.verify()
            proof = {
                **attempt,
                "schema": r1.TERMINAL_CONFIRMATION_SCHEMA,
                "run_id": run_id,
                "state": outcome["candidate_state"],
                "candidate": identity,
            }
            require(r1.read_terminal_document(log / r1.CONNECTOR_CANDIDATE)[1] == identity,
                    "connector candidate changed during publication")
            r1.exclusive_json(confirmation_staging, proof)
            publish_exclusive_file(confirmation_staging, log / r1.TERMINAL_CONFIRMATION)
            result = r1.confirmed_connector_candidate(log, run_id)
            committed = True
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
        for pending in (staging, confirmation_staging):
            try:
                pending.unlink()
            except OSError:
                pass
        result["state"] = "hold"
        result["reason"] = str(error)

    if not committed:
        if external_lease is not None:
            lease_summary = external_lease.controller.summary()
            result["external_lease"] = lease_summary
            if not summary_written and not os.path.lexists(log / "external-lease-summary.json"):
                try:
                    r1.exclusive_json(log / "external-lease-summary.json", lease_summary)
                except OSError as error:
                    if result["reason"] is None:
                        result["reason"] = f"external lease summary write: {error}"
        result["state"] = "hold"
        if result["reason"] is None:
            result["reason"] = "R1 outcome or producer cleanup unconfirmed"
        r1.exclusive_json(log / "outcome.json", result)
        return result

    admission_released = False
    connection_released = False
    release_errors = []
    try:
        release_admission_lock(admission, admission_identity, admission_record)
        admission_released = True
    except (OSError, ValueError, KeyError, TypeError) as error:
        release_errors.append(f"admission lock release: {error}")
    if admission_released:
        try:
            lock.release()
            connection_released = True
        except (OSError, ValueError, KeyError, TypeError) as error:
            release_errors.append(f"connection lock release: {error}")
    if release_errors:
        lock_cleanup = {
            "admission_released": admission_released,
            "connection_released": connection_released,
            "admission_exists": os.path.lexists(admission),
            "connection_exists": os.path.lexists(lock.path),
            "partial_release": admission_released != connection_released,
        }
        result = {
            **result,
            "state": "hold",
            "terminal_commit_state": result["state"],
            "reason": "; ".join(release_errors),
            "authority": "connector_lock_release_hold",
            "lock_cleanup": lock_cleanup,
        }
        r1.exclusive_json(log / "lock-release-hold.json", result)
    return r1.interpret_run_outcome(root, run_id)


def execute(root, capsule_path, capsule_hash, cfg, *, external_lease_dir=None, control_generation=None,
            external_lease_expiry_ms=EXTERNAL_LEASE_EXPIRY_MS):
    require(os.name == "nt", "PP-A0 live connector requires Windows")
    capsule = load_approved(capsule_path, capsule_hash)
    require(cfg["capsule_sha256"] == capsule_hash, "connection approval differs from capsule")
    require(type(capsule["run_id"]) is str and r1.RUN_ID.fullmatch(capsule["run_id"]), "invalid run ID")
    r1.approved(capsule, root)

    def start_supervisor(log, token):
        return Child([sys.executable, "-B", str(r1.ROOT / "run_pp.py"), "live", str(root),
                      str(capsule_path), "--approval-sha256", capsule_hash, "--connection-token", token],
                     log, "r1", control=True)

    external_lease = None
    if external_lease_dir is not None:
        token = os.environ.get("PP_A0_EXTERNAL_LEASE_TOKEN", "")
        controller = ExternalLeaseController(
            capsule["run_id"], control_generation, token,
            expiry_ms=external_lease_expiry_ms, created_tick=r1.tick(),
        )
        external_lease = FileLeaseChannel(external_lease_dir, controller)
        result = run_connection(root, capsule, lambda log: WindowsSources(cfg, capsule, log), start_supervisor,
                                parent=None, external_lease=external_lease)
    else:
        read_parent, close_parent = windows_parent_metrics(int(os.environ["PP_A0_LAUNCH_PID"]),
                                                            int(os.environ["PP_A0_LAUNCH_FILETIME"]),
                                                            r1.creation_filetime)
        try:
            result = run_connection(root, capsule, lambda log: WindowsSources(cfg, capsule, log), start_supervisor,
                                    parent=MemoryLimit(read_parent, "launch PowerShell"))
        finally:
            close_parent()
    print(json.dumps(result))
    return 0 if result["state"] in ("pass", "perf_disturbance") else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("capsule", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("--approval-sha256", required=True)
    parser.add_argument("--connection-sha256", required=True)
    parser.add_argument("--external-lease-dir", type=Path, default=None)
    parser.add_argument("--control-generation", default=None)
    parser.add_argument("--external-lease-expiry-ms", type=int, default=EXTERNAL_LEASE_EXPIRY_MS)
    args = parser.parse_args()
    try:
        lease_dir = r1.exact_path(args.external_lease_dir) if args.external_lease_dir is not None else None
        return execute(r1.exact_path(args.root), r1.exact_path(args.capsule), args.approval_sha256,
                       load_approved(r1.exact_path(args.config), args.connection_sha256),
                       external_lease_dir=lease_dir, control_generation=args.control_generation,
                       external_lease_expiry_ms=args.external_lease_expiry_ms)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"HOLD: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
