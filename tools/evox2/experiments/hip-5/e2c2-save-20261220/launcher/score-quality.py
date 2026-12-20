"""Read retained logs only. No model or benchmark process is started."""
import argparse
import csv
import hashlib
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent / 'B07-KEYS'
QUESTIONS = {f'Q{i:02d}' for i in range(1, 15)}
ANSWER = re.compile(r'^(Q[0-9]{2})=(VAL-[0-9A-F]{12})\r?$', re.M)

def read_answers(text, strict):
    matches = ANSWER.findall(text)
    ids = [q for q, _ in matches]
    if len(set(ids)) != len(ids) or any(q not in QUESTIONS for q in ids):
        raise ValueError('Duplicate or unknown question ID')
    if strict and set(ids) != QUESTIONS:
        raise ValueError('Invalid answer key')
    return dict(matches)

def score(key, off_path, on_path):
    index = json.loads((ROOT / 'index.json').read_text())[key]
    path = ROOT / index['answer_file']
    if hashlib.sha256(path.read_bytes()).hexdigest() != index['answer_sha256']:
        raise ValueError('Answer key hash mismatch')
    correct = read_answers(path.read_text(encoding='utf-8-sig'), strict=True)
    values = [read_answers(p.read_bytes().decode('latin-1'), strict=False) for p in (off_path,on_path)]
    with (ROOT / 'qwen38_mh_r1r2r3_comparison.csv').open() as file:
        prior = {r['question']:r for r in csv.DictReader(file) if r['case'] == index['case']}
    print('question\texpected\toff\ton\toff_correct\ton_correct\tD3_off\tD3_on\tD3_regression')
    for q in sorted(correct):
        a,b = (v.get(q,'<missing>') for v in values)
        old = prior[q]
        print(q,correct[q],a,b,int(a==correct[q]),int(b==correct[q]),
              '/'.join(old[f'off_r{i}'] for i in (1,2,3)),
              '/'.join(old[f'on_r{i}'] for i in (1,2,3)),old['repro_regression'],sep='\t')
    print('total',*[sum(v.get(q)==correct[q] for q in correct) for v in values],sep='\t')

def parse_ppl(raw):
    raw = re.sub(r'\x1b\[[0-9;]*m','',raw)
    if 'calculating perplexity over 48 chunks, n_ctx=4096, batch_size=2048, n_seq=1' not in raw:
        raise ValueError('Effective conditions mismatch')
    rows = re.findall(r'^[ \t]*(\d+)[ \t]+(\d+\.\d{4})[ \t]+(\d+\.\d{6})[ \t]+(\d+\.\d+)[ \t]*\r?$',raw,re.M)
    if [int(r[0]) for r in rows] != list(range(0, 196608, 4096)):
        raise ValueError('Expected all 48 complete chunks in order')
    _,ppl,mean,_ = rows[-1]
    if re.findall(r'Final estimate: PPL = (\d+\.\d{4}) ',raw) != [ppl]:
        raise ValueError('Final PPL mismatch')
    value,nll = float(ppl),float(mean)
    if not math.isfinite(value) or value < 1 or abs(math.log(value)-nll) > 0.000052:
        raise ValueError('PPL/NLL consistency error')
    return {'ppl':value,'mean_nll':nll,'chunks':48,'processed':196608,'scored':98256}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('kind',choices=['1110a','1113b','1114a','1025a','ppl'])
    p.add_argument('off',type=Path)
    p.add_argument('on',type=Path)
    args=p.parse_args()
    if args.kind!='ppl':
        score(args.kind,args.off,args.on)
        return
    off,on = [parse_ppl(f.read_text(encoding='utf-8-sig')) for f in (args.off,args.on)]
    print(json.dumps({'off':off,'on':on,'pct':100*(on['ppl']/off['ppl']-1),'limit_pct':0.5},indent=2))

if __name__=='__main__':
    main()
