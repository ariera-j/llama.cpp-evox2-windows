"""Single-owner deadline and state transitions. Times are host boot milliseconds."""
from hip_i3_contract import FULL, identity, integer, require


MONITOR_KEYS = {
    "ram": ("available", "commit", "limit"),
    "monitor": ("dedicated", "shared", "pid_dedicated", "pid_shared", "page_reads", "disk_read",
                "disk_write", "pages_input", "page_faults"),
    "adlx": ("vram", "utilization", "temperature", "power", "clock_mhz"),
}


def validate_sample(name, now, tick, values, samples, gaps, limits, running):
    """Check an incoming sample against the pre-update monitor state."""
    require(type(name) is str and name in MONITOR_KEYS, "unknown monitor")
    old = samples.get(name, -1)
    integer(tick, 0, now, "monitor capture tick")
    require(tick > old and now - tick < gaps[name], "stale or repeated sample")
    require(all(now - captured < gaps[source] for source, captured in samples.items()),
            "monitor sample arrived after an existing deadline expired")
    expected = MONITOR_KEYS[name]
    require(type(values) is dict and set(values) == set(expected), f"invalid {name} monitor keys")
    for key in expected:
        integer(values[key], 0, 100 if key == "utilization" else FULL, key)
    if name == "ram":
        floor = limits["ram_floor_bytes"] if running else limits["start_ram_bytes"]
        require(values["available"] >= floor and values["limit"] - values["commit"] >=
                limits["commit_floor_bytes"], "RAM or commit floor")


class Watch:
    def __init__(self, approval, emit):
        self.deadlines = approval["deadlines"]
        self.limits = approval["limits"]
        self.emit = emit
        self.phase = "waiting"
        self.lease = None
        self.boot_deadline = None
        self.wall = self.ready_deadline = self.grace = self.confirm = None
        self.beat = None
        self.child = None
        self.samples = {}
        self.ended = None
        self.gaps = {name: self.deadlines[name + "_gap_ms"] for name in MONITOR_KEYS}

    def renew(self, now, deadline):
        if self.phase in ("waiting", "ready", "running"):
            require(now < deadline <= now + self.deadlines["lease_ms"], "invalid lease expiry")
            require(self.lease is None or now < self.lease < deadline, "lease expired or replayed")
            self.lease = deadline
            self.emit(now, "lease", deadline_ms=deadline)

    def sample(self, now, name, tick, values):
        validate_sample(name, now, tick, values, self.samples, self.gaps, self.limits, self.phase == "running")
        self.samples[name] = tick
        self.emit(now, "sample", source=name, capture_ms=tick, values=values)

    def fresh(self, now):
        return all(name in self.samples and 0 <= now - self.samples[name] < gap for name, gap in self.gaps.items())

    def launch(self, now, child):
        identity(*child)
        require(self.phase == "waiting" and self.lease is not None and now < self.lease and self.fresh(now),
                "launch gate denied")
        self.child = child
        self.wall = now + self.limits["wall_ms"]
        self.ready_deadline = now + self.deadlines["ready_ms"]
        self.phase = "ready"
        self.emit(now, "spawn", child=child, wall_deadline_ms=self.wall, ready_deadline_ms=self.ready_deadline)

    def violation(self, now, disconnect=False, monitor_alive=True):
        if self.phase not in ("waiting", "ready", "running"):
            return None
        if disconnect:
            return "upstream disconnected"
        if (self.lease is not None and now >= self.lease) or (
                self.lease is None and self.boot_deadline is not None and now >= self.boot_deadline):
            return "upstream lease expired"
        if self.wall is not None and now >= self.wall:
            return "wall timeout"
        if self.phase == "ready" and now >= self.ready_deadline:
            return "driver readiness timeout"
        if (not monitor_alive or (self.child is not None and not self.fresh(now))
                or any(now - tick >= self.gaps[name] for name, tick in self.samples.items())):
            return "monitor missing or stale"
        if self.phase == "running" and now - self.beat >= self.limits["heartbeat_ms"]:
            return "downstream heartbeat expired"
        return None

    def ready(self, now, claimed, actual, signal):
        require(self.phase == "ready" and identity(*claimed) == identity(*actual) == self.child,
                "driver identity mismatch")
        require(self.violation(now) is None, "start deadline exceeded")
        self.emit(now, "ready", child=actual)
        self.heartbeat(now, signal)
        signal("start")
        self.emit(now, "start")
        self.phase = "running"

    def heartbeat(self, now, signal):
        require(self.phase in ("ready", "running") and self.violation(now) is None,
                "heartbeat forbidden")
        signal("heartbeat")
        self.beat = now
        self.emit(now, "heartbeat")

    def stop(self, now, reason, signal):
        if self.phase in ("waiting", "ready", "running"):
            self.phase = "stopping"
            self.grace = now + self.deadlines["grace_ms"]
            self.confirm = self.grace + self.deadlines["exit_confirm_ms"]
            self.emit(now, "stop", reason=reason, grace_deadline_ms=self.grace, exit_deadline_ms=self.confirm)
            if self.child:
                signal("stop")
                self.emit(now, "stop_set")

    def escalate(self, now, actual, terminate):
        require(self.phase == "stopping" and self.grace <= now < self.confirm, "kill outside approved window")
        require(actual == self.child and self.child is not None, "kill identity mismatch")
        self.emit(now, "terminate", child=actual)
        self.phase = "confirming"
        terminate()

    def exit(self, now, code, actual):
        require(self.child is not None and actual == self.child, "exit identity mismatch")
        self.ended = self.phase
        self.phase = "exited"
        self.emit(now, "exit", child=actual, code=code, from_phase=self.ended)
