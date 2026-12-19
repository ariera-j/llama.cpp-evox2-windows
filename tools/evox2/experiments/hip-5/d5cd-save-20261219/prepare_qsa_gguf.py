#!/usr/bin/env python3
"""Prepare the pinned Unsloth QSA experiment without loading models.

The header reader is from the D5C converter at a9d7ea028925fd0eb02062719da3411625a96347.
"""

from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path
from typing import Any, BinaryIO

GGUF_MAGIC = b"GGUF"
DEFAULT_ALIGNMENT = 32
CHUNK_SIZE = 8 * 1024 * 1024

GGML_TYPES: dict[int, tuple[str, int, int]] = {
    0: ("F32", 1, 4),
    1: ("F16", 1, 2),
    2: ("Q4_0", 32, 18),
    3: ("Q4_1", 32, 20),
    6: ("Q5_0", 32, 22),
    7: ("Q5_1", 32, 24),
    8: ("Q8_0", 32, 34),
    9: ("Q8_1", 32, 36),
    10: ("Q2_K", 256, 84),
    11: ("Q3_K", 256, 110),
    12: ("Q4_K", 256, 144),
    13: ("Q5_K", 256, 176),
    14: ("Q6_K", 256, 210),
    15: ("Q8_K", 256, 292),
    16: ("IQ2_XXS", 256, 66),
    17: ("IQ2_XS", 256, 74),
    18: ("IQ3_XXS", 256, 98),
    19: ("IQ1_S", 256, 50),
    20: ("IQ4_NL", 32, 18),
    21: ("IQ3_S", 256, 110),
    22: ("IQ2_S", 256, 82),
    23: ("IQ4_XS", 256, 136),
    24: ("I8", 1, 1),
    25: ("I16", 1, 2),
    26: ("I32", 1, 4),
    27: ("I64", 1, 8),
    28: ("F64", 1, 8),
    29: ("IQ1_M", 256, 56),
    30: ("BF16", 1, 2),
    34: ("TQ1_0", 256, 54),
    35: ("TQ2_0", 256, 66),
    39: ("MXFP4", 32, 17),
    40: ("NVFP4", 64, 36),
    41: ("Q1_0", 128, 18),
    42: ("Q2_0", 64, 18),
    43: ("F8_E4M3", 1, 1),
    100: ("Q4_0_ROCMFP4", 32, 18),
    101: ("Q4_0_ROCMFP4_FAST", 32, 17),
    102: ("Q6_0_ROCMFPX", 32, 26),
    103: ("Q8_0_ROCMFPX", 32, 33),
    104: ("Q3_0_ROCMFPX", 32, 14),
    107: ("Q2_0_ROCMFPX", 32, 10),
}

SCALAR_FORMATS: dict[int, tuple[str, int]] = {
    0: ("<B", 1),
    1: ("<b", 1),
    2: ("<H", 2),
    3: ("<h", 2),
    4: ("<I", 4),
    5: ("<i", 4),
    6: ("<f", 4),
    7: ("<?", 1),
    10: ("<Q", 8),
    11: ("<q", 8),
    12: ("<d", 8),
}


def read_exact(f: BinaryIO, n: int) -> bytes:
    data = f.read(n)
    if len(data) != n:
        raise ValueError(f"Unexpected EOF: expected {n} bytes, got {len(data)} at {f.tell()}")
    return data


def read_string(f: BinaryIO) -> str:
    length = struct.unpack("<Q", read_exact(f, 8))[0]
    return read_exact(f, length).decode("utf-8")


def skip_value(f: BinaryIO, vtype: int) -> None:
    if vtype in SCALAR_FORMATS:
        _, size = SCALAR_FORMATS[vtype]
        f.seek(f.tell() + size)
        return
    if vtype == 8:
        length = struct.unpack("<Q", read_exact(f, 8))[0]
        f.seek(f.tell() + length)
        return
    if vtype == 9:
        elem_type = struct.unpack("<I", read_exact(f, 4))[0]
        arr_len = struct.unpack("<Q", read_exact(f, 8))[0]
        if elem_type in SCALAR_FORMATS:
            _, size = SCALAR_FORMATS[elem_type]
            f.seek(f.tell() + arr_len * size)
            return
        for _ in range(arr_len):
            skip_value(f, elem_type)
        return
    raise ValueError(f"Unsupported GGUF value type: {vtype}")


