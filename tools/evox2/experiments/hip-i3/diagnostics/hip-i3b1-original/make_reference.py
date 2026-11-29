"""Build the review reference from the two pinned CSVs. Reads no GGUF file."""

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path


FILES = Path(__file__).resolve().parent / "reference"
SOURCE_RESHAPE = re.compile(
    r"output_hc_norm\.weight|blk\.[0-9]+\."
    r"(hc_attn_norm|hc_ffn_norm|ple_norm_key|ple_norm_query|ple_norm_conv)\.weight"
)


def build(tensors_path, targets_path):
    with targets_path.open(newline="", encoding="utf-8") as source:
        target_rows = list(csv.DictReader(source))
    targets = {row["tensor"]: row for row in target_rows}
    if len(targets) != len(target_rows):
        raise ValueError("duplicate target")
    inventory = {}
    seen_targets = Counter()
    all_bytes = device_bytes = 0
    with tensors_path.open(newline="", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            if row["model"] != "FAST":
                continue
            name = row["tensor"]
            if name in inventory:
                raise ValueError(f"duplicate registered tensor: {name}")
            gguf_dims = list(map(int, row["ggml_shape_ne0_first"].split("x")))
            if not 1 <= len(gguf_dims) <= 4 or min(gguf_dims) <= 0:
                raise ValueError(f"invalid shape: {name}")
            gguf_dims += [1] * (4 - len(gguf_dims))
            dims = gguf_dims.copy()
            payload = int(row["payload_bytes"])
            elements = int(row["element_count"])
            all_bytes += payload
            entry = {
                "type": row["ggml_type"].lower(), "type_id": int(row["ggml_type_id"]),
                "bytes": payload, "gguf_ne": gguf_dims, "ne": dims,
                "correspondence": "identical name and shape",
            }
            if gguf_dims == [10240, 1, 1, 1] and SOURCE_RESHAPE.fullmatch(name):
                entry["ne"] = [2560, 4, 1, 1]
                entry["correspondence"] = "qwen4exp TENSOR_ALLOW_RESHAPE for flattened HC/PLE norm"
            if name != "token_embd.weight":
                # get_alloc_size: add final quantized row padding, then arena pads each root to 128 B.
                remainder = (-dims[0]) % 512
                padded = payload
                if entry["type"] not in {"f16", "bf16", "f32"} and remainder:
                    extra, residue = divmod(remainder * payload, elements)
                    if residue:
                        raise ValueError(f"nonintegral padding: {name}")
                    padded += extra
                device_bytes += (padded + 127) & ~127
            if name in targets:
                target = targets[name]
                if (int(target["type_id"]), target["type"].lower(), int(target["payload_bytes"])) != (
                    entry["type_id"], entry["type"], payload
                ) or [int(target[f"ne{i}"]) for i in range(4)] != dims:
                    raise ValueError(f"fixed CSV disagrees with inventory: {name}")
                entry["nb"] = [int(target[f"nb{i}"]) for i in range(4)]
                entry["allocation"] = int(target["expected_alloc_size"])
                if entry["allocation"] != padded or int(target["expected_aligned_bytes"]) != (padded + 127) & ~127:
                    raise ValueError(f"fixed CSV disagrees with padding calculation: {name}")
                seen_targets[entry["type"]] += 1
            inventory[name] = entry

    if (len(inventory), all_bytes, device_bytes) != (1239, 93473212260, 92951820544):
        raise ValueError("fixed inventory totals changed")
    if inventory["token_embd.weight"]["bytes"] != 521472000:
        raise ValueError("fixed host allowance changed")
    if (len(targets), seen_targets) != (66, {"q4_0_rocmfp4_fast": 50, "q3_0_rocmfpx": 16}):
        raise ValueError("fixed target counts changed")
    return {"schema": 1, "device_static_bytes": device_bytes, "tensors": inventory}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = build(FILES / "tensors.csv", FILES / "tensor-targets.csv")
    args.output.write_text(json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
