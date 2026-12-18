#!/usr/bin/env python3
"""Create an upstream-compatible derived Qwen4Exp ROCmFP4 MTP draft GGUF.

Preserves the original file untouched and copies all tensor payload bytes verbatim.
Only performs:
  1. Tensor name remapping:
       output_hc_norm.weight -> blk.<n_layer>.nextn.hc_head_norm.weight
       output_hc_down.weight -> blk.<n_layer>.nextn.hc_head_down.weight
       output_hc_up.weight   -> blk.<n_layer>.nextn.hc_head_up.weight
  2. Metadata update (default on):
       qwen4exp.attention.compress_ratios[<n_layer>]: 0 -> <trunk_ratio> (4)
     so upstream w72/b12708 graph_mtp uses QSA sparse attention on the MTP layer
     and avoids the ratio-0 unused inp_kpool GGML_ASSERT(buffer) abort.

Verifies 100% per-tensor payload SHA-256 identity between source and derived GGUF.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import sys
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


def hash_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def convert_mtp_gguf(
    src_path: Path,
    dst_path: Path,
    set_mtp_compress_ratio: int | None = None,
    keep_compress_ratio: bool = False,
    verify: bool = True,
    force: bool = False,
) -> dict[str, Any]:
    if not src_path.is_file():
        raise FileNotFoundError(f"Source GGUF not found: {src_path}")
    if src_path.resolve() == dst_path.resolve():
        raise ValueError("Output path must differ from input path (original file must be preserved)")
    if dst_path.exists() and not force:
        raise FileExistsError(f"Output path already exists (use --force to overwrite): {dst_path}")

    info = parse_gguf_structure(src_path)
    meta = info["small_meta"]

    arch = meta.get("general.architecture")
    if arch != "qwen4exp":
        raise ValueError(f"Expected general.architecture='qwen4exp', got {arch!r}")

    block_count = int(meta["qwen4exp.block_count"])
    nextn_layers = int(meta["qwen4exp.nextn_predict_layers"])
    if nextn_layers != 1:
        raise ValueError(f"Expected qwen4exp.nextn_predict_layers=1, got {nextn_layers}")
    mtp_il = block_count - nextn_layers

    rename_map = {
        "output_hc_norm.weight": f"blk.{mtp_il}.nextn.hc_head_norm.weight",
        "output_hc_down.weight": f"blk.{mtp_il}.nextn.hc_head_down.weight",
        "output_hc_up.weight": f"blk.{mtp_il}.nextn.hc_head_up.weight",
    }

    existing_names = {t["name"] for t in info["tensors"]}
    for old_name, new_name in rename_map.items():
        if old_name not in existing_names:
            raise ValueError(f"Expected legacy tensor {old_name!r} not found in source GGUF")
        if new_name in existing_names:
            raise ValueError(f"Target tensor {new_name!r} already exists in source GGUF")

    ratio_key = "qwen4exp.attention.compress_ratios"
    if ratio_key not in meta:
        raise ValueError(f"Missing required metadata key: {ratio_key}")
    ratio_elem_type, ratios = meta[ratio_key]
    if len(ratios) != block_count:
        raise ValueError(f"{ratio_key} length {len(ratios)} != block_count {block_count}")

    trunk_nonzero = sorted({r for r in ratios[:mtp_il] if r > 0})
    if len(trunk_nonzero) != 1:
        raise ValueError(f"Expected single nonzero trunk compress ratio, got {trunk_nonzero}")
    trunk_ratio = int(trunk_nonzero[0])

    old_mtp_ratio = int(ratios[mtp_il])
    if keep_compress_ratio:
        new_mtp_ratio = old_mtp_ratio
    else:
        new_mtp_ratio = trunk_ratio if set_mtp_compress_ratio is None else int(set_mtp_compress_ratio)
        if new_mtp_ratio != trunk_ratio:
            raise ValueError(
                f"Requested MTP compress ratio {new_mtp_ratio} does not match trunk ratio {trunk_ratio}"
            )

    new_ratios = list(ratios)
    new_ratios[mtp_il] = new_mtp_ratio

    tmp_path = dst_path.with_name(dst_path.name + ".tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    alignment = info["alignment"]
    src_data_offset = info["data_offset"]
    data_size = info["file_size"] - src_data_offset

    with src_path.open("rb") as fin, tmp_path.open("wb") as fout:
        # 1. Header
        fout.write(GGUF_MAGIC)
        fout.write(struct.pack("<IQQ", info["version"], info["tensor_count"], info["kv_count"]))

        # 2. KV pairs (raw copy for all untouched keys)
        for kv in info["kv_entries"]:
            if kv["key"] == ratio_key and not keep_compress_ratio:
                key_bytes = kv["key"].encode("utf-8")
                fout.write(struct.pack("<Q", len(key_bytes)))
                fout.write(key_bytes)
                fout.write(struct.pack("<IIQ", 9, ratio_elem_type, len(new_ratios)))
                elem_fmt, _ = SCALAR_FORMATS[ratio_elem_type]
                for val in new_ratios:
                    fout.write(struct.pack(elem_fmt, val))
            else:
                fin.seek(kv["start"])
                remaining = kv["end"] - kv["start"]
                while remaining > 0:
                    chunk = fin.read(min(CHUNK_SIZE, remaining))
                    fout.write(chunk)
                    remaining -= len(chunk)

        # 3. Tensor infos (only 3 names changed; dims, types, relative offsets unchanged)
        for t in info["tensors"]:
            out_name = rename_map.get(t["name"], t["name"])
            name_bytes = out_name.encode("utf-8")
            fout.write(struct.pack("<Q", len(name_bytes)))
            fout.write(name_bytes)
            fout.write(struct.pack("<I", t["n_dims"]))
            for dim in t["ne"]:
                fout.write(struct.pack("<Q", dim))
            fout.write(struct.pack("<IQ", t["type_id"], t["offset"]))

        # 4. Alignment padding before tensor data
        new_header_end = fout.tell()
        new_data_offset = align_up(new_header_end, alignment)
        pad_len = new_data_offset - new_header_end
        if pad_len > 0:
            fout.write(b"\x00" * pad_len)

        # 5. Verbatim streaming copy of tensor data payload
        fin.seek(src_data_offset)
        remaining = data_size
        while remaining > 0:
            chunk = fin.read(min(CHUNK_SIZE, remaining))
            if not chunk:
                raise ValueError(f"Short read during tensor data copy: remaining={remaining}")
            fout.write(chunk)
            remaining -= len(chunk)

    os.replace(tmp_path, dst_path)

    report: dict[str, Any] = {
        "source_path": str(src_path),
        "derived_path": str(dst_path),
        "source_size": info["file_size"],
        "derived_size": dst_path.stat().st_size,
        "source_data_offset": src_data_offset,
        "derived_data_offset": new_data_offset,
        "tensor_payload_bytes": data_size,
        "renamed_tensors": rename_map,
        "compress_ratio_update": {
            "key": ratio_key,
            "index": mtp_il,
            "old_value": old_mtp_ratio,
            "new_value": new_mtp_ratio,
        },
        "verified": False,
    }

    if verify:
        dst_info = parse_gguf_structure(dst_path)
        if dst_info["tensor_count"] != info["tensor_count"]:
            raise RuntimeError("Tensor count mismatch after conversion")
        if dst_info["kv_count"] != info["kv_count"]:
            raise RuntimeError("KV count mismatch after conversion")
        if dst_info["small_meta"][ratio_key][1][mtp_il] != new_mtp_ratio:
            raise RuntimeError("compress_ratios update mismatch after conversion")

        tensor_hashes: list[dict[str, Any]] = []
        with src_path.open("rb") as f_src, dst_path.open("rb") as f_dst:
            for t_src, t_dst in zip(info["tensors"], dst_info["tensors"]):
                expected_name = rename_map.get(t_src["name"], t_src["name"])
                if t_dst["name"] != expected_name:
                    raise RuntimeError(f"Tensor name mismatch: {t_dst['name']} != {expected_name}")
                if t_dst["ne"] != t_src["ne"] or t_dst["type_id"] != t_src["type_id"] or t_dst["offset"] != t_src["offset"]:
                    raise RuntimeError(f"Tensor metadata mismatch for {t_dst['name']}")

                h_src = hash_region(f_src, info["data_offset"] + t_src["offset"], t_src["nbytes"])
                h_dst = hash_region(f_dst, dst_info["data_offset"] + t_dst["offset"], t_dst["nbytes"])
                if h_src != h_dst:
                    raise RuntimeError(f"Payload SHA-256 mismatch for {t_dst['name']}: {h_src} != {h_dst}")

                tensor_hashes.append({
                    "index": t_src["index"],
                    "source_name": t_src["name"],
                    "derived_name": t_dst["name"],
                    "ne": t_src["ne"],
                    "type_id": t_src["type_id"],
                    "type_name": t_src["type_name"],
                    "nbytes": t_src["nbytes"],
                    "sha256": h_dst,
                    "match": True,
                })

        report["verified"] = True
        report["verified_tensor_count"] = len(tensor_hashes)
        report["source_file_sha256"] = hash_file(src_path)
        report["derived_file_sha256"] = hash_file(dst_path)
        report["tensors"] = tensor_hashes

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Create upstream-compatible derived Qwen4Exp ROCmFP4 MTP GGUF")
    parser.add_argument("input", type=Path, help="Original read-only MTP draft GGUF path")
    parser.add_argument("output", type=Path, help="Derived output GGUF path (must not equal input)")
    parser.add_argument("--keep-compress-ratio", action="store_true", help="Do not update compress_ratios[48] (diagnostic only)")
    parser.add_argument("--no-verify", action="store_true", help="Skip post-write per-tensor SHA-256 verification")
    parser.add_argument("--force", action="store_true", help="Allow overwriting an existing output file")
    parser.add_argument("--manifest", type=Path, default=None, help="Optional JSON verification manifest output path")
    args = parser.parse_args()

    report = convert_mtp_gguf(
        src_path=args.input,
        dst_path=args.output,
        keep_compress_ratio=args.keep_compress_ratio,
        verify=not args.no_verify,
        force=args.force,
    )

    manifest_path = args.manifest or args.output.with_suffix(args.output.suffix + ".verify.json")
    manifest_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"OK: derived={args.output} verified={report['verified']} tensors={report.get('verified_tensor_count', 0)} manifest={manifest_path}")


if __name__ == "__main__":
    main()
