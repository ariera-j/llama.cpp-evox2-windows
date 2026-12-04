"""C3-A B01–B10 and C3-B review regression tests. All processes are local."""
from copy import deepcopy
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from audit_hip_i3_c3 import audit_live, replay
from hip_i3_b1_interface import driver_config, event_prefix, prepare_b1
from hip_i3_c3_contract import (ADLX as ADLX_PATH, BINDING, CAPSULE_SCHEMA, COMMON_RAW, DEADLINES, FAULT, HERE, LIMITS,
                               PYTHON, SOURCE, STAGING, TOOLS, capsule, fixed_paths, verify_c3_raw)
from hip_i3_c3_windows import normalize_events, observe
from hip_i3_contract import GIB, raw_manifest
from hip_i3_live_adapter import Clock, Tail, normalize, pdh
from hip_i3_monitor import filetime_roundtrip, read_source
from hip_i3_process_audit import AUDITOR, CENSUS_VERSION, COLLECTOR, EVENTS, SUPERVISOR, WRAPPER
from hip_i3_state import MONITOR_KEYS
from hip_i3_supervisor import Gate, Processes, Run, Task, checked_handshake, handshake
from run_hip_i3_load import collect, conduct, main as controller, remote_command

ID = "a" * 32
LUID = "luid_0x00000000_0x00001234"
STAMP = "2026-11-30T00:00:00.0000000Z"
CHILD = [222, filetime_roundtrip(STAMP)]
UTC = int(datetime(2026, 11, 30, tzinfo=timezone.utc).timestamp()) * 1000
RAM = {"available": 30 * GIB, "commit": 8 * GIB, "limit": 128 * GIB}
ADLX = {"utilization": 0, "clock_mhz": 250, "temperature": 30, "power": 15, "vram": 300}
PCI = r"PCI\VEN_1002&DEV_1586&SUBSYS_801D2014&REV_C1\4&1234&0&0041"
ADLX_SHA = "2" * 64
HARDWARE = {"pci_instance": PCI, "adlx_sha256": ADLX_SHA, "gpu_index": 0, "gpu_name": "Radeon", "adapter_luid": LUID, "binding_sha256": "1" * 64}


def approval(profile="synthetic-periodic", offline=True):
    pins = {} if offline else {str(path): "1" * 64 for path in fixed_paths(profile)}
    for path in fixed_paths(profile) if not offline else ():
        if path.is_relative_to(STAGING):
            file = HERE / path.relative_to(STAGING).as_posix()
            if file.is_file():
                pins[str(path)] = hashlib.sha256(file.read_bytes()).hexdigest()
    if not offline and str(ADLX_PATH) in pins:
        pins[str(ADLX_PATH)] = ADLX_SHA
    return dict(schema=CAPSULE_SCHEMA, scope="c3-offline-mock" if offline else "c3-non-model", profile=profile,
                run_id=ID, runs=1, expires_utc=int(time.time()) + 90, source=dict(SOURCE), pins=pins,
                limits=dict(LIMITS), deadlines=dict(DEADLINES),
                hardware=deepcopy(HARDWARE) if profile.startswith("live-") else None, fault="none")


def native_census(role, wrapper, owner, auditor, event_worker=None):
    collector = [auditor[0] + 1000, auditor[1] + 1]
    entries = [(*wrapper, 1, WRAPPER, None), (*owner, wrapper[0], SUPERVISOR, None),
               (*auditor, owner[0], AUDITOR, role), (*collector, auditor[0], COLLECTOR, role)]
    if event_worker is not None:
        entries.append((*event_worker, owner[0], EVENTS, None))
    rows = [dict(pid=pid, creation=creation, parent=parent,
                 image="python.exe" if entry.endswith(".py") else "powershell.exe",
                 owner="same", selector=dict(kind="entry", entry=entry, fixed=True, bound=True, run_id=ID, role=label),
                 failure=None) for pid, creation, parent, entry, label in sorted(entries)]
    began = collector[1] + 1
    return dict(version=CENSUS_VERSION, role=role, run_id=ID, audit_pid=auditor[0], collector=collector,
                began=began, ended=began + 1, rows=rows, counts=[len(rows)] * 2, terminal=[18, 18],
                recheck=[[row["pid"], row["parent"], row["image"]] for row in rows])


def live_clock():
    clock = Clock()
    clock.add(dict(lo=20_000, hi=20_000, qpc=100_000_000, frequency=1_000_000, utc=UTC + 100))
    return clock


def native_row(phase="Pre", **kwargs):
    row = dict(RunId=ID, NativeStatus="Complete", Phase=phase, ProcessStatus="NotApplicable",
               TargetPID="", TargetStartUtc="", StopwatchTicks="99900000", C3CaptureEndQpc="99907000",
               AvailableRAMBytes=str(30 * GIB), UsedRAMBytes=str(66 * GIB), PhysicalTotalBytes=str(96 * GIB),
               CommitTotalBytes=str(8 * GIB), CommitLimitBytes=str(128 * GIB), SystemCacheBytes="128")
    if phase == "Running":
        row.update(ProcessStatus="Complete", TargetPID=str(CHILD[0]), TargetStartUtc=STAMP,
                   WorkingSetBytes="1", PrivateBytes="2", VirtualBytes="3")
    return row | kwargs


def adlx_row(**kwargs):
    return dict(adlx_result="0", gpu_index="0", gpu_name="Radeon", gpu_usage_pct="0", gpu_clock_mhz="250",
                gpu_temp_c="30", gpu_power_w="15", gpu_vram_mb="300", adlx_timestamp_ms="20000", adlx_pnp_string=PCI,
                elapsed_ms="2000", windows_session_id="0") | kwargs


