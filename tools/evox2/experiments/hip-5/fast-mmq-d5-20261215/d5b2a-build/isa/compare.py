import json,re,collections
from pathlib import Path
def stats(meta,dis):
 s=meta.read_text(encoding='utf-16' if meta.name=='metadata.txt' else 'utf-8-sig')
 d=dis.read_text(encoding='utf-16' if meta.name=='metadata.txt' else 'utf-8-sig')
 for part in re.split(r'(?m)^\s*- \.args:',s)[1:]:
  name=re.search(r'\.name:\s+(\S*fast_mmq\w+)',part)[1]
  at,size=re.search(r'Name: '+name+r' .*?\n    Value: (0x\w+)\n    Size: (\d+)',s).groups()
  lo=int(at,16)
  ops=[op for op,addr in re.findall(r'(?m)^\s*([a-z_0-9]+).*?// ([0-9A-Fa-f]+):',d) if lo<=int(addr,16)<lo+int(size)]
  assert ops and 's_endpgm' in ops
  keys=['wavefront_size','group_segment_fixed_size','private_segment_fixed_size','vgpr_count','sgpr_count','vgpr_spill_count','sgpr_spill_count']
  print(name.split('fast_mmq_')[1].split('EN')[0],*[re.search(r'\.'+k+r':\s+(\d+)',part)[1] for k in keys],len(ops),sum('branch' in op for op in ops),sum('wmma' in op for op in ops),ops.count('v_div_fixup_f32'),ops.count('s_trap'))
print('kernel wave LDS private VGPR SGPR Vspill Sspill static_sv branches WMMA div_fixup trap')
for p in ['c3','static']:
 print(p)
 stats(Path('.','gfx1151-metadata.txt' if p=='c3' else 'metadata.txt'),Path('.','gfx1151-disasm.txt' if p=='c3' else 'disasm.txt'))
