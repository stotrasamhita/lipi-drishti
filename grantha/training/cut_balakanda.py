"""Bālakāṇḍa 1920: cut text lines from the PDF's black-and-white text layer.
Usage: cut_balakanda.py FOLDER FIRST LAST. FOLDER holds b.pdf; needs mutool and pypdf."""
import subprocess,glob,os,sys,tempfile
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as N
from multiprocessing import Pool
G=Path(sys.argv[1]);O=G/'lines';O.mkdir(exist_ok=True)
def page(p):
    from pypdf import PdfReader
    pg=PdfReader(str(G/'b.pdf')).pages[p-1];ref=None
    for x in pg['/Resources']['/XObject'].values():
        o=x.get_object()
        if '/SMask' in o:ref=o.raw_get('/SMask');sm=o['/SMask']
    if ref is None:return p,0
    w,h=int(sm['/Width']),int(sm['/Height'])
    raw=subprocess.run(['mutool','show','-b',str(G/'b.pdf'),str(ref.idnum)],check=True,capture_output=True).stdout
    b=np.unpackbits(np.frombuffer(raw,np.uint8)).reshape(h,-1)[:,:w]>0
    if b.mean()>.5:b=~b
    H,W=b.shape;best=None
    s=N.zoom(b.astype(float),.25,order=1)
    for d in np.arange(-1.5,1.51,.25):
        q=N.rotate(s,d,reshape=False,order=1).sum(1);v=np.var(np.diff(q))
        if best is None or v>best[0]:best=(v,d)
    if best[1]:b=N.rotate(b.astype(np.uint8)*255,best[1],reshape=False,order=1)>128
    lab,n=N.label(b,np.ones((3,3)));sl=N.find_objects(lab);keep=[]
    for i,s_ in enumerate(sl,1):
        h=s_[0].stop-s_[0].start;w=s_[1].stop-s_[1].start
        if h*w<30 or h>170 or w>420 or w>12*h and w>120:continue
        keep.append((i,s_,(s_[0].start+s_[0].stop)/2,h,w))
    pr=np.zeros(H)
    for i,s_,c,h,w in keep:pr[s_[0]]+=(lab[s_]==i).sum(1)
    pr=N.gaussian_filter1d(pr,9)
    ys=[]
    for y in np.argsort(-pr):
        if pr[y]<.12*np.percentile(pr,97):break
        if all(abs(y-z)>56 for z in ys):ys.append(int(y))
    ys=sorted(ys)
    # a row of hanging letters: close under a much stronger line
    ys=np.array([y for y in ys if not any(0<y-z<82 and pr[y]<.55*pr[z] for z in ys)]);k=0
    if len(ys)<8:return p,0
    own={}
    for i,s_,c,h,w in keep:own.setdefault(int(np.argmin(abs(ys-(c-5)))),[]).append((i,s_))
    for j in sorted(own):
        # leave out verse numbers in the right margin: a wide gap before the last pieces
        z=sorted(own[j],key=lambda x:x[1][1].start);cut=len(z);e=0
        for a,(i,s_) in enumerate(z):
            if a and s_[1].start-e>130 and s_[1].start>W*.62:cut=a;break
            e=max(e,s_[1].stop)
        z=z[:cut];x0=min(a[1].start for _,a in z);x1=max(a[1].stop for _,a in z);y0=max(0,ys[j]-120)
        if x1-x0<300:continue
        q=np.zeros((260,x1-x0),bool)
        for i,(a,b_) in z:
            u=lab[a,b_]==i;o=a.start-y0
            if o<0 or o+u.shape[0]>260:continue
            q[o:o+u.shape[0],b_.start-x0:b_.stop-x0]|=u
        r=np.where(q.any(1))[0]
        if not len(r):continue
        q=np.pad(q[max(r[0],45):min(r[-1]+1,205)],6)
        Image.fromarray(np.where(q,0,255).astype('uint8')).save(O/f'b{p:04d}-{j+1:02d}.png');k+=1
    return p,k
if __name__=='__main__':
    P=range(int(sys.argv[2]),int(sys.argv[3]))
    with Pool(5) as q:r=q.map(page,P,chunksize=2)
    print(sum(k for _,k in r),r[:12])
