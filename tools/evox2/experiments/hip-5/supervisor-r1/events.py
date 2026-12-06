"""R2 application allowlist and strict two-channel delta replay."""
import re

CHANNELS = ("System", "Application")
COUNTS = ("safety_hold", "perf_disturbance", "allowed_info")
WU = "Microsoft-Windows-WindowsUpdateClient"


def allowed_application(event):
    # Port of Get-Evox2AllowedAppReason in hip4c4_r2_phase_b.py.
    if event["channel"] != "Application" or event["level"] != 4 or not event["message"].strip():
        return False
    provider, code, msg = (event[k] for k in ("provider", "id", "message"))
    if provider == "Microsoft-Windows-Security-SPP":
        if code == 16384:
            return bool(re.fullmatch(r"Successfully scheduled Software Protection service for re-?start at .+\. Reason: RulesEngine\.",
                                     msg, re.I) or ("rulesengine" in msg.lower() and
                                     re.search(r"ソフトウェア保護サービス.*再起動をスケジュールしました", msg)))
        return code == 16394 and msg == "Offline downlevel migration succeeded."
    return (provider == "SecurityCenter" and code == 15 and
            msg == "Updated Windows Defender status successfully to SECURITY_PRODUCT_STATE_ON.")


def classify(event):
    if allowed_application(event):
        return "allowed_info"
    if (event["channel"] == "System" and event["provider"] == WU and event["level"] == 4 and
            event["id"] in (44, 43, 19) and event["package"] == "KB2267602" and
            re.fullmatch(r"\d+\.\d+\.\d+(?:\.\d+)?", event["version"]) and
            re.search(r"KB2267602|Microsoft Defender", event["message"], re.I) and
            not any(k.upper() != "KB2267602" for k in re.findall(r"\bKB\d+\b", event["message"], re.I))):
        return "defender_pending"
    return "safety_hold"


class EventAudit:
    def __init__(self, initial):
        if set(initial) != set(CHANNELS) or any(type(v) is not int or v <= 0 for v in initial.values()):
            raise ValueError("invalid initial event cursor")
        self.cursors = initial.copy()
        self.initial_sum = sum(initial.values())
        self.totals = dict.fromkeys(COUNTS, 0)
        self.pending = []
        self.disturbed = False

    def ingest(self, channels):
        if set(channels) != set(CHANNELS):
            raise ValueError("missing event channel")
        new_cursors = {}
        records = []
        for channel in CHANNELS:
            data = channels[channel]
            before, after, oldest = (data[k] for k in ("before", "after", "oldest"))
            if (data["status"] != "ok" or any(type(v) is not int for v in (before, after, oldest, data["count"])) or
                    not 0 < oldest <= before == self.cursors[channel] <= after or
                    data["count"] != len(data["records"]) or after - before != data["count"]):
                raise ValueError(f"{channel} cursor, query, or raw count disagreement")
            for number, event in enumerate(data["records"], before + 1):
                if (event["channel"] != channel or type(event["record"]) is not int or event["record"] != number or
                        any(type(event[k]) is not int or event[k] < 0 for k in ("id", "level", "utc_ms")) or
                        any(not isinstance(event[k], str) for k in ("provider", "message", "package", "version", "correlation"))):
                    raise ValueError(f"{channel} malformed, duplicate or missing event")
                records.append(event)
            new_cursors[channel] = after
        self.cursors = new_cursors
        classified = []
        for event in records:
            label = classify(event)
            if label == "defender_pending":
                prior = self.pending
                if (event["id"] == 44 and not prior) or (prior and event["id"] == (43 if len(prior) == 1 else 19)
                        and all(event[k] == prior[0][k] for k in ("package", "version", "correlation"))
                        and event["utc_ms"] >= prior[-1]["utc_ms"]):
                    prior.append(event)
                    if len(prior) != 3:
                        continue
                    classified.extend((row, "perf_disturbance") for row in prior)
                    self.pending = []
                    self.disturbed = True
                    continue
                classified.extend((row, "safety_hold") for row in prior)
                self.pending = []
                label = "safety_hold"
            elif event["channel"] == "System" and self.pending:
                classified.extend((row, "safety_hold") for row in self.pending)
                self.pending = []
            classified.append((event, label))
        return self.count(classified)

    def finish(self):
        rows = self.count([(row, "safety_hold") for row in self.pending])
        self.pending = []
        if sum(self.totals.values()) != sum(self.cursors.values()) - self.initial_sum:
            raise ValueError("classified count differs from raw cursor delta")
        return rows

    def count(self, rows):
        for _, label in rows:
            self.totals[label] += 1
        return [{"channel": event["channel"], "record": event["record"], "class": label}
                for event, label in rows]
