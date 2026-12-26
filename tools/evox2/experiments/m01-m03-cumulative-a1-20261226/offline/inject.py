from restore import *
import re,collections
cl=root/l
pub=P("review")
stage=P(r'C:\llama-build\automation\cum-a1-1226')
canonical=str(stage)+r'\launcher'
def loadps(p):return p.read_text(encoding='utf-8-sig')
def emit(p,s,original=None):
 p.parent.mkdir(parents=True,exist_ok=True)
 cr=b'\r\n' if original and b'\r\n' in original.read_bytes() else b'\n'
 p.write_bytes(b'\xef\xbb\xbf'+s.rstrip('\r\n').encode().replace(b'\n',cr)+cr)
def once(t,x,y):
 assert t.count(x)==1,(x[:58],t.count(x))
 return t.replace(x,y)
def jsonout(p,j):
 p.write_bytes((json.dumps(j,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
