import csv
import hashlib
import json
from pathlib import Path
import re

root=Path(__file__).resolve().parent
raw=root/'evidence/Build-final'
stage=root/'stage'

def text(name):
    data=(raw/name).read_bytes()
    if data.startswith(b"\xff\xfe"):
        return data.decode("utf-16")
    return data.decode("utf-8-sig")

def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as file:
        return list(csv.DictReader(file,delimiter='\t'))

def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()

want={d['relative_path']:d for d in rows(stage/'pp-source/h3n-expected-runtime.tsv')}
observed=rows(raw/'runtime-pins.tsv')
assert len(want)==len(observed)==261
assert set(want)=={r['relative_path'] for r in observed}
for row in observed:
    ref=want[row['relative_path']]
    assert (row['category'],row['bytes']) == (ref['category'],ref['bytes'])
    assert row['source_sha256']==row['stage_sha256']==ref['sha256']

def lib_symbols(name):
    return {m[1].removeprefix('__imp_') for line in text(name+'-lib.stdout').splitlines()
            if (m:=re.fullmatch(r'\s*[0-9A-Fa-f]+\s+(\S+)\s*',line))}

def exports(name):
    return {m[1] for line in text(name+'-exports.stdout').splitlines()
            if (m:=re.match(r'\s*\d+\s+[0-9A-Fa-f]+\s+[0-9A-Fa-f]+\s+(\S+)',line))}

dll_names=[name for name,row in want.items() if row['category']=='dll']
libraries={name: lib_symbols(name)&exports(name) for name in ('ggml','ggml-base')}
required=(stage/'pp-source/required-abi.txt').read_text().splitlines()
resolved={sym:[library for library,values in libraries.items() if sym in values] for sym in required}
assert len(resolved)==39 and all(resolved.values()), [k for k,v in resolved.items() if not v]
assert 'ggml_backend_init' in exports('ggml-hip')
dependencies={name:sorted(set(re.findall(r'^\s*([\w.-]+\.dll)\s*$',text(name[:-4]+'-dependents.stdout'),re.M|re.I)),
                          key=str.casefold) for name in dll_names}
print(json.dumps(dict(observed_runtime_files=len(observed),dll=len(dll_names),data=len(observed)-len(dll_names),
    h3n_build_manifest_sha256=digest(raw/'h3n-evox2-build.json'),ggml_import_lib_export_owners=resolved,
    dynamic_hip_entry='ggml_backend_init',static_dependencies=dependencies,
    observed_worker_modules=False,independent_exe_built=False),indent=2))
