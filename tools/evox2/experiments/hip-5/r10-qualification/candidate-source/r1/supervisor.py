"""Single-run PP-A0 safety policy. Native handles and I/O live in run_pp.py."""
from dataclasses import dataclass

from events import EventAudit

GIB = 2**30
RAM_FLOOR = 4 * GIB
START_FLOOR = 16 * GIB
# HIP-I3 C3 live adapter and contract. RAM poll target is 250 ms.
# Plan B: independent bounded P-MODE observation with 4,500 ms freshness.
GAPS = {"ram": 1000, "gpu": 4500, "events": 4500, "pmode": 4500}
LEASE = 5000
MARKER_LIMIT = 5000
EXIT_CONFIRM = 5000
RECOVERY = 30000
RECOVERY_SPACING = 2500
PHASES = ("backend_setup", "device_alloc", "fixture_upload", "measure", "validate",
          "backend_teardown", "file_output")
BOOT_BINDING = ("boot", "adapter", "segment", "pmode")
GPU_BINDING = ("boot", "adapter", "segment")
PMODE_BINDING = ("boot", "pmode")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def uint(value):
    return type(value) is int and 0 <= value < 2**64


def fresh(now, stamp, limit):
    # Same freshness rule as HIP-I3 Gate.fresh, using source capture time.
    return uint(stamp) and 0 <= now - stamp < limit


def memory_charge(memory):
    # Conservatively assume both charges may independently hit OS commit.
    # Adapter/HIP measurements are checked separately.
    require(all(uint(memory[k]) and memory[k] > 0 for k in
                ("device_required", "host_required", "arena", "device_runtime_reserve",
                 "pool_reserve", "blas_reserve")), "invalid plan memory")
    require(memory["arena"] < memory["device_required"], "invalid maximum arena")
    return memory["device_required"] + memory["host_required"]


@dataclass(frozen=True)
class Identity:
    pid: int
    filetime: int
    ppid: int

    def __post_init__(self):
        require(all(uint(v) and v > 0 for v in (self.pid, self.filetime, self.ppid)), "invalid identity")


