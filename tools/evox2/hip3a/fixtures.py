#!/usr/bin/env python3
import argparse
import ctypes as ct
import hashlib
import math
import os
from pathlib import Path
import re
import struct
from typing import NamedTuple


class Case(NamedTuple):
    id: str
    route: str
    k: int
    rows: int
    pitch: int
    weight_prefix: int
    count: int
    index_prefix: int


NUMERICAL = {'DIRECT', 'INDEX_CPU', 'INDEX_PIN'}
SCHEDULED = {'INDEX_CPU', 'INDEX_PIN', 'OUTPUT_PIN'}
POISON = 0xA5


def catalog() -> list[Case]:
    cases = []
    for line in Path(__file__).with_name('cases.inc').read_text(encoding='ascii').splitlines():
        if line.startswith('//'):
            continue
        match = re.fullmatch(r'CASE\("([0-9A-Z-]+)",\s*([A-Z_]+),\s*([\d, ]+)\)', line)
        if not match:
            raise ValueError(f'invalid catalog line: {line}')
        case_id, route, fields = match.groups()
        cases.append(Case(case_id, route, *map(int, fields.split(','))))
    if len({c.id for c in cases}) != len(cases):
        raise ValueError('duplicate case ID')
    return cases


def pack(codes: list[int], scales: tuple[int, int]) -> bytes:
    return sum(code << (3*j) for j, code in enumerate(codes)).to_bytes(12, 'little') + bytes(scales)


