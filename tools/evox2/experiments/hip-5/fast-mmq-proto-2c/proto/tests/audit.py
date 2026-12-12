import json, sys
from pathlib import Path
from verify_mmq_sidecar import verify
import pp_a0_io as pp

def rejected(label):
    try:
        verify(cap,res,side)
    except Exception:
        print('rejected', label)
        return
    raise AssertionError(label)

for side in sorted(Path(sys.argv[1]).glob('*/worker/*/mmq-numeric.json')):
    work=side.parent
    cap=work.parents[1]/'capsule.json'
    res=work/'result.json'
    r=json.loads(res.read_text())
    s=json.loads(side.read_text())
    c={k:r[k] for k in ('run_id','process_index','weights_hash','activation_hash')}
    c['plan']=dict(plan=r['plan'], schedules=json.loads((work/'schedules.json').read_text())['schedules'])
    c['build_pins']={k:{} for k in ['ggml.h','ggml-backend.h','ggml-alloc.h','ggml.lib','ggml-base.lib']}
    c['executable']='mock'
    c['build_pins']['exe']=dict(path='mock',sha256='a'*64)
    cap.write_text(json.dumps(c))
    pp.audit(c['plan'],work)
    print("CPU MODEL SIDE ONLY",json.dumps(s,sort_keys=True))
    verify(cap,res,side)
    print('existing audit + sidecar PASS',work.name)
    if work.name=='small-sentinel':
        t=s['stage2_f32_ref']
        assert t['cosine_similarity'] is None and t['p99_rel_nonzero_ref'] is None
        side.write_text(json.dumps(dict(s,stage2_f32_ref=dict(t,cosine_similarity=0))))
        rejected('zero cosine')
    if work.name=='small-valid':
        side.write_bytes((work.parents[2]/"small-edges"/"worker"/"small-edges"/side.name).read_bytes())
        rejected("different run reuse")
        side.write_text(json.dumps(s))
        tmp=Path(str(side)+'.tmp')
        tmp.touch()
        rejected('tmp')
        tmp.unlink()
        side.unlink()
        rejected('missing')
        for bad in ['{','{"x":1,"x":2}',json.dumps(s).replace('"rms": 0','"rms": NaN, "extra": 0'), '{"x":1e999}']:
            side.write_text(bad)
            rejected('JSON')
        for k in s:
            side.write_text(json.dumps({a:b for a,b in s.items() if a!=k}))
            rejected('missing '+k)
        for k in ('exe_sha256','weights_hash','activation_hash','output_hash','pid','process_index','creation_filetime','run_id'):
            side.write_text(json.dumps(dict(s,**{k:0 if type(s[k]) is int else '0'*len(s[k])})))
            rejected(k)
        for k,v in [('stage1_q8_1',{'passed':1}),('fixture',{'step':1}),('stage2_f32_ref',{'rms':float('nan')})]:
            side.write_text(json.dumps(dict(s,**{k:dict(s[k],**v)})))
            rejected(k)
    side.write_text(json.dumps(s))
