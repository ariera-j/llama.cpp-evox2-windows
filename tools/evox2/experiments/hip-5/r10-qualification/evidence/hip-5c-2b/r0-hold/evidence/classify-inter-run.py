"""Reproduce the saved EventAudit classification for the controller's event snapshot."""

import argparse
import csv
import hashlib
import importlib.util
import json
import re
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("snapshot", type=Path)
parser.add_argument("classifier", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()

expected = "89644998389b4fad39dd1678d8630cb192ec86390ed547ad806b7fb1a57ac44d"
if hashlib.sha256(args.classifier.read_bytes()).hexdigest() != expected:
    raise SystemExit("Existing events.py pin mismatch")
spec = importlib.util.spec_from_file_location("pinned_events", args.classifier)
events = importlib.util.module_from_spec(spec)
spec.loader.exec_module(events)

initial = {"System": 73783, "Application": 48568}
rows = {channel: [] for channel in initial}
ends = None
with args.snapshot.open(encoding="utf-8") as source:
    for line in source:
        item = json.loads(line)
        if item["kind"] == "cursors":
            ends = item["data"]
        if item["kind"] != "event":
            continue
        row = item["data"]
        node = ElementTree.fromstring(row["xml"])
        data_nodes = node.findall(".//{*}Data")
        titles = [data.text or "" for data in data_nodes
                  if data.get("Name") in {"updateTitle", "UpdateTitle"}]
        title = titles[0] if len(titles) == 1 else ""
        row["update_guid"] = next((data.text or "" for data in data_nodes if data.get("Name") == "updateGuid"), "")
        row["update_revision"] = next((data.text or "" for data in data_nodes if data.get("Name") == "updateRevisionNumber"), "")
        row.update(message=row["message"] or "", package="", version="", update_title=title)
        version = re.search(r"(?<![\d.])\d+\.\d+\.\d+(?:\.\d+)?(?![\d.])", title)
        if version and re.search(r"\bMicrosoft Defender\b", title, re.I) and re.search(r"\bKB2267602\b", title, re.I):
            row.update(package="KB2267602", version=version[0])
        activity = node.find("./{*}System/{*}Correlation")
        row["correlation"] = activity.get("ActivityID", "") if activity is not None else ""
        row["utc_ms"] = round(datetime.fromisoformat(row["utc"].replace("Z", "+00:00")).timestamp() * 1000)
        rows[row["channel"]].append(row)

if ends is None:
    raise SystemExit("Snapshot has no end cursors")
channels = {
    name: dict(before=cursor, after=ends[name], oldest=cursor, status="ok",
               count=len(rows[name]), records=rows[name])
    for name, cursor in initial.items()
}
audit = events.EventAudit(initial)
classified = audit.ingest(channels) + audit.finish()
raw = {(row["channel"], row["record"]): row for group in rows.values() for row in group}

with args.output.open("w", encoding="utf-8", newline="") as target:
    fields = ["channel", "record", "utc", "provider", "event_id", "level", "strict_class",
              "wer_status", "prior_record", "update_title", "update_guid", "update_revision", "message"]
    writer = csv.DictWriter(target, fieldnames=fields, dialect="excel-tab")
    writer.writeheader()
    for item in classified:
        row = raw[item["channel"], item["record"]]
        wer = item.get("wer", {})
        # Preserve full event text in the restricted source snapshot.
        writer.writerow(dict(channel=item["channel"], record=item["record"], utc=row["utc"],
                             provider=row["provider"], event_id=row["id"], level=row["level"],
                             strict_class=item["class"], wer_status=wer.get("classification", wer.get("status")),
                             prior_record=wer.get("prior_record"), update_title=row["update_title"],
                             update_guid=row["update_guid"], update_revision=row["update_revision"],
                             message=" ".join(row["message"].split())))

print(json.dumps(dict(cursors=ends, totals=audit.totals, wer_audits=audit.wer_audits),
                 ensure_ascii=False, indent=2))
