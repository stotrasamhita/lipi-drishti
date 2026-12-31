"""New lines from pieces of the real print. Usage: join_pieces.py PIECES OUT COUNT SAMPLE.png
  w  whole printed words in a new order (real words, no sense across them)
  a  printed aksharas joined into nonsense words: only the shapes can be read
Pieces are joined only with others from the same book, on a common middle line."""
import sys,json,random,collections
from pathlib import Path
import numpy as np
from PIL import Image
from indic_transliteration import sanscript as T
D,O,N=Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]);O.mkdir(parents=True,exist_ok=True);r=random.Random(11)
R=[json.loads(l) for l in open(D/'pieces.jsonl',encoding='utf8')];G=collections.defaultdict(list)
im={}
for x in R:
    x['im']=np.asarray(Image.open(D/x['f']))<128;b=x['src'][0];G[b,x['lev']].append(x)
# rare aksharas come up more often than in ordinary text
W={}
for k,v in G.items():
    c=collections.Counter(x['t'] for x in v);W[k]=[c[x['t']]**-.6 for x in v]
print({k:len(v) for k,v in G.items()},{k:len({x['t'] for x in v}) for k,v in G.items()})
books=sorted({k[0] for k in G});made=[]
for i in range(N):
    b=r.choice(books);kind='w' if r.random()<.45 else 'a';P=[];tx=''
    if kind=='w':
        for x in r.choices(G[b,'w'],W[b,'w'],k=r.randint(2,5)):P.append((x,r.randint(16,42)));tx+=x['t']+' '
    else:
        for _ in range(r.randint(2,6)):
            z=r.choices(G[b,'a'],W[b,'a'],k=r.randint(1,5))
            for q,x in enumerate(z):P.append((x,r.randint(3,9) if q<len(z)-1 else r.randint(18,42)));tx+=x['t']
            tx+=' '
    up=max(x['c'] for x,_ in P);dn=max(x['im'].shape[0]-x['c'] for x,_ in P);w=sum(x['im'].shape[1]+g for x,g in P)
    c=np.zeros((up+dn+2,w),bool);X=0
    for x,g in P:
        a=x['im'];y=min(max(0,up-x['c']+r.randint(-1,1)),c.shape[0]-a.shape[0]);c[y:y+a.shape[0],X:X+a.shape[1]]|=a;X+=a.shape[1]+g
    f=np.where(c.any(1))[0];c=np.pad(c[f[0]:f[-1]+1,:X],6);tx=tx.strip();n=O/f'{b}{kind}{i:06d}'
    Image.fromarray(np.where(c,0,255).astype('uint8')).save(str(n)+'.png');Path(str(n)+'.gt.txt').write_text(tx,encoding='utf8')
    Path(str(n)+'.dev.txt').write_text(T.transliterate(tx,'grantha','devanagari'),encoding='utf8');made.append(n)
s=Image.new('L',(1400,780),255);sel=[n for k in ('gw','ga','vw','va') for n in made if n.name.startswith(k)][:0]
for k in('gw','ga','vw','va'):sel+=[n for n in made if n.name.startswith(k)][:3]
for i,n in enumerate(sel):
    a=Image.open(str(n)+'.png');a=a.resize((int(a.width*56/a.height),56));s.paste(a,(0,i*64));print(n.name,Path(str(n)+'.dev.txt').read_text(encoding='utf8'))
s.save(sys.argv[4])
