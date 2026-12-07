from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "live"))
from connect import Connection, drive, load_approved, r1
from adapters import CORE, dll_inventory, gpu, module_evidence, presence
from transport import Child, close_owned
from qualify_driver import BINDING, CURSORS, synthetic
from supervisor import Gate, GIB, RECOVERY


APPROVED = dict(boot="134408486585000000", adapter="luid_0x00000000_0x0000d868", segment="local",
                pmode="Performance")
HARDWARE = dict(luid=[0, 55400], bdf="0000:c5:00.0", probe_hip_path=r"C:\probe\amdhip64_7.dll")


def gpu_fixture():
    probe = dict(capture=800, end=850, raw=dict(
        qualification_ok=True, d3d12={"node_count": 1},
        dxgi=dict(adapter_luid_high=0, adapter_luid_low=55400,
                  local_after=dict(hr="0x00000000", budget=10 * GIB, current_usage=GIB)),
        hip=dict(rc_mem_info=0, rc_pci_bus_id=0, rc_get_device=0, active_device=0, device_count=1,
                 gcn_arch_name="gfx1151", pci_bus_id_norm=HARDWARE["bdf"], dll_path=HARDWARE["probe_hip_path"],
                 mem_free=8 * GIB, mem_total=12 * GIB)))
    host = dict(kind="gpu_host", capture=820, end=900, boot=APPROVED["boot"], boot_end=APPROVED["boot"],
                pmode="Performance", segment="local", counters=[
                    {"path": rf"\\evox2\GPU Adapter Memory({APPROVED['adapter']}_phys_0)\{metric} Usage",
                     "status": 0, "value": GIB} for metric in ("Dedicated", "Shared")])
    return probe, host


def blank_presence(capture, end=None):
    return dict(kind="presence", capture=capture, end=capture if end is None else end,
                competitors=[], named_events=[])


