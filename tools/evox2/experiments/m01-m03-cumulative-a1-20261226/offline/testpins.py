from inject import *
import zipfile,io
def row(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def readcsv(x):return list(csv.DictReader(open(x),delimiter='\t'))
def bom(p):return p.read_bytes().startswith(b'\xef\xbb\xbf')
def extract(path):return json.loads(path.read_bytes())
def tsv(path,header,values):
 with open(path,'w',encoding='utf-8',newline='') as f:
  w=csv.writer(f,delimiter='\t',lineterminator='\n');w.writerow(header);w.writerows(values)
def verify(d,launch,store=False):
 audit=[];receipts=[]
 def prove(success,name):
  if not success: raise AssertionError(name)
  print('PASS',name)
 names=['Invoke-Attended.ps1','Invoke-AttendedBatch.ps1','Test-AttendedInputs.ps1','Read-PpEventDelta.ps1','Evox2.AttendedGate.ps1','ATTENDED-RUNS.json','APPROVED-SEQUENCE.json','RUNTIME-PINS.json','FIXED-INPUTS.json','TOOL-PINS.json']
 for n in names:prove((launch/n).is_file() and not (launch/n).is_symlink(),'required '+n)
 def edges(parent,dep,asset):
  value=sha(asset)
  src=loadps(launch/parent)
  prove(value in src and src.count(value)==1,parent+' -> '+dep)
  audit.append((parent,dep,value,'embedded','PASS'))
 for k in names[5:6]+names[7:]:edges(names[2],k,launch/k)
 for k in names[2:7]:edges(names[0],k,launch/k)
 monitor=d/b/'Monitor-LlamaProcess.M01.ps1'
 edges(names[0],monitor.name,monitor)
 for k in [names[0],*names[2:7]]:edges(names[1],k,launch/k)
 prove(re.search(r"'Invoke-AttendedBatch.ps1'=\(Digest \$PSCommandPath\)",loadps(launch/names[1])),'Batch digest in resume identity')
 prove('approval=$ApprovedSequenceHash; assets=$pins;' in loadps(launch/names[1]),'Resume binds approval')
 for k in (names[3],names[5],names[7],names[8]):prove((launcher/k).read_bytes()==(launch/k).read_bytes(),k+' verbatim')
 prove((base/b/'Monitor-LlamaProcess.ps1').read_bytes()==monitor.read_bytes(),'M-01 monitor alias byte identity')
 prove((d/diag/'Read-Evox2InvestigationState.ps1').read_bytes()==(base/diag/'Read-Evox2InvestigationState.ps1').read_bytes(),'M-19 unchanged')
 prove((d/b/'Evox2.Memory.psm1').read_bytes()==(base/b/'Evox2.Memory.psm1').read_bytes(),'Memory unchanged')
 for k in (names[0],names[2]):
  t=loadps(launch/k)
  prove('d5c1-02650fdc' not in t and 'd5c-r3b-safety-staging' not in t and 'Split-Path -Parent $PSScriptRoot' in t,'isolated tools '+k)
 original=extract(launcher/'TOOL-PINS.json')
 bybase={r['Path'].lower():r for r in original}
 pins=extract(launch/'TOOL-PINS.json')
 assets={};outside=[]
 for v in pins:
  path=v['Path'];h=v['SHA256'].lower()
  if not path.startswith(str(stage)+'\\'):
   assert bybase[path.lower()]==v
   outside.append(path)
   typ='external: A0 only'
  else:
   key=path[len(str(stage))+1:].replace('\\','/')
   assert '..' not in P(key).parts and not P(key).is_absolute()
   p=d/key
   assert key.casefold() not in assets and p.is_file() and not p.is_symlink() and p.stat().st_size==v['Bytes'] and sha(p)==h
   assert 'tests' not in p.parts and not p.name.startswith('Test-')
   assets[key.casefold()]=v
   typ='local'
   if p.suffix in ['.ps1','.psm1']:assert bom(p),p
  audit.append(('TOOL-PINS.json',path,h,typ,'DEFINED' if typ!='local' else 'PASS'))
 prove(len(pins)==121 and len(assets)==119 and len(outside)==2,'121 tools: 119 local + two external')
 previous=readcsv('input/DEPLOYMENT-INVENTORY.tsv')
 for r in original:
  assert any(t['path'].lower()==r['Path'].lower() and r['SHA256'].lower()==t['remote_SHA256'].lower() for t in previous)
  nm=r['Path'].split('\\')[-1]
  if '\\tools\\evox2\\' not in r['Path']:reason='external'
  elif '\\tests\\' in r['Path'] or nm.startswith('Test-'):reason='test only, offline'
  else:
   nm2=nm.replace('Monitor-LlamaProcess.ps1','Monitor-LlamaProcess.M01.ps1')
   rel='tools/evox2/'+r['Path'].split('\\tools\\evox2\\')[1].replace('\\','/')
   real=assets[str(P(rel).with_name(nm2)).casefold()]
   if nm2==nm:
    if real['SHA256']!=r['SHA256']:
     assert (root/rel).read_bytes()==b'\xef\xbb\xbf'+(base/rel).read_bytes()
     reason='rebase BOM only'
     receipts.append((r['Path'],r['SHA256'],reason))
     continue
    assert r['Bytes']==real['Bytes']
    reason='isolated byte match'
   else:reason='M01 replacement/rename'
  receipts.append((r['Path'],r['SHA256'],reason))
 prove(len(receipts)==132,'all old tool rows accounted for')
 prove(extract(launch/names[6])=={'schema':1,'status':'HOLD','kind':'None','cases':[]},'no authorized measurement')
 prove(len(extract(launch/names[5]))==21,'21 unchanged cases')
 for nm in names[:5]+['Test-Preparation.ps1']:
  prove(bom(launch/nm),'BOM '+nm)
 for nm in names[5:]:prove(not bom(launch/nm),'UTF-8 JSON, BOM absent '+nm)
 src=loadps(launch/names[0])
 before=loadps(launcher/names[0])
 for left,right in [('function Reserve-AttendedRunDirectory','$mutex = [Threading.Mutex]'),('$wallSeconds =','if ($Mode -eq ')]:
  assert before.split(left)[1].split(right)[0].strip()==src.split(left)[1].split(right)[0].split('$trialOwner =')[0].strip()
 prove(sha(launch/names[3])==sha(launcher/names[3]),'strict XML gate unchanged')
 # Safe entry date is an operator decision, never infer from a READY cell.
 prove('WaitOne(0)' in src and 'catch [Threading.AbandonedMutexException] { $locked=$true; throw' in src,'abandoned local fails closed')
 if store:
  tsv(pub/'PIN-VERIFICATION.tsv',['consumer','asset','sha256','type','result'],audit)
  tsv(pub/'LEGACY-TOOL-MAPPING.tsv',['prior_path','prior_sha256','candidate_role'],receipts)
  print('pinned',len(audit),'source',len(receipts))
if __name__=='__main__':verify(root,cl,True)

