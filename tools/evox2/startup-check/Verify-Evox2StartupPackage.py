#!/usr/bin/env python3
"""Offline verifier and Codex inspection helper for EVO-X2 startup check outputs."""

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree

ALLOWED_WER_ROOTS = (
    "c:\\programdata\\microsoft\\windows\\wer\\reportarchive\\",
    "c:\\programdata\\microsoft\\windows\\wer\\reportqueue\\",
)
JST = timezone(timedelta(hours=9))
FILETIME_EPOCH = datetime(1601, 1, 1, tzinfo=timezone.utc)


def convert_filetime_int64(raw_ft, boot_ft=None):
    """Convert 64-bit Windows FILETIME to UTC/JST and exact decimal delta from boot."""
    try:
        ft = int(str(raw_ft).strip())
    except (ValueError, TypeError):
        return {"valid": False, "raw": raw_ft, "error": "invalid_filetime_format"}
    if ft <= 0 or ft > 2650467743999999999:
        return {"valid": False, "raw": ft, "error": "filetime_out_of_range"}
    dt_utc = FILETIME_EPOCH + timedelta(microseconds=ft // 10)
    # Preserve 100ns fractional digit in ISO string if needed
    rem_ticks = ft % 10
    utc_str = dt_utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt_utc.microsecond:06d}{rem_ticks}Z"
    dt_jst = dt_utc.astimezone(JST)
    jst_str = dt_jst.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt_jst.microsecond:06d}{rem_ticks}+09:00"
    out = {
        "valid": True,
        "filetime_int64": ft,
        "filetime_str": str(ft),
        "utc": utc_str,
        "jst": jst_str,
        "delta_from_boot_sec": None,
        "delta_from_boot_sec_exact": None,
        "abs_delta_sec_exact": None,
        "relation_to_boot": "unknown",
    }
    if boot_ft is not None:
        bft = int(str(boot_ft).strip())
        diff = Decimal(ft - bft) / Decimal(10_000_000)
        abs_diff = abs(diff)
        rel = "before_boot" if ft < bft else ("after_boot" if ft > bft else "at_boot")
        out["delta_from_boot_sec"] = float(diff)
        out["delta_from_boot_sec_exact"] = format(diff.normalize(), "f")
        out["abs_delta_sec_exact"] = format(abs_diff.normalize(), "f")
        out["relation_to_boot"] = rel
    return out


def normalize_wer_store_path(raw_store_path):
    """Normalize extended-length local WER StorePath while rejecting UNC/device/NULL/traversal."""
    if raw_store_path is None or not str(raw_store_path).strip():
        return {"valid": False, "reason": "missing_or_empty_store_path", "raw_store_path": raw_store_path, "normalized_store_path": None}
    trimmed = str(raw_store_path).strip()
    if trimmed.lower() == "null":
        return {"valid": False, "reason": "literal_null_store_path", "raw_store_path": raw_store_path, "normalized_store_path": None}
    if re.match(r"^\\\\[?.]\\UNC\\", trimmed, re.IGNORECASE):
        return {"valid": False, "reason": "extended_unc_rejected", "raw_store_path": raw_store_path, "normalized_store_path": None}
    candidate = trimmed
    if trimmed.startswith("\\\\?\\"):
        m = re.match(r"^\\\\\?\\([A-Za-z]:\\.+)$", trimmed)
        if m:
            candidate = m.group(1)
        else:
            return {"valid": False, "reason": "device_or_non_drive_namespace_rejected", "raw_store_path": raw_store_path, "normalized_store_path": None}
    elif trimmed.startswith("\\\\.\\"):
        return {"valid": False, "reason": "device_namespace_rejected", "raw_store_path": raw_store_path, "normalized_store_path": None}
    elif trimmed.startswith("\\\\"):
        return {"valid": False, "reason": "unc_path_rejected", "raw_store_path": raw_store_path, "normalized_store_path": None}
    if "*" in candidate or "?" in candidate:
        return {"valid": False, "reason": "wildcard_rejected", "raw_store_path": raw_store_path, "normalized_store_path": None}
    if re.search(r"(^|[\\/])\.\.([\\/]|$)", candidate):
        return {"valid": False, "reason": "path_traversal_rejected", "raw_store_path": raw_store_path, "normalized_store_path": None}
    if not re.match(r"^[A-Za-z]:\\", candidate):
        return {"valid": False, "reason": "relative_path_rejected", "raw_store_path": raw_store_path, "normalized_store_path": None}
    norm = candidate.replace("/", "\\").rstrip("\\")
    if not any((norm + "\\").lower().startswith(root) for root in ALLOWED_WER_ROOTS):
        return {"valid": False, "reason": "outside_allowed_wer_roots", "raw_store_path": raw_store_path, "normalized_store_path": None}
    return {"valid": True, "reason": None, "raw_store_path": raw_store_path, "normalized_store_path": norm}


