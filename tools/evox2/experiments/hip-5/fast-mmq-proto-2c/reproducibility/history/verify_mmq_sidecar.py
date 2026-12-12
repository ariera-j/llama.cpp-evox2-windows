"""Supplemental post-audit only. Run after the pinned supervisor passes."""
import json
import math
import os
from pathlib import Path
import re
import sys


def need(ok, what):
    if not ok:
        raise ValueError(what)


def unique(pairs):
    obj = dict(pairs)
    need(len(obj) == len(pairs), 'duplicate key')
    return obj


def finite(token):
    value = float(token)
    need(math.isfinite(value), 'nonfinite number')
    return value


def read(path):
    need(path.is_file() and not path.is_symlink(), str(path))
    return json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=unique,
                      parse_constant=finite, parse_float=finite)


def same(a, b, key):
    need(json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True), key)


def verify(capsule, result, side):
    need(not os.path.lexists(str(side)+'.tmp'), 'pending sidecar')
    c, r, s = map(read, (capsule, result, side))
    rid = c['run_id']
    need(re.fullmatch('[a-zA-Z0-9_-]{1,80}', rid) and side.name == 'mmq-numeric.json'
         and result == side.with_name('result.json') and side.parent.name == rid
         and side.parent.parent.name == 'worker', 'worker path')
    need(r['schema'] == 'pp-a0-result-v1' and r['status'] == 'PASS', 'result')
    same(c['plan']['plan'], r['plan'], 'plan')
    pins = c['build_pins']
    need(set(pins) == {'ggml.h','ggml-backend.h','ggml-alloc.h','ggml.lib','ggml-base.lib','exe'}
         and pins['exe']['path'] == c['executable'], 'pins')
    sha = pins['exe']['sha256']
    need(re.fullmatch('[0-9a-f]{64}', sha), 'EXE')
    expected = dict(schema='pp-a0-mmq-numeric-v1', numeric_contract='stage1-q8_1-proto-only',
                    quality_gate_status='not_evaluated_proto_only', exe_sha256=sha)
    for k in ('run_id','process_index','pid','creation_filetime','weights_hash','activation_hash'):
        expected[k] = r[k]
        if k not in ('pid','creation_filetime'):
            same(c[k], r[k], k)
    for k in ('pid','process_index'):
        need(type(r[k]) is int and 0 < r[k] < 2**32, k)
    ft = r['creation_filetime']
    need(re.fullmatch('[1-9][0-9]{0,19}', ft) and int(ft) < 2**64, 'filetime')
    n = r['numeric']
    expected['output_hash'] = n['output_hash']
    for k in ('weights_hash','activation_hash','output_hash'):
        need(re.fullmatch('[0-9a-f]{16}', expected[k]), k)
    cfg = r['plan']['config']
    last = c['plan']['schedules'][-1]
    same(n['step'], last['step'], 'step')
    expected['fixture'] = {k:cfg[k] for k in ('distribution','tokens','active','pitch','offset','seed','mode')}
    expected['fixture']['step'] = n['step']
    first = {k:n[k] for k in ('compared','mismatch','nonfinite','sentinel_mismatch',
                               'max_abs','max_bound_fraction','rms')}
    need(type(n['compared']) is int and n['compared'] > 0 and n['max_bound_fraction'] <= 1
         and n['first_mismatch'] is None, 'Stage 1')
    for k in ('mismatch','nonfinite','sentinel_mismatch'):
        same(first[k], 0, k)
    for k in ('max_abs','max_bound_fraction','rms'):
        need(type(first[k]) in (int,float) and first[k]>=0, k)
    expected['stage1_q8_1'] = dict(first, passed=True)
    t = s['stage2_f32_ref']
    expected['stage2_f32_ref'] = t
    same(s, expected, 'sidecar identity/schema or Stage 1')
    fields = {'compared','nonzero_ref_count','max_abs','max_rel_nonzero_ref','p99_rel_nonzero_ref',
              'rms','cosine_similarity','ref_norm_l2','actual_norm_l2'}
    need(set(t)==fields, 'Stage 2 keys')
    same(t['compared'], n['compared'], 'coverage')
    nz = t['nonzero_ref_count']
    need(type(nz) is int and 0 <= nz <= n['compared'], 'nonzero count')
    for k in fields-{'cosine_similarity','p99_rel_nonzero_ref'}:
        need(type(t[k]) in (int,float) and 0 <= t[k] and math.isfinite(t[k]), k)
    need(bool(nz)==bool(t['ref_norm_l2']), 'norm')
    p, mx = t['p99_rel_nonzero_ref'], t['max_rel_nonzero_ref']
    need((type(p) in (int,float) and 0 <= p <= mx) if nz else (p is None and mx==0), 'p99')
    cos = t['cosine_similarity']
    if nz and t['actual_norm_l2']:
        need(type(cos) in (int,float) and abs(cos)<=1.000000001, 'cosine')
    else:
        need(cos is None, 'undefined cosine')


if __name__ == '__main__':
    try:
        verify(*map(Path, sys.argv[1:]))
    except Exception as exc:
        sys.exit('FAIL '+str(exc))
    print('PASS supplemental MMQ audit only')
