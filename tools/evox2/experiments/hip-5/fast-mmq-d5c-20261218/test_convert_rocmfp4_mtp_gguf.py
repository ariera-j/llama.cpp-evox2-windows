#!/usr/bin/env python3
"""Unit tests for convert_rocmfp4_mtp_gguf.py using synthetic GGUF v3 fixtures."""

from __future__ import annotations

import hashlib
import os
import struct
import tempfile
import unittest
from pathlib import Path

from convert_rocmfp4_mtp_gguf import (
    GGUF_MAGIC,
    align_up,
    convert_mtp_gguf,
    hash_file,
    parse_gguf_structure,
)


def _write_str(buf: bytearray, s: str) -> None:
    b = s.encode("utf-8")
    buf.extend(struct.pack("<Q", len(b)))
    buf.extend(b)


def _build_synthetic_mtp_gguf(path: Path) -> dict[str, bytes]:
    alignment = 32
    ratios = [4 if (i + 1) % 4 == 0 else 0 for i in range(48)] + [0]
    kv_buf = bytearray()
    kv_count = 0

    def add_kv_str(k: str, v: str) -> None:
        nonlocal kv_count
        _write_str(kv_buf, k)
        kv_buf.extend(struct.pack("<I", 8))
        _write_str(kv_buf, v)
        kv_count += 1

    def add_kv_u32(k: str, v: int) -> None:
        nonlocal kv_count
        _write_str(kv_buf, k)
        kv_buf.extend(struct.pack("<II", 4, v))
        kv_count += 1

    def add_kv_u32_arr(k: str, vals: list[int]) -> None:
        nonlocal kv_count
        _write_str(kv_buf, k)
        kv_buf.extend(struct.pack("<IIQ", 9, 4, len(vals)))
        for x in vals:
            kv_buf.extend(struct.pack("<I", x))
        kv_count += 1

    add_kv_str("general.architecture", "qwen4exp")
    add_kv_u32("qwen4exp.block_count", 49)
    add_kv_u32("qwen4exp.nextn_predict_layers", 1)
    add_kv_u32("general.file_type", 103)
    add_kv_u32_arr("qwen4exp.attention.compress_ratios", ratios)

    # 5 synthetic tensors including custom type 101 (Q4_0_ROCMFP4_FAST: 32 elems = 17 B)
    tensor_specs = [
        ("output_hc_down.weight", [64, 4], 101, 2 * 4 * 17),
        ("output_hc_norm.weight", [64], 0, 64 * 4),
        ("output_hc_up.weight", [32, 64], 101, 1 * 64 * 17),
        ("blk.48.nextn.eh_proj.weight", [64, 32], 101, 2 * 32 * 17),
        ("blk.48.indexer.k_norm.weight", [32], 0, 32 * 4),
    ]

    payloads: dict[str, bytes] = {}
    ti_buf = bytearray()
    data_buf = bytearray()
    rel_offset = 0
    for idx, (name, ne, ttype, nbytes) in enumerate(tensor_specs):
        raw = bytes(((idx * 37 + j * 13) & 0xFF) for j in range(nbytes))
        payloads[name] = raw
        _write_str(ti_buf, name)
        ti_buf.extend(struct.pack("<I", len(ne)))
        for d in ne:
            ti_buf.extend(struct.pack("<Q", d))
        ti_buf.extend(struct.pack("<IQ", ttype, rel_offset))
        data_buf.extend(raw)
        aligned_end = align_up(len(data_buf), alignment)
        if aligned_end > len(data_buf):
            data_buf.extend(b"\x00" * (aligned_end - len(data_buf)))
        rel_offset = aligned_end

    header = GGUF_MAGIC + struct.pack("<IQQ", 3, len(tensor_specs), kv_count)
    pre_data = header + bytes(kv_buf) + bytes(ti_buf)
    data_offset = align_up(len(pre_data), alignment)
    pad = b"\x00" * (data_offset - len(pre_data))
    path.write_bytes(pre_data + pad + bytes(data_buf))
    return payloads


class TestConvertRocmFp4MtpGguf(unittest.TestCase):
    def test_convert_and_verify_payload_sha256(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "orig.gguf"
            dst = Path(td) / "derived.gguf"
            payloads = _build_synthetic_mtp_gguf(src)
            src_sha_before = hash_file(src)

            report = convert_mtp_gguf(src, dst, verify=True)

            self.assertEqual(hash_file(src), src_sha_before)
            self.assertTrue(report["verified"])
            self.assertEqual(report["verified_tensor_count"], 5)
            self.assertEqual(report["compress_ratio_update"]["old_value"], 0)
            self.assertEqual(report["compress_ratio_update"]["new_value"], 4)

            dst_info = parse_gguf_structure(dst)
            names = [t["name"] for t in dst_info["tensors"]]
            self.assertIn("blk.48.nextn.hc_head_norm.weight", names)
            self.assertIn("blk.48.nextn.hc_head_down.weight", names)
            self.assertIn("blk.48.nextn.hc_head_up.weight", names)
            self.assertNotIn("output_hc_norm.weight", names)
            self.assertEqual(dst_info["small_meta"]["qwen4exp.attention.compress_ratios"][1][48], 4)

            for row in report["tensors"]:
                expected_sha = hashlib.sha256(payloads[row["source_name"]]).hexdigest()
                self.assertEqual(row["sha256"], expected_sha)

    def test_refuses_inplace_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "orig.gguf"
            _build_synthetic_mtp_gguf(src)
            with self.assertRaises(ValueError):
                convert_mtp_gguf(src, src, force=True)

    def test_refuses_existing_output_without_force(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "orig.gguf"
            dst = Path(td) / "derived.gguf"
            _build_synthetic_mtp_gguf(src)
            dst.write_bytes(b"placeholder")
            with self.assertRaises(FileExistsError):
                convert_mtp_gguf(src, dst, force=False)


if __name__ == "__main__":
    unittest.main()
