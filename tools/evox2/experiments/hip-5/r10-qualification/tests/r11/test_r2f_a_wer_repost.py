"""Offline replay and fault-injection tests for R11D-2-R2F-A bounded known-WER repost classification."""
import copy
import csv
import json
import os
from pathlib import Path
import re
import sys
import unittest

TESTS_DIR = Path(__file__).resolve().parent
QUAL_DIR = TESTS_DIR.parents[1]
REPO_CANDIDATE = QUAL_DIR / "candidate-source"

if str(REPO_CANDIDATE / "live") not in sys.path:
    sys.path.insert(0, str(REPO_CANDIDATE / "live"))
if str(REPO_CANDIDATE / "r1") not in sys.path:
    sys.path.insert(0, str(REPO_CANDIDATE / "r1"))

import connect
from events import EventAudit, KNOWN_WER_REPOSTS
from supervisor import GAPS, GIB, Gate, Identity

R2E_EVIDENCE_DIR = Path(
    os.environ["R2E_EVIDENCE_DIR"]
    if "R2E_EVIDENCE_DIR" in os.environ
    else str(
        (QUAL_DIR.parents[7] if len(QUAL_DIR.parents) > 7 else QUAL_DIR)
        / "work/r12-save-20261210/extracted/HIP-5B-3B-R11D-2-R2E-REVIEW-20261210/evidence"
    )
)
R3B_TSV = Path(os.environ.get("R3B_TSV", str(QUAL_DIR / "evidence/r3b/wer-preboot-match.tsv")))


def _load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _make_gate(cursors):
    binding = {
        "boot": "boot-r2e",
        "adapter": "AMD Radeon(TM) 8060S Graphics",
        "segment": "local",
        "pmode": "Performance",
    }
    memory = {
        "arena": 1024,
        "device_required": 504684960,
        "host_required": 202461096,
        "device_runtime_reserve": 1024,
        "pool_reserve": 1024,
        "blas_reserve": 1024,
    }
    return Gate(memory, binding, cursors, 13036, 60000, lambda *_, **__: None)


def _feed_healthy_baseline(gate, now):
    gate.lease = now + 5000
    gate.sample(now, "ram", {"capture": now, "available": 40 * GIB, "commit": 10 * GIB, "limit": 128 * GIB})
    gate.sample(now, "gpu", {"capture": now, "boot": "boot-r2e", "adapter": "AMD Radeon(TM) 8060S Graphics",
                              "segment": "local", "budget": 100 * GIB, "usage": 1 * GIB, "hip_free": 90 * GIB,
                              "dedicated": 400 * 1024 * 1024, "shared": 64 * 1024 * 1024})
    gate.sample(now, "pmode", {"capture": now, "boot": "boot-r2e", "pmode": "Performance"})


class KnownWerRepostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.after_small = _load_json(R2E_EVIDENCE_DIR / "after-small-events.stdout")
        cls.conn_6294205 = _load_json(R2E_EVIDENCE_DIR / "small-runtime/connection/events-6294205.stdout")
        cls.conn_6295612 = _load_json(R2E_EVIDENCE_DIR / "small-runtime/connection/events-6295612.stdout")
        cls.hist_match = {row["record"]: row for row in _load_json(R2E_EVIDENCE_DIR / "wer-historical-match.json")}
        with R3B_TSV.open(encoding="utf-8") as f:
            cls.r3b_rows = {int(row["prior_record"]): row for row in csv.DictReader(f, delimiter="\t")}

    def _sample_wer_event(self, record_id=48293):
        for rec in self.after_small["channels"]["Application"]["records"]:
            if rec["record"] == record_id:
                return copy.deepcopy(rec)
        raise AssertionError(f"record {record_id} not found")

    def _wrap_delta(self, app_records=(), sys_records=(), app_before=48292, sys_before=73526):
        return {
            "System": {
                "before": sys_before,
                "after": sys_before + len(sys_records),
                "oldest": 34467,
                "status": "ok",
                "count": len(sys_records),
                "records": list(sys_records),
            },
            "Application": {
                "before": app_before,
                "after": app_before + len(app_records),
                "oldest": 29150,
                "status": "ok",
                "count": len(app_records),
                "records": list(app_records),
            },
        }

    def test_01_r2e_all_39_wer_reposts_match_r3b_and_classify_cleanly(self):
        audit = EventAudit({"System": 73526, "Application": 48291})
        labels = audit.ingest(self.after_small["channels"])
        tail = audit.finish()
        self.assertEqual(tail, [])
        self.assertEqual(audit.totals, {
            "safety_hold": 0,
            "perf_disturbance": 0,
            "allowed_info": 1,
            "known_wer_repost": 39,
        })
        self.assertFalse(audit.disturbed)
        self.assertEqual(len(labels), 40)
        self.assertEqual(labels[0]["record"], 48292)
        self.assertEqual(labels[0]["class"], "allowed_info")

        for row in labels[1:]:
            rid = row["record"]
            self.assertEqual(row["class"], "known_wer_repost")
            wer = row["wer"]
            self.assertEqual(wer["status"], "known_wer_repost")
            self.assertEqual(wer["matched_fields"], ["report_id", "store_path", "event_type", "p1"])
            hist = self.hist_match[rid]
            self.assertEqual(wer["prior_record"], hist["prior_record"])
            self.assertEqual(wer["prior_utc"], hist["prior_utc"])
            r3b = self.r3b_rows[hist["prior_record"]]
            self.assertEqual(wer["observed"]["report_id"], r3b["report_id"].lower())
            self.assertEqual(wer["observed"]["event_type"], r3b["event_type"])
            self.assertEqual(wer["observed"]["p1"], r3b["event_code"])

    def test_02_r2e_counterfactual_connection_and_gate_replay(self):
        cursors = {"System": 73526, "Application": 48291}
        conn = connect.Connection(cursors, modules_required=False, module_evidence_mode="internal-census-v1")
        gate = _make_gate(cursors)
        _feed_healthy_baseline(gate, 6294205)

        # Frame 1: 48292 (allowed_info)
        conn.observation(self.conn_6294205, 6294890)
        gate.sample(6294890, "events", self.conn_6294205)
        self.assertIsNone(gate.stop_tick)

        # Frame 2: 48293..48319 (27 known WER reposts observed during R2E recovery)
        conn.observation(self.conn_6295612, 6296310)
        gate.sample(6296310, "events", self.conn_6295612)
        self.assertIsNone(gate.stop_tick)
        self.assertEqual(conn.events.totals["known_wer_repost"], 27)
        self.assertEqual(gate.events.totals["known_wer_repost"], 27)
        self.assertEqual(gate.events.totals["safety_hold"], 0)

    def test_03_reject_report_id_only_match_with_different_store_path(self):
        ev = self._sample_wer_event(48293)
        old_store = "Kernel_1cc_e6db657458d93f2be1517cd37959f9dc593e640_00000000_b1a3e003-ca7e-402c-b943-bd974a9db701"
        new_store = "Kernel_1cc_000000000000000000000000000000000000000_00000000_b1a3e003-ca7e-402c-b943-bd974a9db701"
        ev["xml"] = ev["xml"].replace(old_store, new_store)
        ev["message"] = ev["message"].replace(old_store, new_store)

        audit = EventAudit({"System": 73526, "Application": 48292})
        rows = audit.ingest(self._wrap_delta(app_records=[ev]))
        self.assertEqual(rows[0]["class"], "safety_hold")
        self.assertEqual(rows[0]["wer"]["status"], "unproven_wer")

    def test_04_reject_store_path_only_match_with_different_report_id(self):
        ev = self._sample_wer_event(48293)
        old_rep = "b1a3e003-ca7e-402c-b943-bd974a9db701"
        new_rep = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
        # Replace only ReportId in XML and Report Id in message, keep StorePath unchanged.
        ev["xml"] = ev["xml"].replace(f"<Data Name='ReportId'>{old_rep}</Data>", f"<Data Name='ReportId'>{new_rep}</Data>")
        ev["message"] = ev["message"].replace(f"Report Id: {old_rep}", f"Report Id: {new_rep}")

        audit = EventAudit({"System": 73526, "Application": 48292})
        rows = audit.ingest(self._wrap_delta(app_records=[ev]))
        self.assertEqual(rows[0]["class"], "safety_hold")
        self.assertEqual(rows[0]["wer"]["status"], "unproven_wer")

    def test_05_reject_event_type_or_p1_mismatch(self):
        for field, xml_old, xml_new, msg_old, msg_new in (
            ("event_type", "<Data Name='EventName'>LiveKernelEvent</Data>", "<Data Name='EventName'>BlueScreen</Data>",
             "Event Name: LiveKernelEvent", "Event Name: BlueScreen"),
            ("p1", "<Data Name='P1'>1cc</Data>", "<Data Name='P1'>141</Data>",
             "P1: 1cc", "P1: 141"),
        ):
            with self.subTest(field=field):
                ev = self._sample_wer_event(48293)
                ev["xml"] = ev["xml"].replace(xml_old, xml_new, 1)
                ev["message"] = ev["message"].replace(msg_old, msg_new, 1)
                audit = EventAudit({"System": 73526, "Application": 48292})
                rows = audit.ingest(self._wrap_delta(app_records=[ev]))
                self.assertEqual(rows[0]["class"], "safety_hold")
                self.assertEqual(rows[0]["wer"]["status"], "unproven_wer")

    def test_06_reject_missing_required_identifiers(self):
        for case, mutator in (
            ("missing_xml", lambda e: e.pop("xml")),
            ("empty_report_id", lambda e: e.__setitem__("xml", e["xml"].replace(
                "<Data Name='ReportId'>b1a3e003-ca7e-402c-b943-bd974a9db701</Data>",
                "<Data Name='ReportId'></Data>"))),
            ("empty_p1_live_kernel", lambda e: e.__setitem__("xml", e["xml"].replace(
                "<Data Name='P1'>1cc</Data>", "<Data Name='P1'></Data>"))),
            ("empty_message", lambda e: e.__setitem__("message", "")),
        ):
            with self.subTest(case=case):
                ev = self._sample_wer_event(48293)
                mutator(ev)
                audit = EventAudit({"System": 73526, "Application": 48292})
                rows = audit.ingest(self._wrap_delta(app_records=[ev]))
                self.assertEqual(rows[0]["class"], "safety_hold")
                self.assertEqual(rows[0]["wer"]["status"], "indeterminate_wer")

    def test_07_reject_new_wer_without_historical_evidence(self):
        ev = self._sample_wer_event(48293)
        old_rep = "b1a3e003-ca7e-402c-b943-bd974a9db701"
        new_rep = "11111111-2222-4333-8444-555555555555"
        ev["xml"] = ev["xml"].replace(old_rep, new_rep)
        ev["message"] = ev["message"].replace(old_rep, new_rep)

        audit = EventAudit({"System": 73526, "Application": 48292})
        rows = audit.ingest(self._wrap_delta(app_records=[ev]))
        self.assertEqual(rows[0]["class"], "safety_hold")
        self.assertEqual(rows[0]["wer"]["status"], "new_wer")

    def test_08_reject_ambiguous_or_contradictory_baseline_or_payload(self):
        # Empty or duplicate baseline -> indeterminate_wer
        ev = self._sample_wer_event(48293)
        for bad_baseline in ((), [KNOWN_WER_REPOSTS[0], KNOWN_WER_REPOSTS[0]]):
            audit = EventAudit({"System": 73526, "Application": 48292}, known_wer=bad_baseline)
            rows = audit.ingest(self._wrap_delta(app_records=[ev]))
            self.assertEqual(rows[0]["class"], "safety_hold")
            self.assertEqual(rows[0]["wer"]["status"], "indeterminate_wer")

        # Contradiction between XML and message -> indeterminate_wer
        ev2 = self._sample_wer_event(48293)
        ev2["message"] = ev2["message"].replace("P1: 1cc", "P1: 999")
        audit2 = EventAudit({"System": 73526, "Application": 48292})
        rows2 = audit2.ingest(self._wrap_delta(app_records=[ev2]))
        self.assertEqual(rows2[0]["class"], "safety_hold")
        self.assertEqual(rows2[0]["wer"]["status"], "indeterminate_wer")

    def test_09_reject_incompatible_timestamp_channel_or_level(self):
        # Timestamp not strictly after prior_utc_ms
        ev = self._sample_wer_event(48293)
        ev["utc_ms"] = KNOWN_WER_REPOSTS[0]["prior_utc_ms"]
        ev["xml"] = re.sub(r"SystemTime='[^']+'", f"SystemTime='{KNOWN_WER_REPOSTS[0]['prior_utc']}'", ev["xml"])
        audit = EventAudit({"System": 73526, "Application": 48292})
        rows = audit.ingest(self._wrap_delta(app_records=[ev]))
        self.assertEqual(rows[0]["class"], "safety_hold")
        self.assertEqual(rows[0]["wer"]["status"], "indeterminate_wer")

        # Non-info level
        ev_lvl = self._sample_wer_event(48293)
        ev_lvl["level"] = 2
        rows_lvl = EventAudit({"System": 73526, "Application": 48292}).ingest(self._wrap_delta(app_records=[ev_lvl]))
        self.assertEqual(rows_lvl[0]["class"], "safety_hold")
        self.assertEqual(rows_lvl[0]["wer"]["status"], "indeterminate_wer")

    def test_10_reject_known_wer_mixed_with_new_wer_or_system_fault(self):
        known = self._sample_wer_event(48293)
        new_wer = self._sample_wer_event(48294)
        new_wer["record"] = 48294
        new_wer["xml"] = new_wer["xml"].replace("6261dfe5-2eff-488d-9c53-fd1358f38323", "99999999-8888-4777-8666-555555555555")
        new_wer["message"] = new_wer["message"].replace("6261dfe5-2eff-488d-9c53-fd1358f38323", "99999999-8888-4777-8666-555555555555")

        # Mixed with new WER -> Connection raises unqualified event
        frame = {"kind": "events", "capture": 1000, "channels": self._wrap_delta(app_records=[known, new_wer])}
        conn = connect.Connection({"System": 73526, "Application": 48292}, modules_required=False,
                                  module_evidence_mode="internal-census-v1")
        with self.assertRaisesRegex(ValueError, "unqualified event"):
            conn.observation(frame, 1010)

        # Mixed with System fault -> Gate latches unqualified event
        sys_fault = {
            "channel": "System", "record": 73527, "provider": "Display", "id": 4101, "level": 3,
            "message": "Display driver amdwddmg stopped responding", "package": "", "version": "",
            "correlation": "", "utc_ms": 1796832915000,
        }
        frame_sys = {"kind": "events", "capture": 1000,
                     "channels": self._wrap_delta(app_records=[known], sys_records=[sys_fault])}
        gate = _make_gate({"System": 73526, "Application": 48292})
        _feed_healthy_baseline(gate, 900)
        gate.sample(1000, "events", frame_sys)
        self.assertEqual(gate.state, "hold")
        self.assertEqual(gate.stop_reason, "unqualified event")

    def test_11_reject_wer_parse_failure_and_cursor_mismatch(self):
        ev_bad_xml = self._sample_wer_event(48293)
        ev_bad_xml["xml"] = "<Event><broken"
        rows = EventAudit({"System": 73526, "Application": 48292}).ingest(self._wrap_delta(app_records=[ev_bad_xml]))
        self.assertEqual(rows[0]["class"], "safety_hold")
        self.assertEqual(rows[0]["wer"]["status"], "indeterminate_wer")

        bad_delta = self._wrap_delta(app_records=[self._sample_wer_event(48293)])
        bad_delta["Application"]["count"] = 2
        with self.assertRaisesRegex(ValueError, "cursor, query, or raw count disagreement"):
            EventAudit({"System": 73526, "Application": 48292}).ingest(bad_delta)

    def test_12_independent_safety_violations_still_hold_despite_known_wer_repost(self):
        gate = _make_gate({"System": 73526, "Application": 48291})
        _feed_healthy_baseline(gate, 6296300)
        gate.sample(6296305, "events", self.conn_6294205)
        gate.sample(6296310, "events", self.conn_6295612)
        self.assertIsNone(gate.stop_tick)
        # Presence competitor must still reject admit despite known WER reposts.
        with self.assertRaisesRegex(ValueError, "preflight occupancy or event unresolved"):
            gate.admit(6296320, {"capture": 6296320, "competitors": [{"pid": 999}], "named_events": []})
        # Clean admit succeeds, then independent RAM floor violation must latch!
        gate.admit(6296320, {"capture": 6296320, "competitors": [], "named_events": []})
        gate.sample(6296400, "ram", {"capture": 6296400, "available": 1 * GIB, "commit": 10 * GIB, "limit": 128 * GIB})
        self.assertIsNotNone(gate.stop_tick)
        self.assertEqual(gate.stop_reason, "RAM floor")


if __name__ == "__main__":
    unittest.main()
