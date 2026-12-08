"""Single-run external connection for the unchanged R1 supervisor."""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

STAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STAGE / "r1"))

import run_pp as r1
from supervisor import GAPS, RECOVERY, fresh, require
from run_limits import MemoryLimit, WorkerStopHandle, windows_parent_metrics, windows_process_metrics
from events import EventAudit
from adapters import CORE, bracket, dll_inventory, filetime, gpu, module_evidence, presence, validate_binding
from transport import Child, Tail, close_owned

GPU_POLL_INTERVAL_MS = 1400
MAX_PMODE_TASK_LIMIT = 96


def required_pmode_task_limit(wall_ms):
    return 1 + math.ceil((wall_ms + RECOVERY + 12000) / GPU_POLL_INTERVAL_MS)


class Connection:
    def __init__(self, cursors, *, modules_required=True):
        self.events = EventAudit(cursors)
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
            raise ValueError("R1 stop latch: " + row["reason"])
        if event == "worker_bound":
            self.identity = row
        elif event == "worker_exit":
            self.release = row["tick"]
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

    def next_action(self, now, healthy=True):
        require(healthy and (self.release is None or now - self.release < RECOVERY),
                "producer stopped or recovery deadline")
        if self.done:
            return None
        if self.started:
            require(self.ready(now), "required producer stale")
        if self.ready(now) and (self.last_lease is None or now - self.last_lease >= 1000):
            self.last_lease = now
            return {"kind": "lease", "capture": now}
        if (not self.started and self.ready(now) and self.last_lease is not None and
                not self.events.pending and not self.presence["competitors"] and not self.presence["named_events"]):
            self.started = True
            return {"kind": "start"}
        if self.tail_after is not None and self.ready(now) and not self.events.pending:
            last = self.captures
            if (min(last[k] for k in ("gpu", "events")) > self.tail_after and
                    last["presence"] > self.retry_after and
                    last["presence"] >= max(last["ram"], self.received["gpu"], self.received["events"]) and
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
        self.module_snapshot = None
        self.startup_audit = None
        self.shutdown_audit = None
        self.shutdown_audit_ok = False
        self.shutdown_audit_error = None
        self.goal = STAGE / "live"
        self.pdh_source = self.goal / "PpGpuPdh.cs"
        self.pmode_helper = self.goal / "PModeTaskObservation.ps1"
        self.gpu_host_script = self.goal / "Read-PpGpuHost.ps1"
        self.presence_script = self.goal / "Observe-PpPresence.ps1"
        self.power = r1.exact_path(cfg["powershell"]["path"])
        validate_binding(capsule["binding"], cfg["hardware"])
        require(cfg.get("pmode_task_option_a_approved") is True, "P-MODE scheduled task Option A approval missing")
        self.pmode_task_limit = cfg.get("pmode_task_limit")
        min_limit = required_pmode_task_limit(capsule["wall_ms"])
        require(type(self.pmode_task_limit) is int and min_limit <= self.pmode_task_limit <= MAX_PMODE_TASK_LIMIT,
                f"invalid or insufficient PModeTaskLimit (need {min_limit}..{MAX_PMODE_TASK_LIMIT})")
        self.runtime = dll_inventory(Path(capsule["executable"]).parent, r1.ROOT / "pp-a0/h3n-expected-runtime.tsv")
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
        host_scripts = {self.pdh_source, self.pmode_helper, self.gpu_host_script, self.presence_script}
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
            "modules": ps(self.power, self.presence_script, "-Modules"),
            "gpu-host": ps(self.power, self.gpu_host_script, "-Standard", str(self.standard),
                           "-PdhSource", str(self.pdh_source),
                           "-PModeTaskLimit", str(self.pmode_task_limit)),
        }
        for role, argv in commands.items():
            child = Child(argv, self.log, role, owned=(role == "gpu-host"))
            self.active[role] = child
            self.children.append(child)
        self.active["presence"].request("configure", events=self.cfg["event_names"])
        self.active["gpu-host"].request("ready")
        waiting = {"presence", "gpu-host"}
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
                        direct = startup_audit.get("direct_probe_check") or {}
                        require(boot.get("filetime") == self.capsule["binding"]["boot"],
                                "GPU host startup boot identity mismatch")
                        require(direct.get("checked") is True and direct.get("probe_succeeded") is False and
                                direct.get("open_result") == 5,
                                "GPU host initial direct WMI check unexpected")
                        self.startup_audit = startup_audit
                        r1.exclusive_json(self.log / "pdh-init.json", response[0]["pdh_init"])
                        r1.exclusive_json(self.log / "gpu-host-startup-audit.json", startup_audit)
            if not waiting:
                break
            time.sleep(0.01)
        require(not waiting, "observer initialization timeout")
        self.confirm_host_before_probe()

    def confirm_host_before_probe(self):
        host = self.active["gpu-host"]
        host.request("sample")
        while True:
            now = r1.tick()
            for observer in self.active.values():
                observer.healthy()
            response = host.response(now, 1000)
            if response:
                row, received = response
                begin, end = bracket(row, received, 1000)
                binding = self.capsule["binding"]
                require(row["kind"] == "gpu_host" and row["boot"] == row["boot_end"] == binding["boot"] and
                        row["pmode"] == binding["pmode"] and end - begin <= 1000,
                        "GPU host admission sample differs from current boot or mode")
                r1.exclusive_json(self.log / "gpu-host-admission.json", row)
                return
            time.sleep(0.01)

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
            if child.owner is not None:
                identity = child.owner.identity
                raw = result[0]
                require(raw["pid"] == identity.pid and filetime(raw["creation_filetime"]) == identity.filetime,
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
            response = host.response(now, 3000)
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
            self.due["gpu"] = now + 1400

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

    def shutdown_gpu_host(self, child, timeout=2000):
        self.shutdown_audit_ok = False
        self.shutdown_audit_error = None
        if (child.process.poll() is not None or child.failed.is_set() or
                child.pending is not None or not child.received.empty()):
            self.shutdown_audit_error = "gpu-host unavailable for shutdown audit"
            return
        try:
            child.request("shutdown")
            deadline = r1.tick() + timeout
            while r1.tick() < deadline:
                response = child.response(r1.tick(), timeout, allow_exit=True)
                if response:
                    frame, _ = response
                    require(frame.get("kind") == "closed", "unexpected GPU host shutdown response")
                    audit = frame.get("shutdown_audit")
                    require(type(audit) is dict and audit.get("ok") is True and
                            audit.get("matched_startup") is True,
                            "GPU host shutdown audit rejected")
                    boot = audit.get("boot") or {}
                    require(boot.get("filetime") == self.capsule["binding"]["boot"],
                            "GPU host shutdown boot identity mismatch")
                    self.shutdown_audit = audit
                    self.shutdown_audit_ok = True
                    r1.exclusive_json(self.log / "gpu-host-shutdown-audit.json", audit)
                    return
                time.sleep(0.01)
            self.shutdown_audit_error = "gpu-host shutdown audit timeout"
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.shutdown_audit_error = str(error)

    def close(self):
        rows = []
        for child in [*self.children, *(x for x in self.active.values() if x.oneshot)]:
            try:
                if child.name == "gpu-host":
                    self.shutdown_gpu_host(child)
                row = close_owned(child, 1)
                row["qpc_diagnostics"] = child.diagnostic_summary()
                if child.name == "gpu-host":
                    row["shutdown_audit_ok"] = self.shutdown_audit_ok
                    if self.shutdown_audit_error is not None:
                        row["shutdown_audit_error"] = self.shutdown_audit_error
            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                row = {"name": child.name, "pid": child.process.pid, "released": False, "error": str(error)}
                if child.name == "gpu-host":
                    row["shutdown_audit_ok"] = False
                    row["shutdown_audit_error"] = self.shutdown_audit_error or str(error)
            rows.append(row)
        return rows


def drive(owner, sources, run_dir, cursors, *, qualify=False, wall_ms=60000, parent=None):
    link = Connection(cursors, modules_required=not qualify)
    journal = Tail(run_dir / "journal.jsonl")
    observations = Tail(run_dir / "observer.raw.jsonl")
    deadline = r1.tick() + 12000 + wall_ms + RECOVERY + 5000
    own_memory = MemoryLimit(windows_process_metrics(-1), "connector") if os.name == "nt" else None
    with (run_dir.parent / (run_dir.name + ".process-memory.jsonl")).open("x", encoding="utf-8") as memory_log:
        return drive_loop(owner, sources, run_dir, link, journal, observations, deadline, qualify,
                          own_memory, parent, memory_log)


def drive_loop(owner, sources, run_dir, link, journal, observations, deadline, qualify, own_memory, parent, memory_log):
    reason = None
    reserved = False
    try:
        while owner.process.poll() is None:
            now = r1.tick()
            require(now < deadline, "connection deadline")
            owner.healthy()
            for role, guard in (("connector", own_memory), ("launch_powershell", parent)):
                if guard is not None:
                    def emit(capture, private, working_set, handles):
                        memory_log.write(json.dumps(dict(role=role, capture=capture, private=private,
                                                         working_set=working_set, handles=handles)) + "\n")
                    guard.sample(r1.tick, emit=emit)
            for row in journal.read():
                if row["event"] == "reserved":
                    reserved = True
                if row["event"] == "worker_handle" and os.name == "nt":
                    require(link.stop_handle is None and link.identity and
                            all(row[key] == link.identity[key] for key in ("pid", "ppid", "filetime")),
                            "worker stop handle identity differs from bound worker")
                    link.stop_handle = WorkerStopHandle(owner.process, row, r1.creation_filetime)
                if row["event"] == "worker_phase" and row["phase"] == "validate":
                    sources.module_snapshot = row["tick"]
                if not link.done or row["event"] == "finish_deferred":
                    link.status(row)
            if not link.done and reserved:
                for row in observations.read():
                    if row["kind"] == "ram":
                        link.observation(row, r1.tick())
                for frame in sources.poll(link, now):
                    role = frame["kind"]
                    if role == "image_evidence":
                        require(not qualify and not link.images, "unexpected image evidence")
                        link.images = True
                    else:
                        require(role in ("presence", "gpu", "events") or qualify and role == "ram",
                                "external RAM/control injection")
                        if role != "ram":
                            link.observation(frame, r1.tick())
                    owner.send(frame)
                if action := link.next_action(r1.tick()):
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
        status = self.path.stat(follow_symlinks=False)
        require((status.st_dev, status.st_ino) == self.identity and r1.pp.read_json(self.path) == self.record,
                "connection lock ownership unconfirmed")

    def release(self):
        self.verify()
        self.path.unlink()


def run_connection(root, capsule, make_sources, start_supervisor, *, parent=None, qualification=False):
    run_id = capsule["run_id"]
    run_dir = root / run_id
    log = root / (run_id + ".connection")
    admission = root / "pp-a0-admission.lock"
    require(not any(os.path.lexists(path) for path in (run_dir, log, admission)), "prior run or admission lock")
    lock = ConnectionLock(root, run_id)
    log.mkdir()
    owner = None
    sources = None
    reason = None
    link = None
    owner_end = None
    fallback = None
    try:
        require(not os.path.lexists(admission), "R1 admission lock already held")
        sources = make_sources(log)
        sources.start()
        owner = start_supervisor(log, lock.token)
        link, reason = drive(owner, sources, run_dir, capsule["event_cursors"],
                             wall_ms=capsule["wall_ms"], parent=parent, qualify=qualification)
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
              "connection_owner": lock.record, "worker_fallback": fallback}
    try:
        if (not reason and link and link.done and owner_end and
                owner_end.get("released") is True and owner_end.get("exit") == 0):
            outcome = r1.pp.read_json(run_dir / "outcome.json")
            require(outcome["process_released"] is True and outcome["state"] in ("pass", "perf_disturbance"),
                    "R1 safety outcome or worker release unconfirmed")
            require(bool(cleanup) and all(row["released"] is True and not row.get("forced") and row.get("exit") == 0
                                          and not row.get("output_error")
                                          and (row.get("name") != "gpu-host" or row.get("shutdown_audit_ok") is True)
                                          for row in cleanup), "observer clean release or shutdown audit unconfirmed")
            require(not os.path.lexists(admission), "R1 admission lock still held")
            lock.verify()
            result["state"] = outcome["state"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        result["reason"] = str(error)
    if result["state"] == "hold" and result["reason"] is None:
        result["reason"] = "R1 outcome or producer cleanup unconfirmed"
    r1.exclusive_json(log / "outcome.json", result)
    if result["state"] != "hold":
        try:
            lock.release()
        except (OSError, ValueError, KeyError, TypeError) as error:
            result = {**result, "state": "hold", "reason": str(error)}
            r1.exclusive_json(log / "lock-release-hold.json", result)
    return result


def execute(root, capsule_path, capsule_hash, cfg):
    require(os.name == "nt", "PP-A0 live connector requires Windows")
    capsule = load_approved(capsule_path, capsule_hash)
    require(cfg["capsule_sha256"] == capsule_hash, "connection approval differs from capsule")
    require(type(capsule["run_id"]) is str and r1.RUN_ID.fullmatch(capsule["run_id"]), "invalid run ID")
    r1.approved(capsule, root)

    def start_supervisor(log, token):
        return Child([sys.executable, "-B", str(r1.ROOT / "run_pp.py"), "live", str(root),
                      str(capsule_path), "--approval-sha256", capsule_hash, "--connection-token", token],
                     log, "r1", control=True)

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
    args = parser.parse_args()
    try:
        return execute(r1.exact_path(args.root), r1.exact_path(args.capsule), args.approval_sha256,
                       load_approved(r1.exact_path(args.config), args.connection_sha256))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"HOLD: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
