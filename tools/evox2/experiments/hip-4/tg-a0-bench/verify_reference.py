"""Check TG-A0 CPU output using the pinned HIP2A Python decoder."""
import csv
import importlib.util
import math
from pathlib import Path
import struct
import sys


def as_f32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


def partial_dots(slot, decode):
    activation = [as_f32((-1)**j * (1 + (7*j + 11*slot) % 29) / 13) for j in range(640)]
    table = []
    for block in range(20):
        row = []
        for phase in range(16):
            low = [(j + phase) % 16 for j in range(16)]
            codes = low + [15 - q for q in low]
            values = [activation[block*32 + j] * decode(64, code) for j, code in enumerate(codes)]
            row.append((math.fsum(values), math.fsum(map(abs, values))))
        table.append(row)
    return table


def verify(fixture_path, reference_path):
    spec = importlib.util.spec_from_file_location("hip2a_fixtures", fixture_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.check_codec_tables()
    module.check_id_bounds()
    selected = [[(511 + 73*i) % 512 for i in range(10*step, 10*(step + 1))] for step in range(37)]
    if len({expert for group in selected for expert in group}) != 370:
        raise ValueError("rotation repeats an expert")
    if module.id_span(10, 1, 4, 2048, 0, 2048, 2048) != 40:
        raise ValueError("TG view span")
    if module.id_span(10, 1024, 4, 2048, 0, 2097152, 2097152) != 2095144:
        raise ValueError("PP view span")
    budgets = 2 * (640 * 2**-24) / (1 - 640 * 2**-24)
    scales = [module.decode(48 + b, 1) for b in range(24)]
    table = [partial_dots(slot, module.decode) for slot in range(10)]
    with reference_path.open(newline="", encoding="ascii") as content:
        records = csv.reader(content)
        for step in (0, 36):
            for slot, expert in enumerate(selected[step]):
                for row in range(2560):
                    terms, absolute = [], []
                    for block, phases in enumerate(table[slot]):
                        linear_index = (expert*2560 + row)*20 + block + 1
                        mixed = (linear_index * 0x9e3779b9) % (1 << 32)
                        mixed = ((mixed ^ (mixed >> 16)) * 0x85ebca6b) % (1 << 32)
                        mixed ^= mixed >> 13
                        scale = scales[(mixed >> 4) % 24]
                        dot, magnitude = phases[mixed % 16]
                        terms.append(scale * dot)
                        absolute.append(scale * magnitude)
                    record = next(records)
                    if record[:4] != ["reference", str(step), str(slot), str(row)] or len(record) != 6:
                        raise ValueError(record)
                    value, bound = map(float.fromhex, record[4:])
                    if value != math.fsum(terms) or not math.isclose(
                        bound, budgets * math.fsum(absolute) + 1e-7, rel_tol=2e-15, abs_tol=0.0
                    ):
                        raise ValueError(("reference mismatch", step, slot, row, value, bound))
        if next(records) != ["PASS reference layout=1 rows=51200"] or next(records, None) is not None:
            raise ValueError("unexpected reference trailer")
    print("PASS 51200 CPU rows, both ID schedules, FAST decoder and TG/PP spans")
    print("first IDs", selected[0], "last rotated IDs", selected[-1])


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: verify_reference.py <pinned hip2a/fixtures.py> <reference.csv>")
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