def counter(path, value="10", status=0, stamp=STAMP):
    return dict(path=path, status=status, value=value, utc=stamp)


def wddm_row(pid=False):
    prefix = r"\\machine\gpu adapter memory"
    raw = [counter(f"{prefix}({LUID}_phys_0)\\{name} usage") for name in ("dedicated", "shared")]
    raw += [counter(path) for path in (r"\memory\pages input/sec", r"\memory\page reads/sec",
                                      r"\memory\page faults/sec", r"\physicaldisk(_total)\disk read bytes/sec",
                                      r"\physicaldisk(_total)\disk write bytes/sec")]
    if pid:
        prefix = r"\\machine\gpu process memory"
        raw += [counter(f"{prefix}(pid_{CHILD[0]}_{LUID}_phys_0)\\{name} usage", "0")
                for name in ("dedicated", "shared")]
    return dict(RunId=ID, SampleIndex="1", TargetPID=str(CHILD[0]) if pid else "",
                TargetProcessStart=STAMP if pid else "", PerfMonSystemStatus="Complete",
                GpuProcessCountersAvailable="True" if pid else "False",
                PerfMonPidGpuStatus="Complete" if pid else "Unavailable",
                C3CounterBeginQpc="99890000", C3CounterEndQpc="99910000", C3CounterEvidence=json.dumps(raw))


def driver_lines(cfg, ident=CHILD, second_tick=120):
    return tuple((json.dumps(row, separators=(",", ":")) + "\n").encode() for row in (
        {"kind": "limits", "seq": 1, "schema": 1, "ticks_ms": 110, "process": ident[0], "config": cfg},
        {"kind": "driver_ready", "seq": 2, "schema": 1, "ticks_ms": second_tick, "pid": ident[0],
         "process_start_100ns": ident[1]},
    ))


def event_xml(record=11, provider="Display", channel="System", level=2, event_id=4101, problem=""):
    data = f"<EventData><Data Name='EventName'>{problem}</Data></EventData>" if problem else ""
    return (f"<Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'><System>"
            f"<Provider Name='{provider}'/><EventID>{event_id}</EventID><Level>{level}</Level>"
            f"<EventRecordID>{record}</EventRecordID><Channel>{channel}</Channel>"
            f"<TimeCreated SystemTime='{STAMP}'/></System>{data}</Event>")


def event_batch(*xmls):
    channel = {"oldest": 1, "after": 10, "latest": 10 + len(xmls), "xml": list(xmls)}
    return dict(qpc_start=99890000, qpc_end=99910000, system=channel,
                application={"oldest": 1, "after": 20, "latest": 20, "xml": []})


