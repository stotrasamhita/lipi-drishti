"""Read cut lines with a model and match each to a gold half-verse. Output TSV: file, score, sarga, gold (Devanagari), reading (Grantha).
Usage: match_gold.py READINGS GOLD_TEX_FOLDER OUT.tsv"""
import sys,re,glob,unicodedata,difflib,collections,subprocess,os
from pathlib import Path
from indic_transliteration import sanscript as T
pred,gold,out=sys.argv[1:4]
def key(s):return re.sub(r'[^\U00011300-\U0001137f]','',s)
H=[]
for f in sorted(glob.glob(gold+'/*.tex')):
    t=re.sub(r'(?m)(?<!\\)%.*$','',open(f,encoding='utf8').read())
    for l in re.split(r'[\n।॥]|\\\\',t):
        l=re.sub(r'\\[A-Za-z]+\*?|[{}\[\]]','',l).strip()
        d=''.join(re.findall('[ऀ-ॣऽ]+| ',l)).strip()
        if len(d.replace(' ',''))>=14:H.append((Path(f).stem[-3:],' '.join(d.split())))
Gk=[key(unicodedata.normalize('NFC',T.transliterate(d,'devanagari','grantha'))) for _,d in H]
ix=collections.defaultdict(set)
for i,k in enumerate(Gk):
    for j in range(len(k)-3):ix[k[j:j+4]].add(i)
def cer(a,b):
    p=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        q=[i]
        for j,y in enumerate(b,1):q.append(min(p[j]+1,q[-1]+1,p[j-1]+(x!=y)))
        p=q
    return p[-1]/max(1,len(b))
n=ok=0;R=[]
for f in sorted(glob.glob(pred+'/*.txt')):
    s=open(f,encoding='utf8').read().strip();k=key(s);n+=1
    if len(k)<12:continue
    c=collections.Counter(i for j in range(len(k)-3) for i in ix.get(k[j:j+4],()))
    b=min(((cer(k,Gk[i]),i) for i,_ in c.most_common(5)),default=None)
    if b:R.append((b[0],Path(f).stem,b[1],s))
import statistics as st
with open(out,'w',encoding='utf8') as o:
    for e,f,i,s in sorted(R,key=lambda r:r[1]):o.write(f'{f}\t{e:.3f}\t{H[i][0]}\t{H[i][1]}\t{s}\n')
print('gold halves',len(H),'lines read',n,'candidates',len(R),*(f'<{t}: {sum(r[0]<t for r in R)}' for t in(.1,.15,.2,.3,.4)))
for e,f,i,s in sorted(R)[:3]+[r for r in sorted(R) if r[0]>.2][:3]:print(f,round(e,2),H[i],'|',T.transliterate(s,'grantha','devanagari'))
