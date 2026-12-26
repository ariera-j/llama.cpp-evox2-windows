from testpins import *
import tempfile,contextlib,sys,os,subprocess as sub,collections
here=P.cwd()
engine=P('../b4-20261202/work/pwsh/pwsh').resolve()
env=os.environ.copy()
env.update(POWERSHELL_TELEMETRY_OPTOUT='1',POWERSHELL_UPDATECHECK='Off',XDG_CONFIG_HOME=str(here/'cache'),XDG_CACHE_HOME=str(here/'cache'),XDG_DATA_HOME=str(here/'cache'),TMPDIR=str(here/'scratch'))
def ps(args,work,good=True):
 r=sub.run([engine,'-NoLogo','-NoProfile','-NonInteractive',*args],cwd=work,env=env,capture_output=True,timeout=40)
 if bool(r.returncode)==good:raise RuntimeError(str(args[:3])+' '+str(r.returncode)+' '+r.stderr.decode()[:268])
 return r
def demand(cond,desc):
 if not cond:raise AssertionError(desc)
 print("PASS",desc)
def snapshot(tree):return {str(p.relative_to(tree)):sha(p) if p.is_file() else '-' for p in tree.rglob('*')}
def manual(candidate,public):
 d=candidate
 launch=d/'launcher'
 allplan=json.loads((launch/'ATTENDED-RUNS.json').read_bytes())
 path=launch.resolve()
 old=snapshot(d)
 plan=ps(['-File','./Test-Preparation.ps1','-Mode','Plan'],path)
 text=plan.stdout.decode('utf-8-sig')
 report=text[text.index('[\n'):]
 cases=json.loads(report)
 assert len(cases)==len(allplan)
 for i,cell in enumerate(cases):
  label=cell['case']
  assert allplan[label]==cell['invocation'],label
  demand(cell['run_id']==allplan[label]['run_id'] and cell['wall_seconds']==allplan[label]['wall_seconds'],'unmodified child Plan '+label)
 line=','.join(allplan)
 batch=ps(['-Command',"""& ./Invoke-AttendedBatch.ps1 -Mode Plan -Cases (('"""+line+"""').Split(',')) -MaxRuns 21 | ConvertTo-Json -Depth 5"""],path)
 cells=json.loads(batch.stdout.decode('utf-8-sig'))
 assert [v['case'] for v in cells]==list(allplan)
 assert [v['run_id'] for v in cells]==[v['run_id'] for v in cases]
 demand(collections.Counter(c['preparation_status'] for c in cells)=={'HOLD':4,'READY':17},'unmodified Batch Plan 21 / 17 READY / 4 HOLD')
 tsv(public/'OFFLINE-PLAN.tsv',list(cells[0]),[x.values() for x in cells])
 demand(old==snapshot(d),'Plan zero files or directories changed')
 for arg in ['b03-off,b03-off','no-such-case','../../trial']:
  ps(['-Command',"""& ./Invoke-AttendedBatch.ps1 -Mode Plan -Cases (('"""+arg+"""').Split(','))"""],path,False)
  demand(old==snapshot(d),'Plan invalid case fail without output files '+arg)
 for rel in ['APPROVED-SEQUENCE.json','ATTENDED-RUNS.json','Evox2.AttendedGate.ps1','Invoke-Attended.ps1','Test-AttendedInputs.ps1','Read-PpEventDelta.ps1']:
  p=path/rel
  raw=p.read_bytes()
  try:
   p.write_bytes(raw+b' ')
   err=ps(['-File','./Invoke-AttendedBatch.ps1','-Cases','b03-off'],path,False)
   demand(b'Asset changed' in err.stderr,'parent rejects drift '+rel)
  finally:p.write_bytes(raw)
 for rel in ['Read-PpEventDelta.ps1','Test-AttendedInputs.ps1','APPROVED-SEQUENCE.json','ATTENDED-RUNS.json','Evox2.AttendedGate.ps1']:
  p=path/rel
  raw=p.read_bytes()
  try:
   p.write_bytes(raw+b' ')
   err=ps(['-File','./Invoke-Attended.ps1','-Mode','Check','-Case','b03-off'],path,False)
   demand('mismatch' in err.stderr.decode().lower() or b'A1 pin' in err.stderr,'direct pin mismatch '+rel)
  finally:p.write_bytes(raw)
 for rel in ['RUNTIME-PINS.json','FIXED-INPUTS.json','TOOL-PINS.json','ATTENDED-RUNS.json']:
  p=path/rel;raw=p.read_bytes()
  try:
   p.write_bytes(raw+b' ')
   err=ps(['-File','./Test-AttendedInputs.ps1','-Case','b03-off','-StaticOnly'],path,False)
   demand(b'SHA256 mismatch' in err.stderr,'static pin mismatch '+rel)
  finally:p.write_bytes(raw)
 p=path/'Invoke-Attended.ps1';raw=p.read_bytes()
 try:
  p.write_bytes(raw[3:])
  bad=ps(['-File','./Test-Preparation.ps1','-Mode','Plan'],path,False)
  demand(b'BOM' in bad.stderr,'missing PS BOM blocks preparation')
 finally:p.write_bytes(raw)
 demand(old==snapshot(d),'scratch restoration + no runs/batches created')
 # No call to Mode Run, no hardware probing. This file only inspects static fixture bytes.
 def reject(t,why):
  try:
   with contextlib.redirect_stdout(io.StringIO()):verify(d,launch)
  except (AssertionError,OSError,KeyError):pass
  else:raise AssertionError(why)
  print('PASS fails closed',why)
 with contextlib.redirect_stdout(io.StringIO()):verify(d,launch)
 mon=d/b/'Monitor-LlamaProcess.M01.ps1'
 for key in [mon,d/b/'Evox2.Memory.psm1',d/b/'Evox2.RamDetail.psm1',d/b/'safety/Evox2.SafetyGuard.psm1',d/diag/'Read-Evox2InvestigationState.ps1',launch/'TOOL-PINS.json',launch/'Invoke-AttendedBatch.ps1']:
  raw=key.read_bytes()
  try:
   key.write_bytes(raw+b' ' if key.name!='Invoke-AttendedBatch.ps1' else raw.replace(sha(launch/'Invoke-Attended.ps1').encode(),b'f'*64))
   reject(key,key.name+' tampered')
   key.unlink()
   reject(key,key.name+' absent')
  finally:key.write_bytes(raw)
 renamed=mon.with_name('Monitor-LlamaProcess.ps1')
 mon.rename(renamed)
 try:reject(mon,'wrong alias cannot satisfy M01')
 finally:renamed.rename(mon)
 demand(snapshot(d)==old,'inventory restored')
if __name__=='__main__':
 path=P('scratch/static asset tests')
 shutil.copytree('stage',path)
 manual(path,pub)