class Gate:
    def __init__(self, memory, binding, cursor, parent, wall_ms, emit):
        require(binding["pmode"] == "Performance" and binding["segment"] == "local" and
                all(binding[k] for k in BOOT_BINDING), "invalid binding")
        require(type(wall_ms) is int and 0 < wall_ms <= 60000, "invalid wall limit")
        self.memory, self.binding, self.parent, self.wall_ms = memory, binding, parent, wall_ms
        self.charge = memory_charge(memory)
        self.events = EventAudit(cursor)
        self.emit = emit
        self.state = "pre"
        self.last = {}
        self.identity = None
        self.marker = False
        self.phase = -1
        self.terminal = None
        self.lease = None
        self.stop_tick = None
        self.stop_reason = None
        self.external_stop_tick = None
        self.release_tick = None
        self.recovered = 0
        self.last_recovery = None
        self.first_recovery = None
        self.recovery_mark = None
        self.post_clean = False
        self.presence = None
        self.pmode = None
        self.recovery_after = None

    def login(self, now, capture):
        if self.stop_tick is None and self.state in ("pre", "running"):
            require(fresh(now, capture, LEASE) and (self.lease is None or capture > self.lease - LEASE) and
                    (self.lease is None or now < self.lease), "invalid or expired lease")
            self.lease = capture + LEASE

    def latch(self, now, reason, capture=None):
        if self.stop_tick is None:
            self.stop_tick, self.stop_reason = now, reason
            self.emit("stop_latch", tick=now, reason=reason, capture=capture,
                      detection_ms=None if capture is None else now - capture)
        if self.state in ("pre", "post", "audit"):
            self.state = "hold"

    def external_stop(self, now, reason, capture=None):
        """Irreversible latch from outer control loss while internal observation pipes remain alive."""
        if self.external_stop_tick is None:
            self.external_stop_tick = now
        if self.stop_tick is None:
            self.stop_tick, self.stop_reason = now, reason
            self.emit("stop_latch", tick=now, reason=reason, capture=capture,
                      source="external_control",
                      detection_ms=None if capture is None else now - capture)
        else:
            self.emit("external_stop_noted", tick=now, reason=reason, prior_reason=self.stop_reason)
        # In pre/audit, hold immediately. In running, stop worker and wait for release.
        # In post, stay in post so surviving internal observers can record recovery within the original 30s window.
        if self.state in ("pre", "audit"):
            self.state = "hold"

    def tick(self, now, connected=True, monitor_alive=True):
        if self.state in ("pre", "running", "post") and not connected:
            self.latch(now, "control disconnected")
        if self.state in ("pre", "running", "post") and not monitor_alive:
            self.latch(now, "required monitor stopped")
        if self.state == "running":
            if self.lease is None or now >= self.lease:
                self.latch(now, "lease expired")
            if now - self.started >= self.wall_ms:
                self.latch(now, "wall timeout")
            if not self.marker and now - self.started >= MARKER_LIMIT:
                self.latch(now, "worker start marker missing")
        if self.state in ("running", "post"):
            for role, gap in GAPS.items():
                capture = self.last.get(role)
                if not fresh(now, capture, gap):
                    self.latch(now, f"missing or stale {role}", capture)
                    if self.stop_tick != now:
                        self.emit("monitor_gap", tick=now, role=role)
                    break
        if self.state == "post":
            presence_stamp = self.release_tick if self.presence is None else self.presence["capture"]
            if not fresh(now, presence_stamp, GAPS["ram"]):
                self.latch(now, "missing or stale presence", presence_stamp)
            elif now - self.release_tick >= RECOVERY:
                self.latch(now, "recovery deadline")

    def sample(self, now, role, data):
        require(self.state in ("pre", "running", "post"), "observation window is closed")
        require(role in GAPS, "unknown monitor role")
        stamp = data["capture"]
        require(fresh(now, stamp, GAPS[role]) and (role not in self.last or stamp > self.last[role]),
                f"stale, future or repeated {role}")
        if role == "ram":
            require(all(uint(data[k]) for k in ("available", "commit", "limit")) and data["commit"] <= data["limit"],
                    "invalid RAM/commit sample")
            self.ram = data
            if self.state == "post" and not self.ram_recovered():
                self.reset_recovery(now, stamp, role)
            if self.state in ("running", "post") and (data["available"] < RAM_FLOOR or
                                                     data["limit"] - data["commit"] < RAM_FLOOR):
                self.latch(now, "RAM floor" if data["available"] < RAM_FLOOR else "commit floor", stamp)
        elif role == "gpu":
            require(all(data[k] == self.binding[k] for k in GPU_BINDING), "boot or GPU binding mismatch")
            require(all(uint(data[k]) for k in ("budget", "usage", "hip_free", "dedicated", "shared")),
                    "missing GPU budget or counters")
            self.gpu = data
            if self.state == "post" and not self.gpu_recovered():
                self.reset_recovery(now, stamp, role)
            if self.state in ("running", "post") and data["usage"] >= data["budget"]:
                self.latch(now, "GPU budget exhausted", stamp)
        elif role == "pmode":
            require(data.get("boot") == self.binding["boot"], "P-MODE boot mismatch")
            require(type(data.get("pmode")) is str and bool(data["pmode"]), "invalid P-MODE value")
            if data["pmode"] != self.binding["pmode"]:
                if self.state == "pre":
                    require(False, "P-MODE binding mismatch")
                self.latch(now, f"P-MODE not Performance: {data['pmode']}", stamp)
                return
            self.pmode = data
        elif role == "events":
            labels = self.events.ingest(data["channels"])
            self.emit("event_classification", tick=now, rows=labels,
                      counts=self.events.totals.copy(), cursors=self.events.cursors.copy())
            if any(row["class"] == "safety_hold" for row in labels):
                self.latch(now, "unqualified event", stamp)
        self.last[role] = stamp

    def admit(self, now, presence):
        require(self.state == "pre" and self.stop_tick is None, "run already attempted or held")
        require(self.lease is not None and now < self.lease, "missing or stale lease")
        require(all(fresh(now, self.last.get(role), gap) for role, gap in GAPS.items()), "preflight monitoring stale")
        require(self.pmode is not None and self.pmode["pmode"] == self.binding["pmode"],
                "preflight P-MODE unconfirmed")
        require(fresh(now, presence["capture"], GAPS["ram"]) and presence["competitors"] == [] and
                presence["named_events"] == [] and not self.events.pending, "preflight occupancy or event unresolved")
        require(self.ram["available"] >= max(START_FLOOR, RAM_FLOOR + self.charge), "preflight RAM shortage")
        require(self.ram["limit"] - self.ram["commit"] >= max(START_FLOOR, RAM_FLOOR + self.charge),
                "preflight commit shortage")
        required = self.memory["device_required"]
        require(self.gpu["budget"] - self.gpu["usage"] >= required and self.gpu["hip_free"] >= required,
                "preflight GPU budget shortage")
        self.baseline = self.gpu
        self.started = now
        self.state = "running"
        self.emit("admitted", tick=now, commit_charge=self.charge, device_required=required,
                  arena=self.memory["arena"], device_runtime_reserve=self.memory["device_runtime_reserve"])

    def bind(self, identity, now):
        require(self.identity is None and self.state == "running" and identity.ppid == self.parent,
                "owned worker parent mismatch")
        self.identity = identity
        self.emit("worker_bound", tick=now, **vars(identity))

    def start_marker(self, pid, filetime, now):
        require(self.identity and not self.marker and (pid, filetime) == (self.identity.pid, self.identity.filetime),
                "worker marker identity mismatch")
        self.marker = True
        self.emit("start_confirmed", tick=now)

    def worker_phase(self, name, utc_ms, now):
        require(self.marker and self.terminal is None, "phase without active worker marker")
        if name in ("complete", "numeric_fail"):
            require(self.phase == len(PHASES) - 1, "terminal phase out of order")
            self.terminal = name
        else:
            require(self.phase + 1 < len(PHASES) and PHASES[self.phase + 1] == name, "unexpected worker phase")
            self.phase += 1
        self.emit("worker_phase", tick=now, phase=name, utc_ms=utc_ms)

    def released(self, now, code):
        require(self.state == "running" and self.identity is not None and type(code) is int, "unconfirmed worker release")
        self.release_tick = now
        self.recovery_after = now
        self.emit("worker_exit", tick=now, code=code, process_wall_ms=now - self.started,
                  stop_to_exit_ms=None if self.stop_tick is None else now - self.stop_tick, **vars(self.identity))
        self.state = "post"
        self.code = code

    def ram_recovered(self):
        return (self.ram["available"] >= START_FLOOR and
                self.ram["limit"] - self.ram["commit"] >= START_FLOOR)

    def gpu_recovered(self):
        return all(self.gpu[k] <= self.baseline[k] + 128 * 2**20 for k in ("dedicated", "shared"))

    @staticmethod
    def presence_recovered(presence):
        return presence["competitors"] == [] and presence["named_events"] == []

    def reset_recovery(self, now, capture, role):
        self.recovered = 0
        self.first_recovery = self.last_recovery = self.recovery_mark = None
        self.recovery_after = max(self.recovery_after, capture)
        self.emit("recovery", tick=now, passed=False, streak=0, source=role, capture=capture)

    def recovery(self, now, presence):
        require(self.state == "post" and now - self.release_tick < RECOVERY, "recovery outside observation window")
        stamp = presence["capture"]
        require(fresh(now, stamp, GAPS["ram"]) and stamp > self.release_tick and
                (self.presence is None or stamp > self.presence["capture"]), "stale or repeated recovery presence")
        self.presence = presence
        if not self.presence_recovered(presence):
            self.reset_recovery(now, stamp, "presence")
            return

        mark = tuple(self.last.get(role) for role in GAPS)
        if not (stamp > self.recovery_after and self.ram_recovered() and self.gpu_recovered() and
                self.pmode is not None and self.pmode["pmode"] == self.binding["pmode"] and
                all(fresh(now, capture, GAPS[role]) and capture > self.recovery_after
                    for role, capture in zip(GAPS, mark))):
            return
        if self.last_recovery is not None and (stamp - self.last_recovery < RECOVERY_SPACING or
                any(current <= previous for current, previous in zip(mark, self.recovery_mark))):
            return

        self.recovered += 1
        if self.recovered == 1:
            self.first_recovery = stamp
        self.last_recovery, self.recovery_mark = stamp, mark
        self.emit("recovery", tick=now, passed=True, streak=self.recovered)

    def close_recovery(self, now):
        require(self.state == "post", "worker release or postflight unconfirmed")
        self.tick(now)
        tail = self.events.finish()
        self.emit("event_final", tick=now, rows=tail, counts=self.events.totals.copy(), cursors=self.events.cursors.copy())
        presence_stamp = None if self.presence is None else self.presence["capture"]
        self.post_clean = (
            self.state == "post" and self.recovered >= 3 and self.last_recovery - self.first_recovery >= 5000 and
            fresh(now, presence_stamp, GAPS["ram"]) and presence_stamp >= max(self.last.values()) and
            self.presence_recovered(self.presence) and self.ram_recovered() and self.gpu_recovered() and
            self.pmode is not None and self.pmode["pmode"] == self.binding["pmode"] and
            self.events.totals["safety_hold"] == 0
        )
        self.emit("recovery_closed", tick=now, passed=self.post_clean, streak=self.recovered,
                  captures=self.last.copy(), presence_capture=presence_stamp)
        if self.post_clean and self.stop_tick is None:
            self.state = "audit"
        else:
            self.latch(now, "postflight recovery unconfirmed")

    def finalize(self, now, worker_ok):
        if self.state == "post":
            self.close_recovery(now)
        if self.state == "hold":
            return self.state
        require(self.state == "audit", "worker release or postflight unconfirmed")
        if not (self.marker and self.terminal == "complete" and self.code == 0 and worker_ok is True):
            self.state = "hold"
        else:
            self.state = "perf_disturbance" if self.events.disturbed else "pass"
        return self.state