def fixture(c: Case) -> tuple[bytes, list[int]]:
    row_bytes = c.k // 32 * 14
    rows = c.rows + c.weight_prefix
    packed = bytearray([POISON] * ((rows - 1)*c.pitch + row_bytes))
    for r in range(c.rows):
        for b in range(c.k // 32):
            if c.id == '3-X':
                codes = [j % 8 for j in range(32)]
                scales = 2*r, 2*r + 1
            elif c.id == '3':
                codes = [j % 8 for j in range(32)]
                scales = [(0, 56), (1, 7), (8, 126), (126, 0)][r]
            else:
                codes = [(j + 3*r + b + j//8) % 8 for j in range(32)]
                scales = 1 + 21*r + 3*b, 126 - 19*r - 2*b
            pos = (r + c.weight_prefix)*c.pitch + 14*b
            packed[pos:pos + 14] = pack(codes, scales)

    active = list(range(c.rows - 1, -1, -1)) if c.id == '3-X' else [3, 0, 3] if c.id == '3' else [0, 2, 2]
    if len(active) != c.count or any(i < 0 or i >= c.rows for i in active):
        raise ValueError('index outside [0, R)')
    return bytes(packed), [-99]*c.index_prefix + active + [-99]*c.index_prefix


def load_codec(path: Path) -> ct.CDLL:
    lib = ct.CDLL(str(path.resolve(strict=True)))
    lib.rocmfpx_dequantize_row_fp3.argtypes = [ct.c_void_p, ct.POINTER(ct.c_float), ct.c_int64]
    lib.rocmfpx_dequantize_row_fp3.restype = None
    lib.rocmfpx_validate_row_data_fp3.argtypes = [ct.c_void_p, ct.c_size_t]
    lib.rocmfpx_validate_row_data_fp3.restype = ct.c_bool
    return lib


def reference(c: Case, data: tuple[bytes, list[int]], lib: ct.CDLL) -> bytes:
    packed, indices = data
    source = ct.create_string_buffer(packed)
    out = (ct.c_float * c.k)()
    rows = []
    for i in indices[c.index_prefix:c.index_prefix + c.count]:
        offset = (i + c.weight_prefix)*c.pitch
        lib.rocmfpx_dequantize_row_fp3(ct.byref(source, offset), out, c.k)
        if any(not math.isfinite(x) for x in out):
            raise ValueError('non-finite CPU reference')
        rows.append(struct.pack(f'<{c.k}f', *out))
    return b''.join(rows)


def check_reference(c: Case, data: tuple[bytes, list[int]], expected: bytes, lib: ct.CDLL) -> None:
    packed, _ = data
    row_bytes = c.k // 32 * 14
    if len(expected) != 4*c.k*c.count:
        raise ValueError('reference length')
    if packed[:c.weight_prefix*c.pitch] != bytes([POISON])*c.weight_prefix*c.pitch:
        raise ValueError('weight view prefix')
    for r in range(c.weight_prefix, c.weight_prefix + c.rows - 1):
        if packed[r*c.pitch + row_bytes:(r + 1)*c.pitch] != bytes([POISON])*(c.pitch - row_bytes):
            raise ValueError('row padding')
    if c.id != '3-X':
        other = expected[:4*c.k] if c.id == '3' else expected[-8*c.k:-4*c.k]
        if expected[-4*c.k:] != other:
            raise ValueError('repeated index disagrees')
        if c.id == '3' and packed[:12] != bytes.fromhex('88 c6 fa')*4:
            raise ValueError('FP3 byte order')
        return

    # Verify signed zeros and the validator's separate contract for every scale byte.
    for scale in range(256):
        block = ct.create_string_buffer(pack([j % 8 for j in range(32)], (scale, scale)))
        if lib.rocmfpx_validate_row_data_fp3(block, 14) != (scale < 127):
            raise ValueError(('invalid verifier result', scale))
        row = 127 - scale//2
        start = (row*32 + 16*(scale % 2))*4
        decoded = expected[start:start + 64]
        factor = 0.0 if scale >= 127 else math.ldexp((scale & 7) + (8 if scale >= 8 else 0), max(1, scale//8) - 11)
        known = struct.pack('<8f', *(factor*m for m in (0, 1, 2, 4, 0, -1, -2, -4)))
        if decoded != known*2:
            raise ValueError(('scale/code or signed zero mismatch', scale))


def gpu(c: Case, data: tuple[bytes, list[int]], expected: bytes, path: Path) -> None:
    packed, ids = data
    lib = ct.CDLL(str(path))
    cpu = None
    if c.route in SCHEDULED:
        registry = ct.CDLL(str(path.with_name('ggml.dll').resolve(strict=True)))
        registry.ggml_backend_load.argtypes = [ct.c_char_p]
        registry.ggml_backend_load.restype = ct.c_void_p
        cpu = registry.ggml_backend_load(os.fsencode(path.with_name('ggml-cpu.dll').resolve(strict=True)))
        if not cpu:
            raise RuntimeError('CPU backend registration failed')
    run = lib.evox2_hip3a_case
    run.argtypes = [ct.c_void_p, ct.c_char_p, ct.c_void_p, ct.c_size_t,
                    ct.POINTER(ct.c_int32), ct.c_size_t, ct.c_void_p, ct.c_size_t]
    run.restype = ct.c_int
    out = ct.create_string_buffer(len(expected)) if expected else None
    done = run(cpu, c.id.encode('ascii'), packed, len(packed), (ct.c_int32*len(ids))(*ids), len(ids), out, len(expected))
    if done != 1:
        raise RuntimeError('expected one exact case')
    if out is not None and out.raw != expected:
        # Bitwise comparison also rejects NaN/Inf and checks the sign of zeros.
        actual = struct.unpack(f'<{len(expected)//4}I', out.raw)
        wanted = struct.unpack(f'<{len(expected)//4}I', expected)
        i = next(i for i, (a, b) in enumerate(zip(actual, wanted)) if a != b)
        raise ValueError(f'FP3 mismatch at output {i}: {actual[i]:08x} != {wanted[i]:08x}')


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['enumerate', 'reference', 'gpu'])
    parser.add_argument('--case', choices=[c.id for c in catalog()])
    parser.add_argument('--codec', type=Path)
    parser.add_argument('--dll', type=Path)
    args = parser.parse_args()
    cases = [c for c in catalog() if not args.case or c.id == args.case]
    if args.mode == 'enumerate':
        for c in cases:
            print(*c, 'numerical' if c.route in NUMERICAL else 'allocation-only')
        return
    if args.mode == 'reference':
        if not args.codec or (args.case and cases[0].route not in NUMERICAL):
            parser.error('reference requires --codec and a numerical case when --case is given')
        lib = load_codec(args.codec)
        for c in cases:
            if c.route in NUMERICAL:
                data = fixture(c)
                expected = reference(c, data, lib)
                check_reference(c, data, expected, lib)
                print('REFERENCE', c.id, 'SHA256', hashlib.sha256(expected).hexdigest())
        return
    if not args.case or not args.dll or os.name != 'nt' or args.codec:
        parser.error('gpu requires Windows, one exact case and the explicit test DLL')
    c = cases[0]
    print(*c, flush=True)
    path = args.dll.resolve(strict=True)
    data = fixture(c)
    with os.add_dll_directory(str(path.parent)):
        if c.route in NUMERICAL:
            lib = load_codec(path.with_name('ggml-base.dll'))
            expected = reference(c, data, lib)
            check_reference(c, data, expected, lib)
            gpu(c, data, expected, path)
            print('PASS', c.id, 'reference SHA256', hashlib.sha256(expected).hexdigest())
        else:
            gpu(c, data, b'', path)
            print('PASS', c.id, 'allocation-only')


if __name__ == '__main__':
    main()
