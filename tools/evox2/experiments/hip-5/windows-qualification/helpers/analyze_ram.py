"""Pair native RAM samples with the nearest existing reader samples."""
import argparse
import json
from pathlib import Path


def analyze(path):
    prefix, reference = path.read_text(encoding="utf-8").split("BEGIN reference.json\n")
    native = [json.loads(line) for line in prefix.splitlines()[1:] if line.strip()]
    standard = json.loads(reference)
    assert len(native) == len(standard) == 25
    keys = ("available", "commit", "limit")
    pairs = []
    for row in native:
        ref = min(standard, key=lambda item: abs(item["before"] + item["after"] - 2*row["capture"]))
        pairs.append({"native_capture":row["capture"],"reference_before":ref["before"],"reference_after":ref["after"],
                      "bracket_gap_ms":max(ref["before"]-row["capture"], row["capture"]-ref["after"], 0),
                      "native_minus_standard_bytes":{k:row[k]-ref[k] for k in keys}})
    intervals=[b["capture"]-a["capture"] for a,b in zip(native,native[1:])]
    result=dict(n=len(native), page_sizes=sorted({r["page_size"] for r in native}),
                interval_ms=[min(intervals),max(intervals)],
                capture_to_receipt_ms=max(r["received_ms"]-r["capture"] for r in native),
                receipt_to_qpc_ms=max(abs(r["qpc_ms"]-r["received_ms"]) for r in native),
                standard_read_ms=max(r["after"]-r["before"] for r in standard),
                comparison_gap_ms=max(p["bracket_gap_ms"] for p in pairs),
                max_abs_diff_bytes={k:max(abs(p["native_minus_standard_bytes"][k]) for p in pairs) for k in keys},
                pairs=pairs)
    assert 0 < min(intervals) and max(intervals) < 1000
    assert result["capture_to_receipt_ms"] < 1000 and result["comparison_gap_ms"] < 1000
    assert all(r["byte_aligned"] and r["commit"] <= r["limit"] and r["available"] >= 16*2**30 and
               r["limit"]-r["commit"] >= 16*2**30 for r in native)
    assert result["max_abs_diff_bytes"]["limit"] == 0
    return result


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("raw", type=Path)
    args=parser.parse_args()
    print(json.dumps(analyze(args.raw),indent=2))
