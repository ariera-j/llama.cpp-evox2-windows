"""Offline ADLX clock qualification and fail-closed identity checks."""
import csv
import hashlib
import json
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch

from audit_hip_i3_c3 import replay
from hip_i3_c3_contract import LEGACY_ADLX_SHA, STAGING, capsule
from hip_i3_c3_windows import observe
from hip_i3_live_adapter import Clock, check_adlx_identity, normalize
from hip_i3_supervisor import check_binding
from test_hip_i3_c3 import ADLX, ADLX_SHA, HARDWARE, ID, PCI, adlx_row, approval
import test_hip_i3_c3

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"


def anchor(tick, **changes):
    return dict(lo=tick, hi=tick, utc=1796126550000 + tick,
                qpc=tick * 10000, frequency=10000000) | changes


def normalize_adlx(clock, row, received, hardware=HARDWARE):
    return normalize("adlx", row, clock, {"hardware": hardware}, None, received)


class ClockTests(TestCase):
    def test_explicit_domains_and_strict_horizon(self):
        clock = Clock()
        clock.add(anchor(20000))
        for delta in (-4499, 4499):
            value = 20000 + delta
            self.assertEqual(clock.bounds(value, "tick"), (value - 34, value + 34))
        for value in (15500, 24500, clock.last["utc"]):
            with self.assertRaisesRegex(ValueError, "outside anchor horizon"):
                clock.bounds(value, "tick")
        with self.assertRaisesRegex(ValueError, "unknown clock domain"):
            clock.bounds(clock.last["utc"], "epoch")
        clock = Clock()
        clock.add(anchor(0, qpc=1, hi=32))
        self.assertEqual(clock.bounds(0, "tick"), (0, 34))
        self.assertEqual(clock.bounds(1, "qpc"), (0, 66))

    def test_future_and_stale_intervals(self):
        clock = Clock()
        clock.add(anchor(20000))
        for delta in (30, 32, 33, 34, -4465):
            with self.subTest(delta=delta):
                result = normalize_adlx(clock, adlx_row(adlx_timestamp_ms=str(20000 + delta)), 20000)
                self.assertEqual(result["proof"]["adlx_clock_domain"], "tick")
                self.assertLessEqual(result["capture_hi_ms"], 20000)
        for delta, reason in ((35, "future"), (4000, "future"), (-4466, "stale"), (-4467, "stale")):
            with self.subTest(delta=delta), self.assertRaisesRegex(ValueError, reason):
                normalize_adlx(clock, adlx_row(adlx_timestamp_ms=str(20000 + delta)), 20000)
        with self.assertRaisesRegex(ValueError, "outside anchor horizon"):
            normalize_adlx(clock, adlx_row(adlx_timestamp_ms=str(clock.last["utc"])), 20000)

    def test_anchor_continuity_retained(self):
        clock = Clock()
        clock.add(anchor(20000))
        clock.add(anchor(20999))
        target = anchor(21998)
        for bad in (anchor(21999), target | {"qpc": clock.last["qpc"]},
                    target | {"qpc": target["qpc"] + 350000},
                    target | {"frequency": 9999999}, target | {"utc": target["utc"] + 35}):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "clock step"):
                clock.add(bad)
        clock.add(target | {"utc": target["utc"] + 34})

    def test_recorded_rows_individually(self):
        anchors = json.loads((EVIDENCE / "arrival-anchors.json").read_bytes())
        with (EVIDENCE / "adlx-probe-20s-raw.csv").open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 11)
        self.assertEqual(anchors[0]["line_index"], 0)  # CSV header
        series = Clock()
        hardware = HARDWARE | {"gpu_name": "AMD Radeon(TM) 8060S Graphics"}
        for index, (record, row) in enumerate(zip(anchors[1:], rows, strict=True), 1):
            self.assertEqual(record["line_index"], index)
            raw = dict(record["anchor"])
            raw["utc"] = raw.pop("utc_ms")
            clock = Clock()
            clock.add(raw)
            with self.subTest(index=index):
                result = normalize_adlx(clock, row, raw["hi"], hardware)
                tick = int(row["adlx_timestamp_ms"])
                self.assertEqual(result["capture_lo_ms"], tick - 34)
                self.assertEqual(result["capture_hi_ms"], min(tick + 34, raw["hi"]))
                if index == 1:
                    series.add(raw)
                elif index == 2:
                    with self.assertRaisesRegex(ValueError, "clock step"):
                        series.add(raw)

    def test_live_gate_rejects_repeat_and_either_regression(self):
        fixture = test_hip_i3_c3.GateTests()
        for ts, elapsed in ((5000, 5001), (4999, 5001), (5001, 4999), (5001, 5000)):
            gate, _ = fixture.live_ready("live-host-only")
            with self.subTest(ts=ts, elapsed=elapsed), self.assertRaisesRegex(ValueError, "ADLX timestamp"):
                fixture.feed(gate, 5004, "adlx", ADLX, adlx_timestamp_ms=ts, elapsed_ms=elapsed)


