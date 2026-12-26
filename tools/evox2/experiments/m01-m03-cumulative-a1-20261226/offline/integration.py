from inject import *
import subprocess as sub,re,uuid,sys
top=P('scratch').resolve()
host=P('../b4-20261202/work/pwsh/pwsh').resolve()
env0=os.environ.copy()
env0['TMPDIR']='/tmp'
driver='Invoke-AttendedBatch.ps1'
entry='Invoke-Attended.ps1'
access='Evox2.AttendedGate.ps1'
def adapt(work):
 work.mkdir()
 for n in ('ATTENDED-RUNS.json','Test-AttendedInputs.ps1','Read-PpEventDelta.ps1'):
  shutil.copyfile(cl/n,work/n)
 stub=loadps(cl/access)
 src=stub[:stub.index('    $stub=$stub.Replace(')] if '    $stub=$stub.Replace(' in stub else stub
 text=loadps(P('Test-A1.ps1'))
 pre=text[text.index("$isolated='Global"):text.index("[IO.File]::WriteAllText((Join-Path $dir 'isolated.ps1')")]
 code="""$ErrorActionPreference='Stop'
$dir=$PSScriptRoot
$gate = Join-Path $dir 'src.txt'
$stub=[IO.File]::ReadAllText($gate)
"""+pre+r"""
[IO.File]::WriteAllText((Join-Path $dir 'Evox2.AttendedGate.ps1'),$stub,[Text.UTF8Encoding]::new($true))
. (Join-Path $dir 'Evox2.AttendedGate.ps1')
$cases=Get-Content -LiteralPath (Join-Path $dir 'ATTENDED-RUNS.json') -Raw|ConvertFrom-Json
$items=@(foreach ($key in 'b03-off','b03-on') {
    $proof=Get-A1Digest (ConvertTo-Json -InputObject $cases.$key -Compress -Depth 16)
    @{case=$key;verdict='SAFETY_CONFIRMED';prior_runs=1;evidence_sha256=('a'*64);definition_sha256=$proof}
})
@{schema=1;kind='Batch';status='APPROVED';cases=$items}|ConvertTo-Json -Depth 7|Set-Content -Encoding UTF8 -LiteralPath (Join-Path $dir 'APPROVED-SEQUENCE.json')
"""
 src=once(src,canonical,str(work))
 (work/'src.txt').write_text(src)
 emit(work/'setup.ps1',code)
 sub.run([host,'-NoProfile','-File',work/'setup.ps1'],check=True,env=env0)
 only=work/access
 isolatedGate=once(loadps(only),sha(cl/'APPROVED-SEQUENCE.json'),sha(work/'APPROVED-SEQUENCE.json'))
 emit(only,isolatedGate)
 dummy=loadps(launcher/'tests/Dummy-InvokeAttended.ps1')
 dummy=once(dummy,'[switch]$OperatorReady)',r"""[switch]$OperatorReady,
    [switch]$ExclusiveSessionConfirmed,[string]$ApprovedSequenceHash,[int]$SupervisorId,
    [string]$DispatchToken,[string]$ParentBatchId,[int]$SlotIndex)""")
 dummy=once(dummy,"$log = Join-Path $PSScriptRoot 'calls'",r"""
. (Join-Path $PSScriptRoot 'Evox2.AttendedGate.ps1')
$catalog=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'ATTENDED-RUNS.json') -Raw|ConvertFrom-Json
$permit=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'APPROVED-SEQUENCE.json') -Raw|ConvertFrom-Json
$sequence=@($permit.cases | ForEach-Object { $_.case })
Assert-A1Order $sequence $catalog $permit 'Batch' $ApprovedSequenceHash
Assert-A1 ($ExclusiveSessionConfirmed -and $Case -ceq $sequence[$SlotIndex]) 'Approved slot'
$parentProcess=Receive-A1Grant $SupervisorId $DispatchToken $ParentBatchId $SlotIndex $Case $ExpectedBootFileTime $TargetLuid $ReviewedSystem $ReviewedApplication $ApprovedSequenceHash
if ($parentProcess.HasExited) { throw 'Lost owner' }
$log = Join-Path $PSScriptRoot 'calls'""")
 emit(work/entry,dummy)
 text=loadps(cl/driver)
 assert 'models' not in dummy
 for n in [entry,access,'APPROVED-SEQUENCE.json']:
  text=once(text,sha(cl/n),sha(work/n))
 text=text.replace("Join-Path $PSHOME 'powershell.exe'","'"+str(host)+"'").replace("    Check-Session","    # fixture login")
 text=text.replace("[Threading.Mutex]::new($false,$name)","[Threading.Mutex]::new($false)")
 emit(work/driver,text)
def execute(work,scenario,labels,code,expectedCalls):
 (work/'scenario').write_text(scenario)
 assert not (work/'Test-Preparation.ps1').exists()
 args="& ./Invoke-AttendedBatch.ps1 -Mode Run -Cases "+labels+" -TargetLuid luid_0x00000000_0x00000001 -ExpectedBootFileTime 123 -ReviewedSystem 10 -ReviewedApplication 20 -OperatorReady -ExclusiveSessionConfirmed -ApprovedSequenceHash "+sha(work/'APPROVED-SEQUENCE.json')+";exit $LASTEXITCODE"
 proc=sub.run([host,'-NoProfile','-NonInteractive','-Command',args],cwd=work,capture_output=True,timeout=52,env=env0)
 print(scenario,proc.returncode,proc.stdout.decode()[-54:],proc.stderr.decode()[:148])
 calls=(work/'calls').read_text().splitlines() if (work/'calls').exists() else []
 if proc.returncode!=code or calls!=expectedCalls:
  for f in work.glob('batches/*/*.err'):print(f.read_text()[:281])
  raise AssertionError((scenario,calls))
 print('PASS',scenario,'exit and order')
 if code==1:assert not (work/'batches').exists()
 else:
  v=json.load(open(next(work.glob('batches/*/batch-state.json'))))
  assert len(list(work.glob('batches/*/*.owner.json')))==len(calls)
  if code==2:
   assert v['status']=='HALTED_HOLD' and (work/'trial.owner').read_text().startswith('HOLD|')
  else:assert v['status']=='COMPLETED_REVIEW_REQUIRED' and not (work/'trial.owner').exists() and v['cursor']['Application']==22
 print('PASS',scenario,'durable decision')
if __name__=='__main__':
 for spec in [('ok','b03-off,b03-on',0,['b03-off 10 20','b03-on 10 21']),('hold1','b03-off,b03-on',2,['b03-off 10 20']),('reverse','b03-on,b03-off',1,[]),('gap','b03-off,b03-on',2,['b03-off 10 20'])]:
  w=top/('live'+uuid.uuid4().hex);adapt(w);execute(w,*spec)
