"""Apply the candidate audit to a bounded, read-only Windows log export."""
from collections import Counter
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root.parent / "candidate-source/r1"))
from events import EVENT_NS, EventAudit, _parse_iso_utc_ms

ns = {"e": EVENT_NS}
initial = {"System": 73526, "Application": 48331}
ends = {"System": 73759, "Application": 48512}
channels = {}
metadata = {}
for channel, before in initial.items():
    rows = []
    tree = ET.fromstring((root / f"delta-{channel}-en.xml").read_bytes())
    oldest_tree = ET.fromstring((root / f"oldest-{channel}.xml").read_bytes())
    oldest = int(oldest_tree.findtext(".//e:EventRecordID", namespaces=ns))
    for event in tree:
        system = event.find("e:System", ns)
        record = int(system.findtext("e:EventRecordID", namespaces=ns))
        title_nodes = [node for node in event.iter(f"{{{EVENT_NS}}}Data")
                       if node.get("Name") in ("updateTitle", "UpdateTitle")]
        title = (title_nodes[0].text or "") if len(title_nodes) == 1 else ""
        version = re.search(r"(?<![\d.])\d+\.\d+\.\d+(?:\.\d+)?(?![\d.])", title)
        is_defender = version and re.search(r"\bMicrosoft Defender\b", title, re.I) and re.search(r"\bKB2267602\b", title, re.I)
        row = {
            "record": record,
            "channel": system.findtext("e:Channel", namespaces=ns),
            "provider": system.find("e:Provider", ns).get("Name"),
            "id": int(system.findtext("e:EventID", namespaces=ns)),
            "level": int(system.findtext("e:Level", namespaces=ns)),
            "utc_ms": _parse_iso_utc_ms(system.find("e:TimeCreated", ns).get("SystemTime")),
            "correlation": system.find("e:Correlation", ns).get("ActivityID", ""),
            "message": event.findtext("e:RenderingInfo/e:Message", default="", namespaces=ns),
            "package": "KB2267602" if is_defender else "",
            "version": version.group() if is_defender else "",
            "xml": ET.tostring(event, encoding="unicode"),
        }
        rows.append(row)
        metadata[channel, record] = {key: row[key] for key in ("provider", "id", "level", "utc_ms")}
    rows.sort(key=lambda row: row["record"])
    channels[channel] = {"before": before, "after": ends[channel], "oldest": oldest, "status": "ok",
                         "count": len(rows), "records": rows}

audit = EventAudit(initial)
classes = audit.ingest(channels)
classes.extend(audit.finish())
for item in classes:
    item.update(metadata[item["channel"], item["record"]])
summary = {
    "before": initial,
    "after": audit.cursors,
    "source": "bounded event export with en-US rendering, evaluated offline; cursor continuity verified against both saved endpoints",
    "totals": audit.totals,
    "by_channel": {channel: dict(Counter(row["class"] for row in classes if row["channel"] == channel))
                   for channel in initial},
    "wer": dict(Counter(row["wer"]["status"] for row in classes if "wer" in row)),
    "records": classes,
}
(root / "delta-classification.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
print(json.dumps({key: value for key, value in summary.items() if key != "records"}, indent=2))
