import json
from pathlib import Path
import sys

from events import EventAudit

audit = EventAudit({"System": 72159, "Application": 47208})
frame = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
audit.ingest(frame["channels"])
audit.finish()
print(json.dumps(audit.totals))
raise SystemExit(1 if audit.totals["safety_hold"] else 0)
