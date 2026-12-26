from pathlib import Path as P
import os,hashlib,subprocess as sp,csv,json,shutil
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
base=P('base')
root=P('candidate')
l=P('tools/evox2/experiments/hip-5/e2c2-save-20261220/launcher')
b=P('tools/evox2/benchmark')
diag=P('tools/evox2/experiments/m19-investigation')
launcher=base/l