class Adapters(unittest.TestCase):
    def test_gpu_adapts_with_oldest_capture(self):
        frame = gpu(*gpu_fixture(), APPROVED, HARDWARE, 1000)
        self.assertEqual((frame["capture"], frame["hip_free"], frame["dedicated"]), (800, 8 * GIB, GIB))

    def test_gpu_faults(self):
        faults = [
            (("raw", "dxgi", "adapter_luid_low"), 3),
            (("boot",), "134408486585000001"), (("boot_end",), "134408486585000001"),
            (("raw", "hip", "pci_bus_id_norm"), "wrong"), (("segment",), "non-local"),
            (("raw", "dxgi", "local_after", "hr"), "0x80004005"), (("raw", "hip", "mem_free"), -1),
            (("raw", "hip", "mem_free"), 13 * GIB), (("capture",), 901),
            (("pmode",), "Balanced"), (("counters",), []), (("end",), 1001),
            (("raw", "hip", "dll_path"), r"C:\other\amdhip64_7.dll"),
        ]
        for path, value in faults:
            with self.subTest(path=path, value=value), self.assertRaises(ValueError):
                probe, host = gpu_fixture()
                node = probe if path[0] == "raw" else host
                for key in path[:-1]:
                    node = node[key]
                node[path[-1]] = value
                gpu(probe, host, APPROVED, HARDWARE, 1000)
        probe, host = gpu_fixture()
        del probe["raw"]["hip"]["mem_free"]
        with self.assertRaises(KeyError):
            gpu(probe, host, APPROVED, HARDWARE, 1000)
        with self.assertRaisesRegex(ValueError, "source bracket"):
            gpu(*gpu_fixture(), APPROVED, HARDWARE, 5300)
        with self.assertRaisesRegex(ValueError, "regression"):
            gpu(*gpu_fixture(), APPROVED, HARDWARE, 1000, previous=(777, 821))
        probe, host = gpu_fixture()
        host.update(capture=1801, end=1820)
        with self.assertRaisesRegex(ValueError, "skew"):
            gpu(probe, host, APPROVED, HARDWARE, 1820)

    def test_module_identity_paths_and_delayed_load(self):
        inventory = dll_inventory(r"C:\stage", r1.ROOT / "pp-a0/h3n-expected-runtime.tsv")
        identity = dict(pid=7, filetime=12345678, tick=100)
        record = dict(kind="modules", capture=105, end=110, pid=7, filetime="12345678",
                      paths=[str(inventory[name]) for name in CORE])
        self.assertEqual(module_evidence(record, identity, inventory, CORE, 114)["pid"], 7)
        for patch in ({"pid": 8}, {"filetime": "12345679"}, {"capture": 99},
                      {"paths": [r"C:\other\ggml-hip.dll", *record["paths"]]}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                module_evidence(record | patch, identity, inventory, CORE, 114)
        record["paths"] = [str(inventory["ggml-base.dll"])]
        self.assertIsNone(module_evidence(record, identity, inventory, CORE, 114))

    def test_runtime_pin_mismatch_and_approval(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "mock.dll"
            path.write_bytes(b"pinned")
            r1.pin_check(path, 6, r1.digest(path))
            expected = r1.digest(path)
            path.write_bytes(b"alterd")
            with self.assertRaisesRegex(ValueError, "pin mismatch"):
                r1.pin_check(path, 6, expected)
            with self.assertRaisesRegex(ValueError, "approval hash"):
                load_approved(path, expected)

    def test_presence_distinguishes_age_and_acquisition(self):
        good = blank_presence(1000, 1200)
        self.assertEqual(presence(good, 1350)["capture"], 1000)
        with self.assertRaisesRegex(ValueError, "bracket"):
            presence(good, 2000)
        with self.assertRaisesRegex(ValueError, "bracket"):
            presence(blank_presence(1000, 999), 1200)


class Policy(unittest.TestCase):
    def populated(self, tick=8000, omit=()):
        link = Connection(CURSORS, modules_required=False)
        for frame in synthetic(tick)[1:]:
            if frame["kind"] not in omit:
                link.observation(frame, tick)
        return link

    def test_all_sources_before_start_and_lease_cadence(self):
        for role in ("ram", "presence", "gpu", "events"):
            with self.subTest(role=role):
                self.assertIsNone(self.populated(omit=(role,)).next_action(8000))
        link = self.populated()
        self.assertEqual(link.next_action(8000)["kind"], "lease")
        self.assertEqual(link.next_action(8001)["kind"], "start")
        self.assertIsNone(link.next_action(8002))
        for frame in synthetic(9000)[1:]:
            link.observation(frame, 9000)
        self.assertEqual(link.next_action(9000)["kind"], "lease")

    def test_lease_cannot_hide_stopped_producer(self):
        link = self.populated()
        link.next_action(8000)
        link.next_action(8001)
        with self.assertRaisesRegex(ValueError, "producer"):
            link.next_action(8002, healthy=False)
        with self.assertRaisesRegex(ValueError, "stale"):
            link.next_action(9000)

    def test_short_worker_does_not_pass_on_pins(self):
        link = Connection(CURSORS)
        with self.assertRaisesRegex(ValueError, "effective module evidence"):
            link.status({"event": "worker_exit", "tick": 8})

    def test_tail_order_ram_race_reset_and_close(self):
        link = self.populated()
        link.started = True
        link.last_lease = 8000
        link.status(dict(event="worker_exit", tick=1000))
        link.status(dict(event="recovery", tick=8000, streak=3))
        self.assertIsNone(link.next_action(8010))
        for frame in synthetic(8200)[1:]:
            link.observation(frame, 8200)
        link.observation(synthetic(8250)[1], 8250)
        self.assertIsNone(link.next_action(8255))
        link.status(dict(event="recovery", tick=8260, streak=0))
        link.observation(blank_presence(8270), 8270)
        self.assertIsNone(link.next_action(8270))
        link.status(dict(event="recovery", tick=8270, streak=3))
        for frame in synthetic(8300)[1:]:
            link.observation(frame, 8300)
        with self.assertRaisesRegex(ValueError, "producer stopped"):
            link.next_action(8301, healthy=False)
        self.assertEqual(link.next_action(8301)["kind"], "finish")
        with self.assertRaisesRegex(ValueError, "closed"):
            link.observation(blank_presence(8302), 8302)

    def test_capture_regression_and_recovery_deadline(self):
        link = self.populated()
        with self.assertRaisesRegex(ValueError, "invalid presence"):
            link.observation(blank_presence(7999), 8000)
        link.release = 8000
        with self.assertRaisesRegex(ValueError, "deadline"):
            link.next_action(8000 + RECOVERY)

    def test_lease_expiry_independent_of_samples(self):
        memory = dict(device_required=2*GIB, host_required=GIB, arena=GIB, device_runtime_reserve=1,
                      pool_reserve=1, blas_reserve=1)
        gate = Gate(memory, BINDING, CURSORS, 1, 60000, lambda *_args, **_kwargs: None)
        gate.login(100, 100)
        for frame in synthetic(100)[1:4]:
            gate.sample(100, frame["kind"], frame)
        gate.admit(100, synthetic(100)[4])
        for frame in synthetic(5099)[1:4]:
            gate.sample(5099, frame["kind"], frame)
        gate.tick(5100)
        self.assertEqual(gate.stop_reason, "lease expired")


class Pipes(unittest.TestCase):
    def invoke(self, expression, *, expected, timeout=900):
        with tempfile.TemporaryDirectory() as d:
            child = Child([sys.executable, "-B", "-c", expression], Path(d), "fake")
            try:
                child.request("sample")
                end = r1.tick() + 2500
                with self.assertRaisesRegex((ValueError, KeyError), expected):
                    while r1.tick() < end:
                        child.response(r1.tick(), timeout)
                        time.sleep(0.01)
                    self.fail("fault was not reported")
            finally:
                self.assertTrue(close_owned(child, .1)["released"])

    def test_normal_observer_eof_releases_owned_process(self):
        with tempfile.TemporaryDirectory() as d:
            child = Child([sys.executable, "-B", "-c",
                           'import sys,json; [print(json.dumps(json.loads(line)), flush=True) for line in sys.stdin]'],
                          Path(d), "normal")
            try:
                child.request("sample")
                deadline = r1.tick() + 900
                result = None
                while result is None and r1.tick() < deadline:
                    result = child.response(r1.tick(), 900)
                    time.sleep(.01)
                self.assertEqual(result[0], {"id": 1, "op": "sample"})
            finally:
                close = close_owned(child, 1)
            self.assertTrue(close["released"])
            self.assertFalse(close["forced"])
            self.assertEqual(close["exit"], 0)

    def test_invalid_json(self):
        self.invoke("input(); print('{!', flush=True); input()", expected="property name")

    def test_partial_json(self):
        self.invoke("import time; input(); print('{',end='',flush=True); time.sleep(.1)", expected="truncated")

    def test_excess_frames(self):
        self.invoke("input(); print(('{\"id\": 1}\\n') * 40, end='', flush=True); input()",
                    expected="queued|unsolicited")

    def test_timeout(self):
        self.invoke("import time; input(); time.sleep(3)", expected="timeout", timeout=120)

    def test_eof(self):
        self.invoke("input()", expected="EOF|producer exited")

    def test_response_consumer_delay(self):
        with tempfile.TemporaryDirectory() as d:
            child = Child([sys.executable, "-B", "-c", "input(); print('{\"id\":1}',flush=True); input()"],
                          Path(d), "delayed")
            try:
                child.request("sample")
                deadline = r1.tick() + 1000
                while child.received.empty() and r1.tick() < deadline:
                    time.sleep(.01)
                self.assertFalse(child.received.empty())
                time.sleep(.27)
                with self.assertRaisesRegex(ValueError, "delayed response"):
                    child.response(r1.tick(), 900)
            finally:
                self.assertTrue(close_owned(child, 1)["released"])


class MockSources:
    def __init__(self, scenario):
        self.due = {}
        self.scenario = scenario

    def poll(self, link, now):
        if self.scenario == "stop" and link.identity:
            raise ValueError("presence observer stopped")
        for frame in synthetic(now)[1:]:
            role = frame["kind"]
            if role in ("gpu", "events") and link.tail_after is not None and link.captures.get(role, 0) > link.tail_after:
                continue
            if now >= self.due.get(role, 0):
                self.due[role] = now + (100 if role in ("ram", "presence") else 300)
                yield frame

    def verify_finish(self):
        if self.scenario == "tail-stop":
            raise ValueError("producer stopped before finish")

    def schedule_presence(self, now):
        pass


class Integration(unittest.TestCase):
    def test_harmless_worker_and_finish_failures(self):
        for scenario in ("normal", "stop", "tail-stop"):
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                run_id = "mock-" + scenario
                cap = root / "capsule.json"
                plan = {"plan": {"memory": dict(device_required=GIB, host_required=GIB, arena=GIB//2,
                                                device_runtime_reserve=128, pool_reserve=64, blas_reserve=256)}}
                r1.exclusive_json(cap, dict(qualification="harmless-cpu-v1", worker_sha256=r1.digest(
                    r1.ROOT / "qualification_worker.py"), run_id=run_id, process_index=1,
                    delay_ms=2500 if scenario == "stop" else 200, plan=plan,
                    binding=BINDING, event_cursors=CURSORS, wall_ms=15000))
                child = Child([sys.executable, "-B", str(r1.ROOT / "run_pp.py"), "qualify", str(root),
                               str(cap), "--approval-sha256", r1.digest(cap)], root, "supervisor", control=True)
                run = root / run_id
                try:
                    link, reason = drive(child, MockSources(scenario), run, CURSORS, qualify=True, wall_ms=15000)
                finally:
                    released = close_owned(child, 12)
                self.assertTrue(released["released"])
                self.assertFalse(released["forced"])
                outcome = r1.pp.read_json(run / "outcome.json")
                journal = (run / "journal.jsonl").read_text()
                self.assertTrue(outcome["process_released"], (reason, outcome))
                if scenario == "normal":
                    self.assertIsNone(reason)
                    self.assertTrue(link.done)
                    self.assertEqual(outcome["state"], "pass")
                    self.assertIn('"event": "event_final"', journal)
                    self.assertIn('"streak": 3', journal)
                    self.assertIn("harmless qualification stderr", (run / "worker.stderr").read_text())
                    with self.assertRaises(FileExistsError):
                        r1.reserve(root, run_id)
                else:
                    self.assertIn("stopped", reason)
                    self.assertEqual(outcome["state"], "hold")
                    self.assertTrue((root / "pp-a0-admission.lock").is_file())
                    self.assertNotIn('"event": "recovery_closed"', journal)
