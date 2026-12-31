"""Build the training folder. Usage: pack.py WORK OUT SCRIPTS. Fails if a held-back page or source line leaks into training."""
import sys,json,os,shutil
from pathlib import Path
from indic_transliteration import sanscript as T
W,O,S=Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3])
def dev(p):
    q=p.with_suffix('').with_name(p.stem+'.dev.txt')
    return q.read_text(encoding='utf8') if q.exists() else T.transliterate(p.with_name(p.stem+'.gt.txt').read_text(encoding='utf8'),'grantha','devanagari')
val={Path(l.strip()).name for l in open(W/'val.lst') if l.strip()}
SRC={'real':W/'lines/train','test':W/'lines/test','bala':W/'balakanda-1920/picked/train','bala-test':W/'balakanda-1920/picked/test','synth':W/'synth','joined':W/'joined'}
C={}
for k,d in SRC.items():
    (O/k).mkdir(parents=True,exist_ok=True);R=[]
    for p in sorted(d.glob('*.png')):
        g=p.with_name(p.stem+'.gt.txt')
        if not g.exists():continue
        t=dev(p).strip();a=O/k/p.name
        if not a.exists():os.link(p.resolve(),a);(O/k/g.name).write_text(g.read_text(encoding='utf8'),encoding='utf8')
        R.append({'image':f'{k}/{p.name}','grantha':g.read_text(encoding='utf8').strip(),'text':t})
    if k=='real':
        v=[r for r in R if Path(r['image']).name in val];R=[r for r in R if Path(r['image']).name not in val];C['val']=v
    C[k]=R
for k,R in C.items():
    (O/f'{k}.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in R),encoding='utf8')
    (O/f'{k}.lst').write_text(''.join(r['image']+'\n' for r in R),encoding='utf8')
n=lambda k:{Path(r['image']).name for r in C[k]}
assert not n('real')&n('test') and not n('real')&n('val') and not n('bala')&n('bala-test')
src={json.loads(l)['src'] for l in open(W/'pieces/pieces.jsonl',encoding='utf8')};assert not src&(n('test')|n('val')),'pieces from held-back lines'
assert all(r['text'] and r['grantha'] for R in C.values() for r in R)
(O/'scripts').mkdir(exist_ok=True)
for f in('synth.py','cut_pieces.py','join_pieces.py','cut_balakanda.py','match_gold.py','pick.py'):shutil.copy(S/f,O/'scripts'/f)
print({k:len(v) for k,v in C.items()})