class IdentityTests(TestCase):
    def test_monitor_identity_requires_full_matching_instance(self):
        check_adlx_identity({"adlx_pnp_string": PCI.lower()}, HARDWARE)
        for raw in ({}, {"adlx_pnp_string": ""}, {"adlx_pnp_string": PCI.rsplit("\\", 1)[0]},
                    {"adlx_pnp_string": PCI + "2"}):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "mismatch or unavailable"):
                check_adlx_identity(raw, HARDWARE)

    def test_observer_rejects_missing_or_mismatched_raw_identity(self):
        clock = Clock()
        clock.add(anchor(20000))
        for pnp in (PCI.lower(), PCI + "2", None):
            with TemporaryDirectory() as directory, self.subTest(pnp=pnp):
                root = Path(directory)
                row = adlx_row()
                if pnp is None:
                    del row["adlx_pnp_string"]
                else:
                    row["adlx_pnp_string"] = pnp
                with (root / "adlx.csv").open("w", newline="") as stream:
                    writer = csv.DictWriter(stream, fieldnames=list(row))
                    writer.writeheader()
                    writer.writerow(row)
                drained = Event()
                drained.set()
                inbox = Queue()
                state = {"workers": {"adlx": [1, 2]}, "session": 0, "cursors": {}}
                with patch("hip_i3_c3_windows.make_clock_reader", return_value=lambda: anchor(20000)), (
                     patch("hip_i3_live_adapter.now_ms", return_value=20000)):
                    observe(root, approval("live-host-only"), inbox, Event(), drained, state)
                evidence = inbox.get_nowait()
                self.assertEqual(evidence["row_sha256"],
                                 hashlib.sha256((root / "adlx.csv").read_bytes().splitlines(keepends=True)[1]).hexdigest())
                if pnp == PCI.lower():
                    expected = normalize_adlx(clock, row, 20000)
                    self.assertEqual({key: evidence[key] for key in expected}, expected)
                    self.assertIsNone(evidence["missing"])
                else:
                    self.assertIn("ADLX PCI instance mismatch or unavailable", evidence["missing"])

    def test_binding_requires_all_three_bdfs_and_same_instance(self):
        binding = {key: HARDWARE[key] for key in ("adapter_luid", "gpu_index", "gpu_name", "pci_instance", "adlx_sha256")}
        binding.update(method="adlx-pnp-setupapi-hip-wddm-v1", boot_filetime=1,
                       hip_bdf="0000:c5:00.0", setupapi_bdf="0000:c5:00.0", wddm_bdf="0000:c5:00.0")
        for patch in ({}, {"hip_bdf": None}, {"setupapi_bdf": "0000:c6:00.0"},
                      {"wddm_bdf": ""}, {"pci_instance": PCI + "3"}, {"adlx_sha256": "3" * 64}):
            raw = json.dumps(binding | patch).encode()
            hardware = HARDWARE | {"binding_sha256": hashlib.sha256(raw).hexdigest()}
            with self.subTest(patch=patch):
                if patch:
                    with self.assertRaisesRegex(ValueError, "adapter binding evidence mismatch"):
                        check_binding(raw, hardware)
                else:
                    self.assertEqual(check_binding(raw, hardware), binding)

    def test_old_schema_stage_and_executable_fail_closed(self):
        for profile in ("synthetic-periodic", "live-host-only", "live-strict"):
            data = approval(profile, offline=False)
            with TemporaryDirectory() as path:
                result = replay(Path(path), data | {"schema": 4}, "0" * 64, {})
            self.assertEqual((result["status"], result["model"]), ("FAIL", "HOLD"))
            self.assertIn("schema", result["reason"])
            data["pins"] = {k.replace(str(STAGING), str(STAGING.with_name("hip-i3c3"))): v
                            for k, v in data["pins"].items()}
            with self.assertRaisesRegex(ValueError, "pin inventory"):
                capsule(data, profile, ID)
        data = approval(offline=False)
        data["pins"][str(STAGING / "hip_i3_live_adapter.py")] = "de30bb5a8e0d137f1ae561a1b7090557fab671585a84f4fd54dc7bcad71b2d9d"
        with TemporaryDirectory() as path:
            result = replay(Path(path), data, "0" * 64, {})
        self.assertEqual((result["status"], result["model"]), ("FAIL", "HOLD"))
        self.assertIn("hip_i3_live_adapter.py", result["reason"])
        data = approval("live-host-only", offline=False)
        data["hardware"]["adlx_sha256"] = LEGACY_ADLX_SHA
        self.assertNotEqual(ADLX_SHA, LEGACY_ADLX_SHA)
        with self.assertRaisesRegex(ValueError, "unapproved ADLX"):
            capsule(data, "live-host-only", ID)
