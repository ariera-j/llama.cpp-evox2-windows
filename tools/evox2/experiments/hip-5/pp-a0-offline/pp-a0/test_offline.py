"""Exercise the portable worker, independent routing/codec checks, and report schemas."""
import argparse
from collections import Counter
from copy import deepcopy
import csv
import importlib.util
import json
import math
from pathlib import Path
import struct
import subprocess
import tempfile

from pp_a0_io import audit, config_args, make_plan, parse_json, read_json, require, validate_plan


def rejected(run):
    try:
        run()
    except (ValueError, TypeError):
        return
    raise AssertionError("invalid schema accepted")


def command(worker, mode, config=None):
    args = [str(worker.resolve()), mode]
    if config is not None:
        args += config_args(config)
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


def check_codec(worker, oracle_path):
    spec = importlib.util.spec_from_file_location("hip2a_oracle", oracle_path)
    oracle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(oracle)
    rows = csv.DictReader(command(worker, "codec").splitlines())
    require(rows.fieldnames == ["scale", "code", "f32bits"], "codec CSV schema")
    count = 0
    for row in rows:
        scale, code = divmod(count, 16)
        value = oracle.decode(scale, code)
        bits = struct.unpack("<I", struct.pack("<f", value))[0]
        require((int(row["scale"]), int(row["code"]), int(row["f32bits"])) == (scale, code, bits),
                f"independent decoder mismatch at {(scale, code)}")
        count += 1
    require(count == 4096, "incomplete decoder coverage")
    print("PASS all 4,096 scale/code pairs against pinned HIP2A Python decoder, including signed zero")


def check_routes(name, config, schedules):
    rows = config["tokens"] * 10
    baseline = [n % config["active"] for n in range(rows)]
    distribution = config["distribution"]
    id_hashes = set()
    for schedule in schedules:
        ids = schedule["ordered"]
        id_hashes.add(schedule["ids_hash"])
        if distribution in ("balanced-fixed", "subset-fixed"):
            require(ids == baseline, "fixed ID schedule changed")
        elif distribution == "balanced-rotate":
            require(Counter(ids) == Counter(baseline) and ids != baseline, "rotate changed counts or equals fixed")
            shift = 1 + config["seed"] % (rows - 256) + schedule["step"]
            multiplier = 3 + 2 * (config["seed"] % 127)
            multiplier = next(n for n in range(multiplier, multiplier + rows, 2) if math.gcd(n, rows) == 1)
            require(ids == [baseline[(i * multiplier + shift) % rows] for i in range(rows)],
                    "rotating schedule is not the approved affine permutation")
        elif distribution == "subset-rotate":
            bank = schedule["step"] % 4
            require(ids == [bank * 128 + e for e in baseline] and schedule["used"] == 128,
                    "wrong packed weight bank")
        elif distribution == "hot8":
            tail = [ids[i] for i in range(rows) if i % 10 in (8, 9)]
            require(all(ids[i] == i % 10 for i in range(rows) if i % 10 < 8) and
                    tail[:502] == list(range(10, 512)) and tail[502:] == [8, 9] * 773, "wrong hot8 route")
            require(schedule["counts"] == [1024] * 8 + [773, 773] + [1] * 502, "wrong hot8 histogram")
        elif distribution == "small-edges":
            require(all(ids[i] == ids[i + 1] and ids[i + 4] == -1 for i in range(0, rows, 10)) and
                    ids[-1] == -1 and schedule["valid"] == rows - config["tokens"] - 1, "wrong edge route")
        elif distribution == "small-sentinel":
            require(set(ids) == {-1} and schedule["valid"] == schedule["used"] == 0, "wrong all-sentinel route")
        else:
            require(ids == [(31 + 7 * i) % 32 for i in range(rows)], "wrong small valid route")
    expected_unique = len(schedules) if distribution == "balanced-rotate" else 4 if distribution == "subset-rotate" else 1
    require(len(id_hashes) == expected_unique, f"{name} schedule replay contract")
    if distribution == "subset-rotate":
        banks = [set(item["ordered"]) for item in schedules[:4]]
        require(len(set.union(*banks)) == 512 and all(len(bank) == 128 for bank in banks), "weight banks overlap")


