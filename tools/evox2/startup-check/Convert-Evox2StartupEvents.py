#!/usr/bin/env python3
"""Convert startup-check event JSONL outputs to the raw JSONL format expected by classify-inter-run.py.

Validates completeness of both System and Application channels before writing output
atomically (refuses partial/incomplete/truncated/gap/rewound event captures).
"""

import argparse
import json
from pathlib import Path


def validate_channel_meta(ch_name: str, meta: dict, records: list):
    if not meta:
        raise ValueError(f"Missing cursor metadata for {ch_name}")
    if meta.get("status") != "ok":
        raise ValueError(f"{ch_name} status is {meta.get('status')!r} (expected 'ok')")
    if not meta.get("is_complete_clean_delta"):
        raise ValueError(f"{ch_name} is_complete_clean_delta is False")
    if meta.get("count_mismatch"):
        raise ValueError(f"{ch_name} count_mismatch is True")
    if meta.get("gap_detected"):
        raise ValueError(f"{ch_name} gap_detected is True")
    if meta.get("new_during_read", 0) != 0:
        raise ValueError(f"{ch_name} had new_during_read={meta.get('new_during_read')}")
    if len(records) != meta.get("count"):
        raise ValueError(f"{ch_name} JSONL record count ({len(records)}) != metadata count ({meta.get('count')})")
    if meta.get("expected_count") is not None and len(records) != meta.get("expected_count"):
        raise ValueError(f"{ch_name} JSONL record count ({len(records)}) != expected_count ({meta.get('expected_count')})")


def convert_events(startup_dir: Path, output_raw_jsonl: Path):
    cursors_path = startup_dir / "events-cursors.json"
    sys_path = startup_dir / "events-system.jsonl"
    app_path = startup_dir / "events-application.jsonl"
    for req in (cursors_path, sys_path, app_path):
        if not req.is_file():
            raise FileNotFoundError(f"Required event artifact missing: {req}")

    cursors_doc = json.loads(cursors_path.read_text(encoding="utf-8"))
    all_records = []
    for ch_name, path in (("System", sys_path), ("Application", app_path)):
        ch_records = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            ev = json.loads(line)
            if ev.get("xml_status") != "ok" or not ev.get("xml"):
                raise ValueError(f"Incomplete XML in {ch_name} record {ev.get('record')}")
            if ev.get("msg_status") not in ("ok", None):
                raise ValueError(f"Incomplete/truncated message ({ev.get('msg_status')}) in {ch_name} record {ev.get('record')}")
            ch_records.append(ev)
        validate_channel_meta(ch_name, cursors_doc.get(ch_name), ch_records)
        all_records.extend(ch_records)

    end_cursors = {
        "System": cursors_doc["System"]["observed_end_cursor"],
        "Application": cursors_doc["Application"]["observed_end_cursor"],
    }

    tmp_out = output_raw_jsonl.with_suffix(output_raw_jsonl.suffix + ".tmp")
    try:
        with tmp_out.open("w", encoding="utf-8") as out:
            for ev in all_records:
                out.write(json.dumps({"kind": "event", "data": ev}, ensure_ascii=False) + "\n")
            out.write(json.dumps({"kind": "cursors", "data": end_cursors}, ensure_ascii=False) + "\n")
        tmp_out.replace(output_raw_jsonl)
    except Exception:
        if tmp_out.exists():
            tmp_out.unlink()
        raise
    return len(all_records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--startup-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    n = convert_events(args.startup_dir, args.output)
    print(f"Converted {n} events to {args.output}")


if __name__ == "__main__":
    main()
