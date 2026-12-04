"""B-5 ADLX clock qualification validator aligned with hip_i3_live_adapter.normalize()."""
import csv
import hashlib
import io
import json
from pathlib import Path
import sys


def verify_adlx_clock_qualification_b5(deps_dir: Path, out_dir: Path, *, expected_gpu_index: int = 0,
                                       expected_gpu_name: str = "AMD Radeon(TM) 8060S Graphics") -> dict:
    deps_str = str(deps_dir.resolve())
    if deps_str not in sys.path:
        sys.path.insert(0, deps_str)
    from hip_i3_c3_contract import PCI_INSTANCE  # noqa: E402
    from hip_i3_contract import parse  # noqa: E402
    from hip_i3_live_adapter import ANCHOR_MAX_SPAN, CLOCK_MARGIN, GAPS, Clock, normalize, numeric_tick  # noqa: E402

    exit_raw = (out_dir / "exit.json").read_bytes()
    csv_raw = (out_dir / "adlx.csv").read_bytes()
    clock_raw = (out_dir / "clock.jsonl").read_bytes()
    arrivals_raw = (out_dir / "arrivals.jsonl").read_bytes()
    stdout_raw = (out_dir / "adlx.stdout.log").read_bytes()
    stderr_raw = (out_dir / "adlx.stderr.log").read_bytes()

    exit_obj = parse(exit_raw)
    if not (exit_obj.get("ok") is True and exit_obj.get("exit_code") == 0 and
            exit_obj.get("exit_confirmed") is True and exit_obj.get("forced") is False and
            exit_obj.get("timed_out") is False):
        raise RuntimeError(f"ADLX exit receipt not clean: {exit_obj!r}")

    clock_lines = [parse(line.encode("utf-8")) for line in clock_raw.decode("ascii").splitlines() if line.strip()]
    arrival_lines = [parse(line.encode("utf-8")) for line in arrivals_raw.decode("ascii").splitlines() if line.strip()]

    # Verify exact row hashes against raw CSV bytes
    raw_lines = csv_raw.splitlines(keepends=True)
    if len(raw_lines) < 2:
        raise RuntimeError("ADLX CSV has no data rows")
    header_sha = hashlib.sha256(raw_lines[0]).hexdigest()
    csv_text = csv_raw.decode("utf-8-sig", errors="strict")
    csv_rows = list(csv.DictReader(io.StringIO(csv_text)))
    if len(csv_rows) != len(arrival_lines) or len(csv_rows) != len(raw_lines) - 1:
        raise RuntimeError(f"Row/arrival count mismatch: csv={len(csv_rows)} arrivals={len(arrival_lines)} raw={len(raw_lines)-1}")
    if len(csv_rows) < 11:
        raise RuntimeError(f"Insufficient ADLX samples: {len(csv_rows)} < 11")

    full_clock = Clock()
    for a in clock_lines:
        full_clock.add(a)

    row_checks = []
    prev_ts = None
    prev_elapsed = None
    pnp_values = set()
    gpu_names = set()
    approval = {"hardware": {"gpu_index": expected_gpu_index, "gpu_name": expected_gpu_name}}

    for idx, (row, arr, raw_line) in enumerate(zip(csv_rows, arrival_lines, raw_lines[1:])):
        row_sha = hashlib.sha256(raw_line).hexdigest()
        if arr.get("header_sha256") != header_sha or arr.get("row_sha256") != row_sha:
            raise RuntimeError(f"Row {idx} hash mismatch: arrival={arr.get('row_sha256')} actual={row_sha}")
        if row.get("adlx_result") != "0":
            raise RuntimeError(f"Row {idx} adlx_result={row.get('adlx_result')!r}")
        ts = numeric_tick(row["adlx_timestamp_ms"])
        el = numeric_tick(row["elapsed_ms"])
        if prev_ts is not None and ts <= prev_ts:
            raise RuntimeError(f"Non-monotonic adlx_timestamp_ms at row {idx}: {ts} <= {prev_ts}")
        if prev_elapsed is not None and el <= prev_elapsed:
            raise RuntimeError(f"Non-monotonic elapsed_ms at row {idx}: {el} <= {prev_elapsed}")
        prev_ts = ts
        prev_elapsed = el

        pnp = row.get("adlx_pnp_string", "")
        if not PCI_INSTANCE.fullmatch(pnp):
            raise RuntimeError(f"Invalid adlx_pnp_string at row {idx}: {pnp!r}")
        pnp_values.add(pnp)
        gpu_names.add(row.get("gpu_name", ""))

        arr_anchor_idx = arr["anchor"]
        arr_anchor = clock_lines[arr_anchor_idx - 1]
        c_at_arr = Clock()
        for a in clock_lines[:arr_anchor_idx]:
            c_at_arr.add(a)
        lo, hi = c_at_arr.bounds(ts, "tick")
        received_ms = int(arr["received_ms"])
        # B-5: ADLX tick domain symmetric ±CLOCK_MARGIN bound => hi <= received_ms + 2 * CLOCK_MARGIN
        if lo > received_ms or hi > received_ms + 2 * CLOCK_MARGIN:
            raise RuntimeError(f"Future capture at row {idx}: lo={lo} hi={hi} received_ms={received_ms}")
        hi_clamped = min(hi, received_ms)
        if lo > hi_clamped or (received_ms - lo) >= GAPS["adlx"]:
            raise RuntimeError(f"Stale capture at row {idx}: lo={lo} hi={hi_clamped} received_ms={received_ms}")

        # Cross-verify exact agreement with hip_i3_live_adapter.normalize("adlx", ...)
        norm = normalize("adlx", row, c_at_arr, approval, None, received_ms)
        if norm["capture_lo_ms"] != lo or norm["capture_hi_ms"] != hi_clamped:
            raise RuntimeError(f"Normalize disagreement at row {idx}: {norm} vs ({lo}, {hi_clamped})")

        row_checks.append({
            "row": idx,
            "adlx_timestamp_ms": ts,
            "elapsed_ms": el,
            "capture_lo_ms": lo,
            "capture_hi_ms": hi_clamped,
            "received_ms": received_ms,
            "arrival_anchor": arr_anchor_idx,
            "skew_to_received_ms": ts - received_ms,
            "hi_minus_received_ms": hi - received_ms,
            "skew_to_anchor_lo_ms": ts - arr_anchor["lo"],
        })

    ts_span_ms = row_checks[-1]["adlx_timestamp_ms"] - row_checks[0]["adlx_timestamp_ms"]
    if ts_span_ms <= 10000:
        raise RuntimeError(f"Observation span too short: {ts_span_ms} ms <= 10000 ms")
    if len(pnp_values) != 1 or len(gpu_names) != 1:
        raise RuntimeError(f"Inconsistent GPU identity across rows: pnp={pnp_values} names={gpu_names}")

    return {
        "ok": True,
        "samples": len(row_checks),
        "anchor_count": len(clock_lines),
        "arrival_count": len(arrival_lines),
        "ts_span_ms": ts_span_ms,
        "clock_margin_ms": CLOCK_MARGIN,
        "anchor_max_span_ms": ANCHOR_MAX_SPAN,
        "adlx_tick_future_limit_ms": 2 * CLOCK_MARGIN,
        "pnp_string": next(iter(pnp_values)),
        "gpu_name": next(iter(gpu_names)),
        "exit_receipt": exit_obj,
        "stdout_sha256": hashlib.sha256(stdout_raw).hexdigest(),
        "stderr_sha256": hashlib.sha256(stderr_raw).hexdigest(),
        "row_checks": row_checks,
    }


if __name__ == "__main__":
    deps = Path(sys.argv[1])
    out = Path(sys.argv[2])
    print(json.dumps(verify_adlx_clock_qualification_b5(deps, out), indent=2))
