"""Cut every transcribed line from the scans: clean black-on-white line image + Grantha text.
Usage: cut_lines.py PAGES OUT BOOKS [SHEET.png]. PAGES holds g/ and v/ with the page images (gNNNN.png, vNNNN.png);
BOOKS is the books folder of this repository. Line positions are in data/lines-*.json."""
import json,sys,os,re,unicodedata
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as N
from multiprocessing import Pool
from indic_transliteration import sanscript as T
S=Path(sys.argv[1]);O=Path(sys.argv[2]);B=Path(sys.argv[3])
TEST={'g':{8,16,24,33,40},'v':{80,360,364}}
def job(a):
    bk,p,img,L,txt=a
    im=Image.open(img).convert('L')
    if bk=='g' and L.get('rotate'): im=im.rotate(L['rotate'],resample=Image.BICUBIC,fillcolor=245)
    z=2 if bk=='g' else 1
    if z>1: im=im.resize((im.width*z,im.height*z),Image.LANCZOS)
    g=np.asarray(im,float)
    if bk=='g':
        bg=np.asarray(im.resize((im.width//32,im.height//32),Image.BOX).resize(im.size,Image.BICUBIC),float);b=g<bg-48
    else: b=g<140
    lab,n=N.label(b,np.ones((3,3)));sl=N.find_objects(lab);ys=np.array(L['lines'])*z;out=[]
    t=[l.split('\t',1) for l in txt.read_text(encoding='utf8').splitlines()]
    if len(t)!=len(ys): print('COUNT',bk,p,len(t),len(ys))
    P=L['pitch']*z
    own={}
    for i,s in enumerate(sl,1):
        h=s[0].stop-s[0].start;w=s[1].stop-s[1].start
        if h*w<12*z or h>P*1.9 or w>P*7 : continue
        if s[1].stop<im.width*.03 or s[1].start>im.width*.985: continue
        c=(s[0].start+s[0].stop)/2
        # small marks above/below belong to the line whose centre is nearest; subscripts hang low, so bias up
        own.setdefault(int(np.argmin(abs(ys-(c-P*.06)))),[]).append(i)
    for k,(num,x) in enumerate(t):
        k=int(num)-1
        ids=own.get(k,[])
        if not ids: continue
        m=np.isin(lab,ids);r=np.where(m.any(1))[0];c=np.where(m.any(0))[0]
        a=max(r[0],int(ys[k]-P*.95));e=min(r[-1]+1,int(ys[k]+P*1.0))
        q=m[a:e,c[0]:c[-1]+1];q=np.pad(q,6)
        d='test' if p in TEST[bk] else 'train'
        if '[?]' in x: d='doubt'
        n_=f'{bk}{p:04d}-{int(num):02d}'
        Image.fromarray(np.where(q,0,255).astype('uint8')).save(O/d/(n_+'.png'))
        gr=unicodedata.normalize('NFC',T.transliterate(x.strip(),'devanagari','grantha'))
        (O/d/(n_+'.gt.txt')).write_text(gr,encoding='utf8');out.append((d,n_))
    return out
if __name__=='__main__':
    for d in('train','test','doubt'):(O/d).mkdir(parents=True,exist_ok=True)
    J=[]
    for bk,book in(('g','gangavataranam'),('v','vratachudamani')):
        L=json.load(open(Path(__file__).parent/'data'/f'lines-{book}.json'))
        for p,v in L.items():
            p=int(p);f=S/bk/f'{bk}{p:04d}.png'
            J.append((bk,p,f,v,B/book/'reading'/f'{p:04d}.txt'))
    with Pool(8) as q:r=sum(q.map(job,J),[])
    import collections;print(collections.Counter((d,n[0]) for d,n in r))
    if len(sys.argv)<5:sys.exit()
    # contact sheet
    pick=[f for x in('g0007','g0019','g0031','g0038','v0079','v0360') for f in sorted(O.glob(f'*/{x}-*.png'))[8:11]]
    sh=Image.new('L',(1500,64*len(pick)),255)
    for i,f in enumerate(pick):
        im=Image.open(f);h=54;im=im.resize((int(im.width*h/im.height),h),Image.LANCZOS);sh.paste(im,(0,i*64))
        print(f.stem,T.transliterate(f.with_name(f.stem+'.gt.txt').read_text(encoding='utf8'),'grantha','devanagari'))
    sh.save(sys.argv[4])