class ContractTests(unittest.TestCase):
    def test_b01_model_holds_without_approval(self):
        entries = [("hip_i3_supervisor.py", ["--mode", "model"]), ("run_hip_i3_load.py", ["model"]),
                   ("hip_i3_c3_fixture.py", ["model"])]
        for script, args in entries:
            with self.subTest(script=script):
                result = subprocess.run([sys.executable, "-B", str(HERE / script), *args], capture_output=True)
                self.assertEqual(result.returncode, 3, result.stderr)

    def test_b10_rejects_old_cross_profile_expanded_deadline_and_malformed_types(self):
        live = approval("live-host-only", offline=False)
        capsule(live, "live-host-only", ID)
        with self.assertRaises(ValueError):
            capsule(live, "live-strict", ID)
        for update in ({"schema": 1}, {"schema": 2}, {"scope": "non-model"}, {"run_id": "b" * 32}, {"runs": True},
                       {"deadlines": DEADLINES | {"ready_ms": 5001}}, {"limits": LIMITS | {"gpu_physical_bound_bytes": 0}},
                       {"pins": {}}, {"source": SOURCE | {"main": "0" * 40}}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                capsule(live | update, "live-host-only", ID)
        live["fault"] = FAULT
        capsule(live, "live-host-only", ID)
        strict = approval("live-strict", offline=False)
        with self.assertRaises(ValueError):
            capsule(strict | {"fault": FAULT}, "live-strict", ID)
        tied = dict(live["pins"])
        tied[str(BINDING)] = "b" * 64
        with self.assertRaises(ValueError):
            capsule(live | {"pins": tied}, "live-host-only", ID)

    def test_b10_powershell_encoding_fixed_arguments_and_normal_defaults(self):
        for p in HERE.rglob("*.ps*1"):
            self.assertTrue(p.read_bytes().startswith(b"\xef\xbb\xbf"), p.name)
            self.assertNotRegex(p.read_text("utf-8-sig"), r"(?i)\$input\b", p.name)
        entry = (HERE / "Invoke-HipI3C3.ps1").read_text("utf-8-sig")
        pos = entry.index("$files = @(")
        end = entry.index(")", pos)
        import re
        self.assertEqual(tuple(re.findall(r"'([^']+)'", entry[pos:end])), TOOLS)
        approved = approval(offline=False)
        from pathlib import PureWindowsPath
        for key in approved["pins"]:
            stage_path = PureWindowsPath(key)
            if stage_path.is_relative_to(STAGING):
                relative = stage_path.relative_to(STAGING).as_posix()
                approved["pins"][key] = hashlib.sha256((HERE / relative).read_bytes()).hexdigest()
        cmd = remote_command(approved, "a" * 64)
        self.assertIn("StrictHostKeyChecking=yes", cmd)
        self.assertIn("-File", cmd)
        self.assertNotIn("-EncodedCommand", cmd)
        normal = (HERE / "standard/Monitor-Evox2RamDetail.ps1").read_text("utf-8-sig")
        for text in ("$IntervalMs = 250", "$nextFlush = $elapsed + 1000",
                     "if ($FlushEachSample -or $elapsed -ge $nextFlush)", "[switch]$FlushEachSample"):
            self.assertIn(text, normal)


    def test_b10_schema_and_staging_pin_requirements(self):
        import jsonschema
        schema = json.loads((HERE / "approval.schema.json").read_text())
        validator = jsonschema.Draft202012Validator(schema)
        for profile in ("synthetic-periodic", "live-host-only", "live-strict"):
            approved = approval(profile, offline=False)
            validator.validate(approved)
            with self.assertRaises(jsonschema.ValidationError):
                validator.validate(approved | {"schema": 1})

    def test_b10_expiry_and_scp_nonzero_no_automatic_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "expired.json"
            path.write_text(json.dumps(approval(offline=False) | {"expires_utc": 1}))
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            with patch("run_hip_i3_load.conduct") as run:
                with self.assertRaisesRegex(ValueError, "approval expired"):
                    controller(["synthetic-periodic", "--approval", str(path), "--approval-sha", digest, "--out-root", tmp])
                run.assert_not_called()
            raw = root / "raw"
            raw.mkdir()
            manifest = {name: {"sha256": "a"*64, "bytes": 14}
                        for name in ("supervisor.jsonl", "lifecycle.json", "provenance.json")}
            with patch("run_hip_i3_load.subprocess.run", return_value=subprocess.CompletedProcess([], 7)) as command:
                self.assertEqual(collect(ID, manifest, raw), 7)
                command.assert_called_once()


class RawTests(unittest.TestCase):
    def test_b07_incremental_utf8_crlf_quoted_newline_and_partial(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rows.csv"
            payload = '\ufeffkey,description\r\n1,"first\r\nélan ""more"""\r\n'.encode()
            split = payload.index("é".encode()) + 1
            path.write_bytes(payload[:split])
            tail = Tail(path)
            try:
                self.assertEqual(tail.poll(), [])
                with path.open("ab") as stream:
                    stream.write(payload[split:])
                [(row, origin)] = tail.poll(final=True)
                self.assertEqual(row, {"key": "1", "description": 'first\r\nélan "more"'})
                self.assertEqual(payload[origin["offset"]:origin["offset"] + origin["bytes"]], payload.split(b"\n", 1)[1])
                self.assertEqual(read_source(path, ("key", "description"))[0], (row, origin["row_sha256"]))
                self.assertIsNone(origin["flush_ms"])
            finally:
                tail.close()

    def test_b07_truncation_swap_duplicate_and_unterminated(self):
        for second in (b"a,b\n", b"a,b\na,b\n", b'a,b\n1,"unclosed\n'):
            with self.subTest(second=second), tempfile.TemporaryDirectory() as tmp:
                name = Path(tmp) / "r.csv"
                name.write_bytes(b"a,b\n1,2\n")
                tail = Tail(name)
                try:
                    self.assertEqual(len(tail.poll()), 1)
                    if second.startswith(b"a,b\na"):
                        with name.open("ab") as stream:
                            stream.write(second[4:])
                    else:
                        other = name.with_suffix(".tmp")
                        other.write_bytes(second)
                        other.replace(name)
                    with self.assertRaises(ValueError):
                        tail.poll(final=True)
                finally:
                    tail.close()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.csv"
            path.write_bytes(b'a,b\n1,"unclosed\n')
            tail = Tail(path)
            try:
                self.assertEqual(tail.poll(), [])
                with self.assertRaisesRegex(ValueError, "incomplete"):
                    tail.poll(final=True)
            finally:
                tail.close()

    def test_b05_clock_freshness_separates_capture_and_receive(self):
        row = normalize("ram", native_row(), live_clock(), approval("live-host-only"), CHILD, 20000)
        self.assertEqual(row["capture_lo_ms"], 19866)
        self.assertLess(row["capture_hi_ms"], 20000)
        with self.assertRaisesRegex(ValueError, "stale"):
            normalize("ram", native_row(StopwatchTicks="99000000"), live_clock(), approval("live-host-only"), CHILD, 20000)
        for key, value in (("frequency", 2), ("utc", UTC + 1000), ("qpc", 100_500_000), ("hi", 21000)):
            clock = live_clock()
            anchor = dict(lo=20050, hi=20050, qpc=100_050_000, frequency=1_000_000, utc=UTC + 150)
            anchor[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                clock.add(anchor)

    def test_b05_adlx_clock_and_missing_fields(self):
        normal = normalize("adlx", adlx_row(), live_clock(), approval("live-host-only"), CHILD, 20000)
        self.assertEqual(normal["values"], ADLX)
        for data in (adlx_row(adlx_timestamp_ms="15534"), adlx_row(adlx_timestamp_ms=str(UTC + 500)),
                     adlx_row(gpu_vram_mb=""), adlx_row(adlx_result="1"), adlx_row(gpu_name="Wrong GPU")):
            with self.assertRaises(ValueError):
                normalize("adlx", data, live_clock(), approval("live-host-only"), CHILD, 20000)

    def test_b06_independent_host_and_pid_wddm_without_zero_fill(self):
        host_values, _, _ = pdh(wddm_row(), "host", HARDWARE, None, live_clock())
        pid_values, _, _ = pdh(wddm_row(True), "pid", HARDWARE, CHILD, live_clock())
        self.assertNotIn("pid_dedicated", host_values)
        self.assertEqual(pid_values["pid_dedicated"], 0)
        row = wddm_row(True)
        for update in ({"PerfMonPidGpuStatus": "Partial"}, {"TargetPID": "223"},
                       {"TargetProcessStart": "2026-11-30T00:01:00.0000000Z"},
                       {"C3CounterEvidence": row["C3CounterEvidence"].replace(LUID, "luid_0x00000000_0x00001235")},
                       {"C3CounterEvidence": row["C3CounterEvidence"].replace('"status": 0', '"status": 2')}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                pdh(row | update, "pid", HARDWARE, CHILD, live_clock())
        with self.assertRaises(ValueError):
            normalize("ram", native_row("Running", PrivateBytes=""), live_clock(), approval("live-host-only"), CHILD, 20000)

    def test_b08_event_intervals_raw_event_ids_classification_and_wer(self):
        cursor = {"system": 10, "application": 20}
        row = event_batch()
        self.assertEqual(normalize_events(row, live_clock(), cursor, 20000)["proof"]["major"], [])
        for provider, level, event_id in (("Display", 2, 4101), ("WHEA-Logger", 4, 1),
                                          ("Kernel-Power", 4, 41), ("DxgKrnl", 2, 1),
                                          ("Resource-Exhaustion", 4, 1), ("BugCheck", 4, 1001)):
            raw = event_batch(event_xml(provider=provider, level=level, event_id=event_id))
            self.assertEqual(normalize_events(raw, live_clock(), cursor, 20000)["proof"]["major"], [["system", 11]])
        bad = event_batch(event_xml(record=12))
        with self.assertRaisesRegex(ValueError, "sequence"):
            normalize_events(bad, live_clock(), cursor, 20000)
        for update in ({"after": 9}, {"oldest": 11}, {"latest": 9}, {"latest": 11}):
            with self.assertRaises(ValueError):
                normalize_events(row | {"system": row["system"] | update}, live_clock(), cursor, 20000)
        app = dict(oldest=1, after=20, latest=21, xml=[event_xml(21, "Windows Error Reporting",
                   "Application", 4, 1001, "LiveKernelEvent")])
        self.assertEqual(normalize_events(row | {"application": app}, live_clock(), cursor, 20000)["proof"]["major"],
                         [["application", 21]])
        app["xml"] = [event_xml(21, "Windows Error Reporting", "Application", 4, 1001)]
        self.assertEqual(normalize_events(row | {"application": app}, live_clock(), cursor, 20000)["proof"]["major"],
                         [["application", 21]])

    def test_b07_manifest_fails_on_wrong_hash_and_new_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in COMMON_RAW:
                (root / name).write_bytes(b"fixture\n")
            expected = raw_manifest(root, COMMON_RAW)
            verify_c3_raw(root, expected)
            (root / "driver.jsonl").write_bytes(b"corrupt\n")
            with self.assertRaises(ValueError):
                verify_c3_raw(root, expected)
            (root / "extra").touch()
            with self.assertRaises(ValueError):
                verify_c3_raw(root, expected)


class LiveReplayMockTests(unittest.TestCase):
    def test_b07_offline_host_recovery_and_raw_evidence_reconstruction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            record = approval("live-host-only")
            bind = dict(adapter_luid=LUID, gpu_index=0, gpu_name="Radeon", method="adlx-pnp-setupapi-hip-wddm-v1",
                        pci_instance=PCI, adlx_sha256=ADLX_SHA, hip_bdf="0000:c5:00.0",
                        setupapi_bdf="0000:c5:00.0", wddm_bdf="0000:c5:00.0",
                        boot_filetime=CHILD[1])
            binding = json.dumps(bind).encode()
            record["hardware"]["binding_sha256"] = hashlib.sha256(binding).hexdigest()
            (root / "adapter-binding.json").write_bytes(binding)
            snapshot = {
                "Startup": {"LastBootUpTimeUtc": STAMP, "UptimeSource": "GetTickCount64", "UptimeSeconds": 10},
                "Memory": {"Available": 30 * GIB, "Commit": 8 * GIB, "CommitLimit": 128 * GIB},
                "PMode": {"Mode": "Performance", "MethodId": 2, "ProbeSucceeded": True},
                "EventCursors": {"System": {"Oldest": 1, "Latest": 10}, "Application": {"Oldest": 1, "Latest": 20}},
                "Conflicts": [],
            }
            names = {"ram":"ram-detail.csv", "host":"resources-host.csv", "adlx":"adlx.csv", "events":"events.jsonl"}
            held = {name: [i, CHILD[1] + i] for i, name in enumerate((*names, "pre", "post"), 100)}
            owner = [90, CHILD[1]]
            wrapper = [89, CHILD[1] - 1]
            for role, uptime in (("pre", 10), ("post", 70)):
                snapshot["Startup"]["UptimeSeconds"] = uptime
                snapshot["C3Audit"] = native_census(role, wrapper, owner, held[role],
                                                    held["events"] if role == "post" else None)
                (root / f"{role}.stdout.log").write_text(json.dumps(snapshot))
            exits = {name: {"identity": held.get(name, CHILD), "code":0} for name in (*names, "child", "pre", "post")}
            run = dict(child=CHILD, spawn_ms=24000, start_ms=25000, exit_ms=55000,
                       held=held, own=owner, wrapper=wrapper, exits=exits, refs={},
                       process_requests={k:{"ticks_ms":19500} for k in names})
            raw = {name:[] for name in names}
            anchors = []
            for tick in range(20000, 62251, 250):
                qpc = tick * 1000
                wall = UTC + tick
                stamp = (datetime(2026, 11, 30, tzinfo=timezone.utc) + timedelta(milliseconds=tick)).isoformat(
                    timespec="microseconds").replace("+00:00","0Z")
                anchors.append(dict(lo=tick, hi=tick, qpc=qpc, utc=wall, frequency=1_000_000))
                phase = "Post" if tick > 55000 else "Running" if tick > 24000 else "Pre"
                basic = native_row(phase, StopwatchTicks=str(qpc), C3CaptureEndQpc=str(qpc+5000))
                basic.update({k: basic.get(k, "") for k in ("WorkingSetBytes","PrivateBytes","VirtualBytes")})
                raw["ram"].append((len(anchors), basic))
                if tick % 2000 != 0:
                    continue
                pdh_data = wddm_row()
                counters = json.loads(pdh_data["C3CounterEvidence"])
                for c in counters:
                    c["utc"] = stamp
                pdh_data.update(C3CounterBeginQpc=str(qpc - 10000), C3CounterEndQpc=str(qpc + 10000),
                                C3CounterEvidence=json.dumps(counters), SampleIndex=str(1 + len(raw["host"])))
                raw["host"].append((len(anchors), pdh_data))
                raw["adlx"].append((len(anchors), adlx_row(adlx_timestamp_ms=str(tick), elapsed_ms=str(tick-20000))))
                raw["events"].append((len(anchors), event_batch() | dict(qpc_start=qpc, qpc_end=qpc + 5000)))
            evidence = []
            for name, samples in raw.items():
                path = root / names[name]
                with path.open("w", newline="", encoding="utf-8") as stream:
                    if name == "events":
                        for _, row in samples:
                            stream.write(json.dumps(row) + "\n")
                    else:
                        writer = csv.DictWriter(stream, samples[0][1])
                        writer.writeheader()
                        writer.writerows(row for _, row in samples)
                tail = Tail(path, csv_format=name != "events")
                try:
                    parsed = tail.poll(final=True)
                finally:
                    tail.close()
                for (index, _), (row, origin) in zip(samples, parsed, strict=True):
                    clock = Clock()
                    clock.add(anchors[index-1])
                    received = clock.last["hi"] + 50
                    origin.update(received_ms=received, visible_after_ms=received-100)
                    model = normalize_events(row, clock, {"system":10,"application":20}, received) if name == "events" else (
                        normalize(name, row, clock, record, CHILD, received))
                    evidence.append(dict(source=name, producer=held[name], anchor=index, **origin, **model, missing=None))
            (root / "clock.jsonl").write_text("".join(json.dumps(a) + "\n" for a in anchors))
            evidence.sort(key=lambda r:r["anchor"])
            proof = root / "monitor-evidence.jsonl"
            proof.write_text("".join(json.dumps(r) + "\n" for r in evidence))
            state = {"RunId": ID, "MonitorPid": held["ram"][0], "StopReason": "PostWindowComplete",
                     "TargetId": CHILD[0], "TargetStartUtc": STAMP, "Error": None, "AttachError": None,
                     "NativeFailures": 0, "ProcessFailures":0, "TotalSamples":len(raw["ram"]),
                     "StopwatchFrequency": anchors[0]["frequency"]}
            (root / "ram-monitor.json").write_text(json.dumps(state))
            counts, recovery = audit_live(root, record, run, 0)
            self.assertEqual(counts, {k:len(v) for k,v in raw.items()})
            self.assertTrue(all(all(item.values()) for item in recovery.values()))
            binding_path = root / "adapter-binding.json"
            wrong_boot = json.dumps(bind | {"boot_filetime": CHILD[1] - 1}).encode()
            binding_path.write_bytes(wrong_boot)
            record["hardware"]["binding_sha256"] = hashlib.sha256(wrong_boot).hexdigest()
            with self.assertRaisesRegex(ValueError, "different OS boot"):
                audit_live(root, record, run, 0)
            binding_path.write_bytes(binding)
            record["hardware"]["binding_sha256"] = hashlib.sha256(binding).hexdigest()
            evidence[1]["row_sha256"] = "b" * 64
            proof.write_text("".join(json.dumps(r) + "\n" for r in evidence))
            with self.assertRaisesRegex(ValueError, "hash"):
                audit_live(root, record, run, 0)


class GateTests(unittest.TestCase):
    def opened(self, profile="synthetic-periodic"):
        rows = []
        gate = Gate(approval(profile), lambda t, kind, **fields: rows.append((t, kind, fields)))
        gate.boot_deadline = 6000
        gate.renew(1000, 6000)
        return gate, rows

    def feed(self, gate, tick, name, values, **proof):
        gate.observed(tick, dict(source=name, capture_lo_ms=tick, capture_hi_ms=tick, received_ms=tick,
                                 values=values, proof=proof, index=tick, row_sha256="b" * 64, missing=None))

    def live_ready(self, profile):
        gate, rows = self.opened(profile)
        for tick in range(1000, 5001, 250):
            self.feed(gate, tick, "ram", RAM, phase="Pre")
            if tick % 1000 == 0:
                self.feed(gate, tick, "events", {}, major=[])
                self.feed(gate, tick, "host", {})
                self.feed(gate, tick, "adlx", ADLX, adlx_timestamp_ms=tick, elapsed_ms=tick)
        gate.reserve(5000)
        gate.hold(5001, CHILD)
        self.feed(gate, 5002, "ram", RAM, phase="Running", target=CHILD)
        return gate, rows

    def test_b02_host_only_and_strict_separate_start_requirements(self):
        gate, rows = self.live_ready("live-host-only")
        signals = []
        gate.permit(5003, CHILD, CHILD, signals.append)
        self.assertEqual(signals, ["heartbeat", "start"])
        self.assertFalse(any(kind == "sample" and row["source"] == "pid" for _, kind, row in rows))
        strict, _ = self.live_ready("live-strict")
        with self.assertRaisesRegex(ValueError, "all profile"):
            strict.permit(5003, CHILD, CHILD, signals.append)
        self.feed(strict, 5003, "pid", dict.fromkeys(MONITOR_KEYS["monitor"], 0), target=CHILD)
        strict.permit(5004, CHILD, CHILD, signals.append)
        self.assertEqual(signals, ["heartbeat", "start", "heartbeat", "start"])

    def test_b02_exact_ready_deadline_granularity(self):
        for delta in (-1, 0, 1):
            gate, _ = self.opened()
            check_at = 6000 + delta
            gate.phase, gate.child, gate.spawn_tick = "ready", CHILD, 1000
            gate.lease, gate.wall, gate.ready_deadline = 7000, 61000, 6000
            gate.samples = dict.fromkeys(gate.running_required, 5800)
            signals = []
            if delta < 0:
                gate.permit(check_at, CHILD, CHILD, signals.append)
                self.assertEqual(signals, ["heartbeat", "start"])
            else:
                with self.assertRaises(ValueError):
                    gate.permit(check_at, CHILD, CHILD, signals.append)
                self.assertEqual(signals, [])

    def test_b04_renewal_stale_sample_and_terminal_edges(self):
        gate, rows = self.opened()
        self.feed(gate, 1000, "ram", RAM)
        for tick in (2000, 2001):
            with self.assertRaisesRegex(ValueError, "after deadline"):
                self.feed(gate, tick, "ram", RAM)
        with self.assertRaises(ValueError):
            gate.renew(6000, 8000)
        gate.stop(2000, "stale", lambda _: None)
        with self.assertRaises(ValueError):
            self.feed(gate, 2001, "ram", RAM)
        with self.assertRaises(ValueError):
            gate.heartbeat(2001, lambda _: self.fail("late heartbeat"))
        self.assertFalse(any(kind == "heartbeat" for _, kind, _ in rows))

    def test_b06_worker_alive_but_update_stalled_and_adlx_repeated(self):
        gate, _ = self.live_ready("live-host-only")
        gate.renew(5100, 9000)
        gate.permit(5100, CHILD, CHILD, lambda _: None)
        self.assertRegex(gate.violation(6002, monitor_alive=True), "pid_ram,ram")
        gate, _ = self.live_ready("live-host-only")
        self.assertEqual(gate.violation(5003, monitor_alive=False), "monitor worker stopped")
        with self.assertRaisesRegex(ValueError, "ADLX timestamp"):
            self.feed(gate, 5004, "adlx", ADLX, adlx_timestamp_ms=5000, elapsed_ms=5001)


class FixtureTests(unittest.TestCase):
    def test_b03_check_b1_ready_identity_echo_bounds_partial_and_duplicates(self):
        cfg = driver_config(LIMITS, [111, CHILD[1] - 2])
        first, ready = driver_lines(cfg)
        self.assertEqual(checked_handshake((first, ready), cfg, CHILD, 100, 150), CHILD)
        for lines in (driver_lines(cfg, second_tick=151), driver_lines(cfg, ident=[223, CHILD[1]]),
                      driver_lines(cfg | {"schema": True}), (ready, first), (first, ready[:-1]),
                      (first, ready.replace(b'"seq":2', b'"seq":2,"seq":2')),
                      (first, ready.replace(b'"kind"', b'"unknown":0,"kind"'))):
            with self.assertRaises((ValueError, KeyError)):
                checked_handshake(lines, cfg, CHILD, 100, 150)

    def test_b03_model_preparer_full_charge_guard_preserved(self):
        from hip_i3_contract import ARENA, B1, MAIN, BASE, PRODUCT, MODULES
        directory = r"C:\stage"
        names = MODULES | {"evox2-model-load-diag.exe", "evox2-build.json", "fast-reference.json",
                           "monitor-llamaprocess.ps1", "monitor-evox2ramdetail.ps1",
                           "evox2-adlx-gpu-monitor.exe", "evox2.memory.psm1"}
        pins = {directory + "\\" + name: "a"*64 for name in names}
        reference = directory + r"\fast-reference.json"
        pins[reference] = B1["reference/fast-reference.json"]
        approval_v1 = dict(schema=1, scope="model", run_id=ID, runs=1, expires_utc=1, pins=pins, deadlines=DEADLINES,
            limits=LIMITS, model={"path": r"C:\archive\fixture.gguf", "size": 93484237760,
                                  "mtime_filetime_100ns": 1, "change_control": "pinned"})
        approval_v1.update(load_mode="none", expected_pmode="Performance",
            source=dict(main=MAIN, base=BASE, product=PRODUCT, build=MAIN, sdk="10.0.0", arch="gfx1151", device="ROCm0",
                        patch=B1["hip-i3b1.patch"], driver=B1["driver/model-load-diag.cpp"],
                        reference=B1["reference/fast-reference.json"], audit=B1["audit.py"]),
            bound_evidence=dict(gpu_physical_bound_bytes=None, gpu_nonlocal_bound_bytes="a"*64,
                                pinned_nonlocal_bound_bytes="a"*64, stop_latency="a"*64))
        output = "C:\\run\\" + ID
        args = (directory + r"\evox2-model-load-diag.exe", output + r"\driver.jsonl",
                output + r"\driver-config.json", reference)
        with self.assertRaisesRegex(ValueError, "capacity HOLD"):
            prepare_b1(approval_v1, "a"*64, "b"*64, [111, 1], 24*GIB, 10*GIB, *args)
        prepared = prepare_b1(approval_v1, "a"*64, "b"*64, [111, 1], ARENA + 4*GIB, 10*GIB, *args)
        self.assertEqual(prepared["argv"][-1], event_prefix(ID))
        self.assertEqual(prepared["config"]["gpu_physical_bound_bytes"], (1 << 64) - 1)

    def test_b03_partial_handshake_wait_and_oversize(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "driver.jsonl"
            first, second = driver_lines(driver_config(LIMITS, [111, CHILD[1] - 10]))
            path.write_bytes(first + second[:-1])
            cancel = threading.Event()
            waiting = Task(handshake, path, cancel)
            self.assertFalse(waiting.done())
            with path.open("ab") as stream:
                stream.write(second[-1:])
            waiting.thread.join(1)
            self.assertEqual(waiting.result, (first, second))
            path.write_bytes(b"a" * 32769)
            with self.assertRaisesRegex(ValueError, "oversized"):
                handshake(path, cancel)


class LifecycleTests(unittest.TestCase):
    class Process:
        pid = CHILD[0]

        def __init__(self):
            self.code = None

        def poll(self):
            return self.code

    def test_medium2_late_spawn_and_late_monitor_handles_not_lost(self):
        for role in ("child", "host"):
            with self.subTest(role=role), tempfile.TemporaryDirectory() as tmp:
                release = threading.Event()
                fake = self.Process()

                def spawn(*args, **kwargs):
                    if not release.wait(2):
                        raise TimeoutError("test spawn wait")
                    return fake

                def kill(process):
                    self.assertIs(process, fake)
                    fake.code = 125

                reports = []
                table = Processes(Path(tmp), lambda *args, **fields: reports.append((args, fields)),
                                  identity_reader=lambda _: CHILD, killer=kill, factory=spawn)
                table.launch(role, ["fixed-test-child"])
                self.assertIn(role, table.pending)
                self.assertEqual(table.adopt(1000), [])
                self.assertEqual(table.reap(1000), [])
                release.set()
                table.pending[role].thread.join(1)
                self.assertEqual(table.adopt(2000), [(role, CHILD)])
                table.force(role)
                self.assertEqual(table.reap(2001)[0][1]["code"], 125)
                self.assertFalse(table.pending or table.held)
                self.assertTrue(table.closed[role]["handle_closed"])

    def test_medium2_no_escalation_of_changed_identity_and_no_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = self.Process()
            table = Processes(Path(tmp), lambda *_args, **_kw: None,
                              identity_reader=lambda _: [CHILD[0], CHILD[1] + 1],
                              killer=lambda _: self.fail("mismatched process killed"))
            table.held["child"] = (fake, CHILD)
            with self.assertRaisesRegex(ValueError, "held identity"):
                table.force("child")
            table.force("child")
            self.assertIn("child", table.held)
            self.assertFalse(table.forced)

    def test_medium2_cleanup_confirms_late_child_and_fences_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = self.Process()
            release = threading.Event()
            directory = Path(tmp)
            run = Run.__new__(Run)
            run.timeline = []
            run.gate = Gate(approval(), run.emit)
            run.gate.boot_deadline = 2000
            run.gate.lease = 2000
            run.gate.phase = "ready"
            run.gate.spawn_tick, run.gate.ready_deadline, run.gate.wall = 1000, 6000, 61000
            run.gate.stop(1100, "timeout", lambda _: None)
            run.stop_tick, run.exit_tick, run.live, run.unconfirmed = 1100, None, False, False
            run.state = {}
            run.processes = Processes(directory, run.emit, identity_reader=lambda _: CHILD,
                killer=lambda p: setattr(p, "code", 125), factory=lambda *_a, **_kw: release.wait(1) and fake)
            run.processes.launch("child", ["local-fixture"])
            release.set()
            run.processes.pending["child"].thread.join(1)
            with patch("hip_i3_supervisor.now_ms", return_value=6100):
                run.stop_children({"child"}, 6200, 6100)
            self.assertIn("late_process", [e["kind"] for e in run.timeline])
            self.assertIn("terminate", [e["kind"] for e in run.timeline])
            self.assertIsNotNone(run.exit_tick)
            self.assertFalse(run.processes.pending or run.processes.held)
            with self.assertRaises(ValueError):
                run.gate.permit(6100, CHILD, CHILD, lambda _: self.fail("late start"))

    def test_medium2_blocking_io_deadline_keeps_unconfirmed(self):
        fake = self.Process()
        with tempfile.TemporaryDirectory() as tmp:
            run = Run.__new__(Run)
            run.timeline, run.unconfirmed = [], False
            run.processes = Processes(Path(tmp), run.emit)
            run.processes.held["host"] = (fake, CHILD)
            with patch("hip_i3_supervisor.now_ms", return_value=50):
                run.stop_children({"host"}, 50, 40)
            self.assertTrue(run.unconfirmed)
            self.assertIn("host", run.processes.held)
            self.assertEqual(run.timeline[-1]["kind"], "operator_required")

    def test_medium2_monitor_returned_after_stop_is_cleaned_without_signals(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = self.Process()
            run = Run.__new__(Run)
            run.timeline = []
            run.gate = Gate(approval("live-host-only"), run.emit)
            run.gate.stop(10, "fixture stop", lambda _: None)
            run.stop_tick, run.exit_tick, run.live, run.unconfirmed = 10, None, True, False
            run.state = {"workers": {}}
            run.processes = Processes(Path(tmp), run.emit, identity_reader=lambda _: CHILD,
                killer=lambda p: setattr(p, "code", 125), factory=lambda *_a, **_kw: fake)
            run.processes.launch("host", ["local-host-fixture"])
            run.processes.pending["host"].thread.join(1)
            with patch("hip_i3_supervisor.now_ms", return_value=5100):
                run.stop_children({"host"}, 5200, 5100)
            self.assertIn("late_process", [row["kind"] for row in run.timeline])
            self.assertEqual(run.processes.closed["host"]["code"], 125)
            self.assertFalse(run.processes.pending or run.processes.held)
            self.assertFalse(any(row["kind"] in ("start", "heartbeat") for row in run.timeline))

    def test_medium2_observer_queue_overflow_stops_worker(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            inbox = queue.Queue(1)
            stop, drained = threading.Event(), threading.Event()
            state = {"cursors": {"system": 10, "application": 20}, "workers": {"ram": [99, 100]}}
            origin = {"received_ms": 20000, "index": 1}
            def items(*_args, **_kwargs):
                return [(native_row(), origin), (native_row(), origin | {"index": 2})]
            with patch("hip_i3_c3_windows.make_clock_reader", return_value=lambda: live_clock().last), (
                 patch("hip_i3_c3_windows.Tail.poll", side_effect=items)):
                task = Task(observe, directory, approval("live-host-only"), inbox, stop, drained, state)
                task.thread.join(1)
            self.assertTrue(task.done())
            self.assertIsInstance(task.error, queue.Full)
            self.assertEqual(inbox.qsize(), 1)


class IntegrationTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "linux", "Linux-only synthetic transport fixture")
    def test_b09_full_30_second_fixture_and_tampered_independent_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            record = approval()
            cap = root / "approval.json"
            cap.write_text(json.dumps(record))
            digest = hashlib.sha256(cap.read_bytes()).hexdigest()
            command = [sys.executable, "-I", "-B", str(HERE / "hip_i3_supervisor.py"), "--mode", "synthetic-periodic",
                       "--run-id", ID, "--approval", str(cap), "--approval-sha", digest, "--offline-root", str(root)]
            code, manifest = conduct(command, ID, 40, root / "stderr", True)
            self.assertEqual(code, 0, (root / "stderr").read_text())
            manifest_file = root / "manifest.json"
            manifest_file.write_text(json.dumps(manifest))
            audit = subprocess.run([sys.executable, "-I", "-B", str(HERE / "audit_hip_i3_c3.py"),
                                    str(root / ID), str(cap), str(manifest_file), str(root / "result"),
                                    "--approval-sha", digest], capture_output=True)
            result = json.loads((root / "result").read_text())
            self.assertEqual(audit.returncode, 0, (audit.stderr, result))
            self.assertEqual(result["status"], "MOCK_PERIODIC_PASS")
            self.assertEqual(result["monitor_source"], "synthetic")
            self.assertGreaterEqual(result["renewals_after_start"], 5)
            self.assertGreaterEqual(result["heartbeat_consumed"], 6)
            repeated = subprocess.run(command, capture_output=True, timeout=3)
            self.assertEqual(repeated.returncode, 1)
            self.assertEqual(raw_manifest(root / ID, COMMON_RAW), manifest)
            print("C3-PERIODIC", json.dumps(result, sort_keys=True), flush=True)
            ledger = root / ID / "supervisor.jsonl"
            lines = [json.loads(line) for line in ledger.read_text().splitlines()]
            for mutate in ("late_sample", "bad_expiry", "wrong_identity"):
                tampered = deepcopy(lines)
                if mutate == "late_sample":
                    tampered[-1]["kind"] = "sample"
                elif mutate == "bad_expiry":
                    next(row for row in tampered if row["kind"] == "lease")["deadline_ms"] += 1
                else:
                    next(row for row in tampered if row["kind"] == "ready")["child"][1] += 1
                ledger.write_text("".join(json.dumps(row) + "\n" for row in tampered))
                self.assertEqual(replay(root / ID, record, digest, raw_manifest(root / ID, COMMON_RAW))["status"], "FAIL")
            ledger.write_text("".join(json.dumps(row) + "\n" for row in lines))
            lifecycle = root / ID / "lifecycle.json"
            state = json.loads(lifecycle.read_text())
            lifecycle.write_text(json.dumps(state | {"worker_pending": ["observer"], "unconfirmed": True}))
            self.assertEqual(replay(root / ID, record, digest, raw_manifest(root / ID, COMMON_RAW))["status"], "UNCONFIRMED")

    @unittest.skip("C3-C2/C3-D require separate approval and Windows hardware")
    def test_windows_live_worker_clock_pdh_adlx_event_and_recovery(self):
        pass


if __name__ == "__main__":
    unittest.main()
