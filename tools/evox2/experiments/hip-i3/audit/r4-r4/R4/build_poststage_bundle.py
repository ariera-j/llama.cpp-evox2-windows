"""Prepare the Windows poststage bundle in a new local directory."""

import argparse
import csv
from hashlib import sha256
from pathlib import Path
import shutil

PACKAGE = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with (PACKAGE / "WINDOWS-BUNDLE-SOURCES.tsv").open(encoding="ascii") as stream:
        entries = list(csv.DictReader(stream, delimiter="\t"))
    files = {}
    for entry in entries:
        source = PACKAGE / entry["source"]
        data = source.read_bytes()
        if (len(data), sha256(data).hexdigest()) != (int(entry["bytes"]), entry["sha256"]):
            raise ValueError(f"Bundle source differs: {entry['source']}")
        files[entry["bundle_relative"]] = data
    args.output.mkdir()
    for name, data in files.items():
        path = args.output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)
    shutil.copyfile(PACKAGE / "WINDOWS-FILE-PINS.tsv", args.output / "release-pins.tsv")


if __name__ == "__main__":
    main()