def read_small_value(f: BinaryIO, vtype: int) -> Any:
    if vtype in SCALAR_FORMATS:
        fmt, size = SCALAR_FORMATS[vtype]
        return struct.unpack(fmt, read_exact(f, size))[0]
    if vtype == 8:
        return read_string(f)
    if vtype == 9:
        elem_type = struct.unpack("<I", read_exact(f, 4))[0]
        arr_len = struct.unpack("<Q", read_exact(f, 8))[0]
        return (elem_type, [read_small_value(f, elem_type) for _ in range(arr_len)])
    raise ValueError(f"Unsupported GGUF value type: {vtype}")


def align_up(offset: int, alignment: int) -> int:
    rem = offset % alignment
    return offset if rem == 0 else offset + (alignment - rem)


def compute_nbytes(ne: list[int], ttype: int) -> int:
    if ttype not in GGML_TYPES:
        raise ValueError(f"Unknown GGML tensor type ID: {ttype}")
    _, blck_size, type_size = GGML_TYPES[ttype]
    if ne[0] % blck_size != 0:
        raise ValueError(f"Dimension ne[0]={ne[0]} is not divisible by blck_size={blck_size} for type {ttype}")
    n_elems = 1
    for d in ne:
        n_elems *= d
    return (n_elems // blck_size) * type_size


def parse_gguf_structure(path: Path) -> dict[str, Any]:
    file_size = path.stat().st_size
    with path.open("rb") as f:
        magic = read_exact(f, 4)
        if magic != GGUF_MAGIC:
            raise ValueError(f"{path}: invalid magic {magic!r}")
        version = struct.unpack("<I", read_exact(f, 4))[0]
        if version != 3:
            raise ValueError(f"{path}: expected GGUF v3, got v{version}")
        tensor_count = struct.unpack("<Q", read_exact(f, 8))[0]
        kv_count = struct.unpack("<Q", read_exact(f, 8))[0]

        kv_entries: list[dict[str, Any]] = []
        small_meta: dict[str, Any] = {}
        tracked_keys = {
            "general.architecture",
            "general.alignment",
            "qwen4exp.block_count",
            "qwen4exp.nextn_predict_layers",
            "qwen4exp.attention.compress_ratios",
        }

        for _ in range(kv_count):
            entry_start = f.tell()
            key = read_string(f)
            vtype = struct.unpack("<I", read_exact(f, 4))[0]
            val_start = f.tell()
            if key in tracked_keys:
                small_meta[key] = read_small_value(f, vtype)
            else:
                skip_value(f, vtype)
            entry_end = f.tell()
            kv_entries.append({
                "key": key,
                "vtype": vtype,
                "start": entry_start,
                "val_start": val_start,
                "end": entry_end,
            })

        alignment = int(small_meta.get("general.alignment", DEFAULT_ALIGNMENT))
        tensors: list[dict[str, Any]] = []
        for idx in range(tensor_count):
            name = read_string(f)
            n_dims = struct.unpack("<I", read_exact(f, 4))[0]
            ne = [struct.unpack("<Q", read_exact(f, 8))[0] for _ in range(n_dims)]
            ttype = struct.unpack("<I", read_exact(f, 4))[0]
            offset = struct.unpack("<Q", read_exact(f, 8))[0]
            nbytes = compute_nbytes(ne, ttype)
            tensors.append({
                "index": idx,
                "name": name,
                "n_dims": n_dims,
                "ne": ne,
                "type_id": ttype,
                "type_name": GGML_TYPES[ttype][0],
                "offset": offset,
                "nbytes": nbytes,
            })

        header_end = f.tell()
        data_offset = align_up(header_end, alignment)

    return {
        "path": str(path),
        "file_size": file_size,
        "version": version,
        "alignment": alignment,
        "tensor_count": tensor_count,
        "kv_count": kv_count,
        "kv_entries": kv_entries,
        "small_meta": small_meta,
        "tensors": tensors,
        "header_end": header_end,
        "data_offset": data_offset,
    }


def hash_region(f: BinaryIO, abs_offset: int, nbytes: int) -> str:
    h = hashlib.sha256()
    f.seek(abs_offset)
    remaining = nbytes
    while remaining > 0:
        chunk = f.read(min(CHUNK_SIZE, remaining))
        if not chunk:
            raise ValueError(f"Short read while hashing offset={abs_offset}, remaining={remaining}")
        h.update(chunk)
        remaining -= len(chunk)
    return h.hexdigest()



from datetime import datetime, timezone
import shutil

ROOT = Path(r"C:\llama-build\automation\d5db-20261219")
UNSLOTH = Path(r"C:\llama\models\unsloth_Qwen3.8-Flash-Next-GGUF")
MAIN = UNSLOTH / "UD-IQ3_XXS/UD-IQ3_XXS/Qwen3.8-Flash-Next-UD-IQ3_XXS-ple16.gguf"
DENSE = UNSLOTH / "MTP/mtp-Qwen3.8-Flash-Next-Q8_0.gguf"
QSA = ROOT / "mtp-Qwen3.8-Flash-Next-Q8_0-qsa4.gguf"
RATIO_KEY = "qwen4exp.attention.compress_ratios"
LAYER = 48


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def model_pin(path: Path, layout: dict, file_hash: str | None = None) -> dict:
    stat = path.stat()
    seconds, nanos = divmod(stat.st_mtime_ns, 10**9)
    utc = datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    with path.open("rb") as f:
        header_hash = hash_region(f, 0, layout["data_offset"])
    pin = dict(Path=str(path), Bytes=stat.st_size,
               LastWriteTimeUtc=f"{utc}.{nanos // 100:07d}Z", HeaderSHA256=header_hash)
    if file_hash is not None:
        pin["SHA256"] = file_hash
    return pin


def validate_layout(layout: dict) -> None:
    alignment = layout["alignment"]
    require(alignment > 0 and alignment & (alignment - 1) == 0, "Invalid GGUF alignment")
    tensors = layout["tensors"]
    keys = [entry["key"] for entry in layout["kv_entries"]]
    require(len(keys) == len(set(keys)), "Duplicate GGUF metadata keys")
    require(len(tensors) == len({t["name"] for t in tensors}), "Duplicate tensors")
    end = 0
    for t in sorted(tensors, key=lambda item: item["offset"]):
        require(1 <= t["n_dims"] <= 4 and min(t["ne"]) > 0, f"Invalid shape: {t['name']}")
        require(t["offset"] >= end and t["offset"] % alignment == 0, f"Invalid tensor offset: {t['name']}")
        end = t["offset"] + t["nbytes"]
    require(layout["data_offset"] + align_up(end, alignment) == layout["file_size"],
            "Tensor data size does not match file size")


def read_meta(layout: dict, key: str):
    entry = next(entry for entry in layout["kv_entries"] if entry["key"] == key)
    with Path(layout["path"]).open("rb") as f:
        f.seek(entry["val_start"])
        return read_small_value(f, entry["vtype"])


def preflight(draft: dict, main: dict) -> tuple[int, dict]:
    d, m = draft["small_meta"], main["small_meta"]
    require(d["general.architecture"] == m["general.architecture"] == "qwen4exp", "Wrong architecture")
    require(d["qwen4exp.block_count"] - d["qwen4exp.nextn_predict_layers"]
            == m["qwen4exp.block_count"] == LAYER and d["qwen4exp.nextn_predict_layers"] == 1,
            "Expected one nextn layer after 48 trunk layers")
    vtype, ratios = d[RATIO_KEY]
    require(vtype == 5 and len(ratios) == 49 and ratios[LAYER] == 0 and
            m[RATIO_KEY] == (vtype, ratios[:LAYER]) and set(ratios[:LAYER]) == {0, 4},
            "Expected int32 ratio-zero draft and a common trunk pool of four")
    expected_meta = {
        "embedding_length": 2560, "attention.indexer.head_count": 4,
        "attention.indexer.key_length": 128, "attention.indexer.top_k": 2048,
    }
    for suffix, value in expected_meta.items():
        key = f"qwen4exp.{suffix}"
        require(read_meta(draft, key) == read_meta(main, key) == value, f"Unexpected {key}")
    require(expected_meta["attention.indexer.top_k"] % 4 == 0, "QSA budget must be divisible by four")

    expected = {
        "q_proj": ([2560, 512], "BF16"), "k_proj": ([2560, 128], "BF16"),
        "q_norm": ([128], "F32"), "k_norm": ([128], "F32"),
    }
    by_name = {t["name"]: t for t in draft["tensors"]}
    indexer = {}
    for suffix, (shape, kind) in expected.items():
        name = f"blk.{LAYER}.indexer.{suffix}.weight"
        t = by_name[name]
        require(t["ne"] == shape and t["type_name"] == kind, f"Unexpected {name}")
        indexer[name] = {"shape": shape, "type": kind}
    slot = next(entry for entry in draft["kv_entries"] if entry["key"] == RATIO_KEY)
    offset = slot["val_start"] + 4 + 8 + 4 * LAYER
    require(slot["vtype"] == 9 and offset + 4 == slot["end"], "Unexpected serialized ratio slot")
    return offset, {"shape_metadata": expected_meta, "indexer": indexer, "trunk_pool": 4}


def main() -> None:
    # Pin the complete serialized headers to the D5D-A review before creating the copy.
    original_stat = DENSE.stat()
    draft, target = parse_gguf_structure(DENSE), parse_gguf_structure(MAIN)
    validate_layout(draft)
    require(draft["tensor_count"] == 34 and draft["kv_count"] == 51, "Unexpected draft inventory")
    dense_pin = model_pin(DENSE, draft)
    target_pin = model_pin(MAIN, target)
    require(dense_pin["HeaderSHA256"] == "9e613d2259aa555abed34853e34efdddef0596ae2ae29225b4c2ef833f865ec0",
            "Draft header differs from reviewed D5D-A source")
    require(target_pin["HeaderSHA256"] == "ac7da579052ab525824a739ef2ac3850ffb0388975369eb5c387c7b93d94249d",
            "Target header differs from reviewed D5D-A source")
    offset, conditions = preflight(draft, target)

    pending = QSA.with_suffix(".gguf.partial")
    proof_path = ROOT / "gguf-verification.json"
    require(not QSA.exists() and not proof_path.exists(), "QSA artifact or proof already exists")
    with DENSE.open("rb") as original:
        before = hash_region(original, 0, draft["file_size"])
        original.seek(0)
        with pending.open("x+b") as derived:
            shutil.copyfileobj(original, derived, CHUNK_SIZE)
            derived.seek(offset)
            require(read_exact(derived, 4) == struct.pack("<i", 0), "Source ratio changed during copy")
            derived.seek(offset)
            derived.write(struct.pack("<i", 4))

    derived_layout = parse_gguf_structure(pending)
    validate_layout(derived_layout)
    for key in ("alignment", "version", "tensors", "kv_entries", "header_end", "data_offset", "file_size"):
        require(derived_layout[key] == draft[key], f"Derived structure differs: {key}")
    ratios = draft["small_meta"][RATIO_KEY][1]
    require(derived_layout["small_meta"][RATIO_KEY] == (5, ratios[:LAYER] + [4]), "Derived ratio mismatch")

    tensor_proof = []
    with DENSE.open("rb") as original, pending.open("rb") as derived:
        original_header = read_exact(original, draft["data_offset"])
        derived_header = read_exact(derived, draft["data_offset"])
        require(derived_header == original_header[:offset] + struct.pack("<i", 4) + original_header[offset + 4:],
                "Unexpected metadata, table or header padding difference")
        dense_hash = hashlib.sha256(original_header)
        qsa_hash = hashlib.sha256(derived_header)
        while chunk := original.read(CHUNK_SIZE):
            counterpart = read_exact(derived, len(chunk))
            require(chunk == counterpart, "Tensor data or padding differs")
            dense_hash.update(chunk)
            qsa_hash.update(counterpart)
        require(derived.read(1) == b"" and dense_hash.hexdigest() == before, "Original or file size changed")
        for t in draft["tensors"]:
            at = draft["data_offset"] + t["offset"]
            digest = hash_region(original, at, t["nbytes"])
            require(digest == hash_region(derived, at, t["nbytes"]), f"Tensor differs: {t['name']}")
            tensor_proof.append(dict(t, payload_sha256=digest))
    final_stat = DENSE.stat()
    require((original_stat.st_size, original_stat.st_mtime_ns) ==
            (final_stat.st_size, final_stat.st_mtime_ns), "Original stat changed")
    pending.rename(QSA)  # Windows rename rejects an existing destination.
    proof = dict(source_unchanged=True, dense=dict(dense_pin, SHA256=before),
                 main=target_pin, derived=model_pin(QSA, derived_layout, qsa_hash.hexdigest()),
                 ratio=dict(key=RATIO_KEY, index=LAYER, before=0, after=4, field_offset=offset),
                 qsa_preflight=conditions, tensor_data_and_padding_byte_equal=True,
                 other_header_bytes_equal=True, alignment=draft["alignment"],
                 data_offset=draft["data_offset"], metadata_count=draft["kv_count"], tensors=tensor_proof)
    with proof_path.open("x", encoding="utf-8") as f:
        json.dump(proof, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
