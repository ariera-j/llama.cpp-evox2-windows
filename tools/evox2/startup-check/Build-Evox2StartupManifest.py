#!/usr/bin/env python3
"""Build a startup-check manifest from existing fixed inputs.

Enforces separation between:
  - official_previous_cursors (MUST come from an official PASS verdict + evidence ref)
  - observed_prior_state (optional reference to a subsequent HOLD observation, NEVER used as official start cursor)
Never hashes live files on disk to auto-generate expected hashes.
"""

import argparse
import json
from pathlib import Path


def build_manifest(
    base_manifest_path: Path,
    fixed_inputs_path: Path,
    official_cursors_path: Path,
    official_verdict: str,
    official_evidence_ref: str,
    output_path: Path,
    observed_hold_env_path: Path = None,
    observed_hold_summary_path: Path = None,
):
    if output_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing manifest: {output_path}")
    if official_verdict != "PASS":
        raise ValueError(f"official_verdict must be 'PASS', got {official_verdict!r}. Refusing to promote non-PASS cursors.")
    if not official_evidence_ref or not official_evidence_ref.strip():
        raise ValueError("official_evidence_ref is required.")

    base = json.loads(base_manifest_path.read_text(encoding="utf-8"))
    fixed_raw = json.loads(fixed_inputs_path.read_text(encoding="utf-8"))
    official_doc = json.loads(official_cursors_path.read_text(encoding="utf-8"))

    # Support either { "cursors": { "System": ..., "Application": ... }, "boot": ... } or direct { "System": ..., "Application": ... }
    if "cursors" in official_doc:
        oc = official_doc["cursors"]
        ob = official_doc.get("boot", {})
    else:
        oc = official_doc
        ob = official_doc

    if official_doc.get("start_cursors_bound") is False or official_doc.get("operator_event_approval") is False:
        raise ValueError("Refusing to use unapproved/unbound HOLD summary as official_previous_cursors.")

    for key in ("System", "Application"):
        if key not in oc:
            raise ValueError(f"official_cursors_path missing {key}")

    fixed_files = []
    for entry in fixed_raw:
        exp = entry.get("expected") or entry.get("expected_sha256")
        if not exp or len(exp) != 64:
            raise ValueError(f"Missing or invalid expected hash in fixed_inputs for {entry.get('path')}")
        fixed_files.append({
            "label": entry.get("label") or Path(entry["path"].replace("\\", "/")).name,
            "path": entry["path"],
            "expected_sha256": exp.lower(),
        })

    base["fixed_files"] = fixed_files
    base.pop("previous_cursors", None)
    base["official_previous_cursors"] = {
        "System": int(oc["System"]),
        "Application": int(oc["Application"]),
        "boot_record": int(ob["record"]) if "record" in ob else (int(oc["boot_record"]) if "boot_record" in oc else None),
        "boot_filetime": str(ob["filetime"]) if "filetime" in ob else (str(oc["boot_filetime"]) if "boot_filetime" in oc else None),
        "official_verdict": "PASS",
        "source_evidence_ref": official_evidence_ref.strip(),
    }

    if observed_hold_env_path is not None:
        hold_env = json.loads(observed_hold_env_path.read_text(encoding="utf-8"))
        hold_sum = json.loads(observed_hold_summary_path.read_text(encoding="utf-8")) if observed_hold_summary_path else {}
        base["observed_prior_state"] = {
            "System": int(hold_env["cursors"]["System"]),
            "Application": int(hold_env["cursors"]["Application"]),
            "boot_record": int(hold_env["boot"]["record"]),
            "boot_filetime": str(hold_env["boot"]["filetime"]),
            "verdict": "HOLD",
            "unapproved_event_count": hold_sum.get("table_rows"),
            "operator_event_approval": hold_sum.get("operator_event_approval", False),
            "start_cursors_bound": hold_sum.get("start_cursors_bound", False),
            "prior_evidence_ref": "HIP-5C-2B-REVIEW-20261211.zip",
        }

    output_path.write_text(json.dumps(base, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(fixed_files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-manifest", type=Path, required=True)
    parser.add_argument("--fixed-inputs", type=Path, required=True)
    parser.add_argument("--official-cursors", type=Path, required=True)
    parser.add_argument("--official-verdict", required=True)
    parser.add_argument("--official-evidence-ref", required=True)
    parser.add_argument("--observed-hold-env", type=Path)
    parser.add_argument("--observed-hold-summary", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    count = build_manifest(
        base_manifest_path=args.base_manifest,
        fixed_inputs_path=args.fixed_inputs,
        official_cursors_path=args.official_cursors,
        official_verdict=args.official_verdict,
        official_evidence_ref=args.official_evidence_ref,
        output_path=args.output,
        observed_hold_env_path=args.observed_hold_env,
        observed_hold_summary_path=args.observed_hold_summary,
    )
    print(f"Built manifest with {count} fixed_files: {args.output}")


if __name__ == "__main__":
    main()