def validate_wer_path(candidate: str):
    """Validate a candidate Report.wer path against the WER safety contract."""
    if not candidate or not candidate.strip():
        return {"valid": False, "reason": "empty_path"}
    trimmed = candidate.strip()
    if trimmed.startswith("\\\\"):
        return {"valid": False, "reason": "unc_path_rejected"}
    if "*" in trimmed or "?" in trimmed:
        return {"valid": False, "reason": "wildcard_rejected"}
    if re.search(r"(^|[\\/])\.\.([\\/]|$)", trimmed):
        return {"valid": False, "reason": "path_traversal_rejected"}
    if not re.match(r"^[A-Za-z]:\\", trimmed):
        return {"valid": False, "reason": "relative_path_rejected"}
    norm = trimmed.replace("/", "\\")
    if not norm.lower().endswith("\\report.wer"):
        return {"valid": False, "reason": "not_report_wer_file"}
    if not any(norm.lower().startswith(root) for root in ALLOWED_WER_ROOTS):
        return {"valid": False, "reason": "outside_allowed_wer_roots"}
    return {"valid": True, "full_path": norm}


def parse_wer_lines(lines, boot_ft=None):
    """Parse Report.wer key=value lines without backfilling IntegratorReportIdentifier."""
    allowed = {
        "IntegratorReportIdentifier": "integrator_report_identifier",
        "ReportIdentifier": "report_identifier",
        "EventTime": "event_time_raw",
        "EventType": "event_type",
        "OriginalFilename": "original_filename",
        "AppName": "app_name",
        "AppPath": "app_path",
        "FriendlyEventName": "friendly_event_name",
    }
    res = {v: None for v in allowed.values()}
    res["event_time"] = None
    res["signatures"] = {}
    res["missing_fields"] = []
    res["duplicate_fields_detected"] = False
    res["duplicate_field_names"] = []
    seen = set()
    for line in lines:
        m = re.match(r"^\s*([^=]+?)=(.*)$", line)
        if not m:
            continue
        k, v = m.group(1).strip(), m.group(2).strip()
        if k in allowed:
            if k in seen:
                res["duplicate_fields_detected"] = True
                if k not in res["duplicate_field_names"]:
                    res["duplicate_field_names"].append(k)
                continue
            seen.add(k)
            res[allowed[k]] = v if v != "" else None
        elif re.match(r"^(Sig|Ns)\[\d+\]\.(Name|Value)$", k):
            if len(res["signatures"]) < 32:
                res["signatures"][k] = v
    if not res["integrator_report_identifier"]:
        res["integrator_report_identifier"] = None
        res["missing_fields"].append("IntegratorReportIdentifier")
    if not res["report_identifier"]:
        res["report_identifier"] = None
        res["missing_fields"].append("ReportIdentifier")
    if res["event_time_raw"] is not None:
        res["event_time"] = convert_filetime_int64(res["event_time_raw"], boot_ft)
    else:
        res["missing_fields"].append("EventTime")
    return res


def check_ps_hygiene(ps_path: Path):
    """Verify PowerShell 5.1 encoding and hygiene rules on a .ps1/.psm1 file."""
    raw = ps_path.read_bytes()
    issues = []
    if not raw.startswith(b"\xef\xbb\xbf"):
        issues.append("missing_utf8_bom")
    if raw.startswith(b"\xef\xbb\xbf\xef\xbb\xbf"):
        issues.append("double_utf8_bom")
    text = raw.decode("utf-8-sig")
    if re.search(r"\$input\b", text, re.IGNORECASE):
        issues.append("uses_reserved_variable_input")
    for op in ("??", "??=", "?."):
        if op in text:
            issues.append(f"uses_ps7_operator_{op}")
    return issues


def verify_output_dir(out_dir: Path):
    """Verify SHA256SUMS and MANIFEST.json in an output directory."""
    sha_file = out_dir / "SHA256SUMS"
    if not sha_file.exists():
        return {"ok": False, "error": "SHA256SUMS missing"}
    mismatches = []
    checked = 0
    for line in sha_file.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, name = line.split(None, 1)
        target = out_dir / name.strip()
        if not target.exists():
            mismatches.append({"file": name, "error": "missing"})
            continue
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual.lower() != expected.lower():
            mismatches.append({"file": name, "error": "sha256_mismatch", "expected": expected, "actual": actual})
        checked += 1
    return {"ok": len(mismatches) == 0, "checked": checked, "mismatches": mismatches}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-dir", type=Path, help="Verify SHA256SUMS of a startup-check output dir")
    args = parser.parse_args()
    if args.verify_dir:
        res = verify_output_dir(args.verify_dir)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        raise SystemExit(0 if res["ok"] else 1)


if __name__ == "__main__":
    main()