def test_bad_inputs(worker, good):
    bad = [
        (dict(tokens=0), "token count"),
        (dict(tokens=18446744073709551615), "uint32"),
        (dict(pitch=36), "ID pitch"),
        (dict(pitch=42), "ID pitch"),
        (dict(offset=4), "zero offset"),
        (dict(distribution="no-such"), "distribution"),
        (dict(active=513), "active expert"),
        (dict(distribution="hot8", tokens=512), "T=1024"),
        (dict(distribution="subset-rotate", active=10), "subset"),
        (dict(first_step=255), "schedule step"),
        (dict(mode="verify"), "zero warmup"),
        (dict(samples=0), "requires"),
        (dict(device_budget=1), "device design budget"),
        (dict(host_budget=1), "host design budget"),
    ]
    for change, reason in bad:
        args = config_args(good | change)
        issue = subprocess.run([str(worker.resolve()), "plan", *args], capture_output=True, text=True)
        require(issue.returncode != 0 and not issue.stdout and reason in issue.stderr, f"unrejected config: {change}")
    for change in (dict(pitch=True), dict(seed=-1), dict(mode="burn"), dict(unknown=1)):
        rejected(lambda: config_args(good | change))
    rejected(lambda: parse_json('{"seed":1,"seed":2}'))
    rejected(lambda: parse_json('{"n":NaN}'))
    print("PASS 14 worker config refusals and 6 JSON shape/type/parse refusals")


def test_report(doc, test_program, principal, parent):
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        root = Path(tmp) / "offline-schema-control"
        subprocess.run([str(test_program.resolve()), doc["plan"]["config"]["mode"], str(root)], check=True)
        result = read_json(root / "result.json")
        require(audit(doc, root) == result, "result audit positive control")
        for field, value in (("numeric", result["numeric"] | dict(compared=0)),
                             ("numeric", result["numeric"] | dict(worst_abs_position={"row": 99})),
                             ("timing", result["timing"] | dict(fixture_upload_ms=-1)),
                             ("status", "FAIL"), ("placement", result["placement"] | dict(offsets=[0, 0, 0, 0]))):
            (root / "result.json").write_text(json.dumps(result | {field: value}))
            rejected(lambda: audit(doc, root))
        if principal:
            (root / "result.json").write_text(json.dumps(result | {"steady": result["steady"] | {"n": 21}}))
            rejected(lambda: audit(doc, root))
        (root / "result.json").write_text(json.dumps(result))
        csv_path = root / "ops.csv"
        original = csv_path.read_text(encoding="ascii")
        csv_path.write_text(original.replace(",cold,", ",steady,", 1), encoding="ascii")
        rejected(lambda: audit(doc, root))
        csv_path.write_text(original + "extra\n", encoding="ascii")
        rejected(lambda: audit(doc, root))
        bad = deepcopy(doc)
        bad["schedules"][0]["ordered"][0] = 512
        rejected(lambda: validate_plan(bad))
        bad = deepcopy(doc)
        bad["schedules"][0]["storage_hash"] = "0" * 16
        rejected(lambda: validate_plan(bad))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worker", type=Path)
    parser.add_argument("test_program", type=Path)
    parser.add_argument("hip2a", type=Path)
    parser.add_argument("evidence", type=Path)
    args = parser.parse_args()
    cases = read_json(Path(__file__).with_name("fixtures.json"))["cases"]
    check_codec(args.worker, args.hip2a)
    test_bad_inputs(args.worker, cases["balanced512-fixed"])
    fingerprints = {}
    rows = []
    for name, config in cases.items():
        doc = make_plan(args.worker, config)
        schedules = doc["schedules"]
        check_routes(name, config, schedules)
        if name in ("balanced512-rotate", "small-16-compact"):
            require(parse_json(command(args.worker, "plan", config)) == doc, "second process differs")
        fp_key = (config["tokens"], config["seed"], config["active"] == 32)
        if fp_key not in fingerprints:
            fingerprints[fp_key] = parse_json(command(args.worker, "fingerprints", config))
        hashes = fingerprints[fp_key]
        for schedule in schedules:
            rows.append([name, config["seed"], config["tokens"], config["pitch"], config["offset"],
                         schedule["step"], schedule["valid"], schedule["used"],
                         schedule["ids_hash"], schedule["storage_hash"], hashes["weights_hash"],
                         hashes["activation_hash"], json.dumps(dict(sorted(Counter(schedule["counts"]).items())),
                                                               separators=(",", ":"))])
        if name in ("small-16-compact", "balanced512-fixed"):
            test_report(doc, args.test_program, name == "balanced512-fixed", args.evidence.parent)
        print(f"PASS {name} {len(schedules)} schedule(s) U={schedules[0]['used']}")
    print("PASS input plan and shared verify/timing result writer and schemas, invalid placement, metrics, IDs, and timing phase rejection")
    with args.evidence.open("w", newline="", encoding="ascii") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["case", "seed", "tokens", "pitch", "offset", "step", "valid", "used", "ids_hash",
                         "storage_hash", "weights_hash", "activation_hash", "histogram_ne_to_expert_count"])
        writer.writerows(rows)


if __name__ == "__main__":
    main()
