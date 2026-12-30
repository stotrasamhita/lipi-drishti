"""Cut real printed pieces (runs of aksharas between blank columns) from training lines, where the model's
reading agrees with the known text. Usage: cut_pieces.py MODEL LIST OUTDIR LIMIT. Only ever give it training lines."""
import sys,json,re,uuid,unicodedata
from pathlib import Path
import numpy as np
from PIL import Image
from kraken.tasks import RecognitionTaskModel
from kraken.configs import RecognitionInferenceConfig
from kraken.containers import BBoxLine,Segmentation
M,L,O,N=sys.argv[1],sys.argv[2],Path(sys.argv[3]),int(sys.argv[4]);O.mkdir(parents=True,exist_ok=True)
import torch;torch.set_num_threads(3)
AK=re.compile('(?:[\U00011315-\U00011339]\U0001134d)*[\U00011315-\U00011339][\U0001133e-\U0001134d]?[\U00011300-\U00011303]*|[\U00011305-\U00011314][\U00011300-\U00011303]*|.',re.S);PRE=set('\U00011347\U00011348\U0001134b\U0001134c')
net=RecognitionTaskModel.load_model(M);cfg=RecognitionInferenceConfig();out=open(O/'pieces.jsonl','w',encoding='utf8');n=k=same=0
for p in open(L,encoding='utf8').read().split('\n')[:N]:
    if not p.strip():continue
    p=Path(p.strip());g=' '.join(unicodedata.normalize('NFC',p.with_suffix('').with_suffix('.gt.txt').read_text(encoding='utf8')).split())
    im=Image.open(p).convert('L');n+=1
    seg=Segmentation(type='bbox',imagename=str(p),text_direction='horizontal-lr',script_detection=False,lines=[BBoxLine(id=str(uuid.uuid4()),bbox=(0,0,im.width,im.height))])
    r=next(iter(net.predict(im,seg,cfg)));t=r.prediction
    if n==1:print(repr(t[:20]),r.cuts[:3])
    b=np.asarray(im)<128;ink=b.any(0);mid=int(np.argmax(np.convolve(b.sum(1),np.ones(25),'same')))
    x=[(min(q[0] for q in c)+max(q[0] for q in c))/2 for c in r.cuts]
    gw=g.split(' ');tw=[(m.group(0),m.start(),m.end()) for m in re.finditer(r'\S+',t)]
    if [w for w,_,_ in tw]==gw:same+=1
    import difflib
    for a,i,j,c,d in difflib.SequenceMatcher(None,[w for w,_,_ in tw],gw,autojunk=False).get_opcodes():
        if a!='equal':continue
        for w,s,e in tw[i:j]:
            # the widest blank run between this word's end letters and its neighbours
            def gap(l,h):
                l,h=int(max(0,l)),int(min(len(ink),h));best=(0,None);z=None
                for q in range(l,h+1):
                    if q<h and not ink[q]:z=q if z is None else z
                    elif z is not None:best=max(best,(q-z,(z+q)//2));z=None
                return best
            lo=(99,0) if s==0 else gap(x[s-1],x[s]);hi=(99,b.shape[1]) if e>=len(x) else gap(x[e-1],x[e])
            if min(lo[0],hi[0])<8:continue
            def save(l,h,t_,lev):
                global k
                q=b[:,l:h];c_=np.where(q.any(0))[0]
                if len(c_)<10:return
                q=q[:,c_[0]:c_[-1]+1];f=f'{k:06d}.png';Image.fromarray(np.where(q,0,255).astype('uint8')).save(O/f)
                out.write(json.dumps({'f':f,'t':t_,'lev':lev,'src':p.name,'c':mid},ensure_ascii=False)+'\n');k+=1
            save(lo[1],hi[1],w,'w')
            # aksharas: cut only at a clean blank, and never beside a sign printed before its letter
            A=[(m.start()+s,m.end()+s,m.group(0)) for m in AK.finditer(w)]
            if not A or ''.join(z[2] for z in A)!=w:continue
            B=[(0,lo[1])]
            for u in range(1,len(A)):
                p_,q_=A[u-1],A[u]
                if PRE&set(q_[2]) or PRE&set(p_[2]):continue
                z=gap(max(x[p_[0]:p_[1]]),min(x[q_[0]:q_[1]]))
                if z[0]>=3:B.append((u,z[1]))
            B.append((len(A),hi[1]))
            for (u,l),(v,h) in zip(B,B[1:]):
                if v-u<=2 and len(B)>2:save(l,h,''.join(z[2] for z in A[u:v]),'a')
print('lines',n,'read exactly',same,'pieces',k)
