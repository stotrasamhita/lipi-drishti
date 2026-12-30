"""Made-up training lines: gold text in Grantha fonts, damaged to look like the old print.
Three kinds of text, so that a reader learns shapes and not only sense:
  t  gold text as it is
  m  gold text with deliberate misprints (lookalike letters, wrong or lost vowel signs, lost or doubled letters)
  r  random aksharas, with no sense at all
Usage: synth.py OUT TEXTS_ROOT COUNT SAMPLE.png [FIRST_NUMBER]. Writes PNG, .gt.txt (Grantha), .dev.txt (Devanagari)."""
import sys,re,glob,os,random,subprocess,unicodedata
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from scipy import ndimage as N
from multiprocessing import Pool
from indic_transliteration import sanscript as T
O=Path(sys.argv[1]);R=Path(sys.argv[2]);M=int(sys.argv[3])
# fonts: the environment variable GRANTHA_FONTS (separated as PATH is), else the Noto Grantha fonts the system knows
F=os.environ['GRANTHA_FONTS'].split(os.pathsep) if os.environ.get('GRANTHA_FONTS') else sorted(l.split(':')[0] for l in subprocess.run(['fc-list'],capture_output=True,text=True).stdout.splitlines() if re.search(r'/Noto(Serif|Sans)Grantha-Regular\.ttf',l))
if not F:sys.exit('no Grantha font found: set GRANTHA_FONTS')
def texts():
    ex=[];fs=[]
    for l in (R/'lipi-drishti/proofreader/gold.txt').read_text(encoding='utf8').splitlines():
        l=l.strip()
        if l and l[0] not in '#-': fs+=glob.glob(str(R/l),recursive=True)
    W=[]
    for f in sorted(set(fs)):
        t=re.sub(r'(?m)(?<!\\)%.*$','',open(f,encoding='utf8',errors='ignore').read());t=re.sub(r'\\[A-Za-z]+\*?','',t)
        W+=re.findall(r'[ऀ-॥०-९ऽ]+',t)
    return W
CONS='कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह'
LOOK=['च द्व','व प','त न','क र','घ ख','ध य','म द','ण ञ','श स','ब भ','ट ठ','ष ण','ळ ल','क्ष ष','त्र न्त','न्द न्त','स्त स्थ']
PAIR={}
for l in LOOK:
    x,y=l.split();PAIR.setdefault(x,[]).append(y);PAIR.setdefault(y,[]).append(x)
SIGN=['','ा','ि','ी','ु','ू','ृ','े','ै','ो','ौ'];NEAR={'ि':'ी','ी':'ि','ु':'ू','ू':'ु','ा':'','े':'ै','ै':'े','ो':'े','ौ':'ो'}
AK=re.compile('((?:[क-हळ]्)*[क-हळ])(्|[ािीुूृॄेैोौ]?)([ंःँ॒॑]*)|(.)',re.S)
def misprint(t,r,rate):
    o=[]
    for m in AK.finditer(t):
        c,v,e,x=m.groups()
        if x is not None:o.append(x);continue
        if r.random()<rate:
            k=r.random()
            if k<.35:c=r.choice(PAIR[c]) if c in PAIR else r.choice(CONS) if r.random()<.4 else c
            elif k<.6 and v!='्':v=NEAR.get(v,v) if r.random()<.7 else r.choice(SIGN)
            elif k<.7:e='' if e else r.choice('ंः')
            elif k<.8 and '्' in c:c=c.split('्',1)[1]
            elif k<.88:continue
            elif k<.94:o.append(c+v+e)
            elif o and o[-1]!=' ':o[-1],(c,v,e)=c+v+e,(o[-1],'','')
        o.append(c+v+e)
    return ''.join(o)
def rnd(r,A,L):
    return ''.join(r.choice(A)+(' ' if r.random()<.18 else '') for _ in range(L)).strip()
def one(a):
    i,t,kind=a;r=random.Random(i);n=np.random.default_rng(i)
    if r.random()<.8:t=re.sub('[॑-॔]','',t)
    try:g=unicodedata.normalize('NFC',T.transliterate(t,'devanagari','grantha'))
    except Exception:return 0
    if re.search('[ऀ-ॐॕ-ॣ०-९]',g):return 0
    ft=ImageFont.truetype(r.choice(F),r.randint(44,60))
    im=Image.new('L',(3200,190),0);d=ImageDraw.Draw(im)
    if r.random()<.6:   # hand-set type: uneven baseline and spacing, word by word
        x=30
        for w in re.findall(r'\S+|\s+',g):
            if w.isspace(): x+=r.randint(10,45);continue
            d.text((x,50+r.randint(-3,3)),w,font=ft,fill=255);x+=int(d.textlength(w,font=ft))
    else:d.text((30,50),g,font=ft,fill=255)
    a=np.asarray(im,float)/255
    a=a[:,:min(3200,np.where(a.any(0))[0][-1]+30)]
    # stroke weight, warp, ink loss
    sh=r.uniform(-.12,.12);a=N.affine_transform(a,[[1,0],[sh,1]],offset=[0,-sh*95],order=1)
    dy=N.gaussian_filter(n.normal(size=a.shape),6);dx=N.gaussian_filter(n.normal(size=a.shape),6)
    yy,xx=np.mgrid[:a.shape[0],:a.shape[1]];k=r.uniform(4,22);a=N.map_coordinates(a,[yy+k*dy,xx+k*dx],order=1)
    a=N.gaussian_filter(a,r.uniform(.8,1.7))
    f=N.gaussian_filter(n.normal(size=a.shape),r.choice([1.5,2.5,5]));f/=f.std()
    th=r.uniform(.16,.55);b=a>th+r.choice([0,.06,.1,.16])*f
    b&=a>.05
    if r.random()<.35:   # letters broken by thin white gaps
        g2=N.gaussian_filter(n.normal(size=a.shape),1.6);b&=g2/g2.std()<r.uniform(1.5,2.4)
    y=np.where(b.any(1))[0];x=np.where(b.any(0))[0]
    if len(y)<10:return 0
    for _ in range(r.choice([0,0,1,2,4])):
        p,q,z=r.randint(y[0],y[-1]),r.randint(x[0],x[-1]),r.randint(1,3);b[p:p+z,q:q+z]=1
    if len(y)<10:return 0
    b=np.pad(b[y[0]:y[-1]+1,x[0]:x[-1]+1],6)
    Image.fromarray(np.where(b,0,255).astype('uint8')).save(O/f'{kind}{i:06d}.png');(O/f'{kind}{i:06d}.gt.txt').write_text(' '.join(g.split()),encoding='utf8');(O/f'{kind}{i:06d}.dev.txt').write_text(' '.join(t.split()),encoding='utf8');return 1
if __name__=='__main__':
    O.mkdir(parents=True,exist_ok=True);W=texts();print('words',len(W));r=random.Random(7);J=[];F0=int(sys.argv[5]) if len(sys.argv)>5 else 0;r=random.Random(7+F0)
    A=[m.group(0) for w in r.sample(W,20000) for m in AK.finditer(w) if m.group(1)]
    for i in range(F0,F0+M):
        j=r.randrange(len(W)-20);L=r.randint(14,60);s=''
        glue=r.random()<.45   # the prints often run words together
        while len(s)<L:
            s+=W[j]+('' if glue and r.random()<.7 else ' ');j+=1
            if j>=len(W):break
        s=s.strip()[:L+12]
        s=re.sub('[्]$','',s) if s.endswith('्') and r.random()<.5 else s
        if r.random()<.15:s+=' ॥ '+''.join(r.choice('०१२३४५६७८९') for _ in range(r.randint(1,3)))+' ॥'
        k=r.random();kind='t' if k<.45 else 'm' if k<.85 else 'r'
        if kind=='m':s=misprint(s,r,r.uniform(.06,.25))
        if kind=='r':s=rnd(r,A,r.randint(6,26))
        J.append((i,s,kind))
    with Pool(int(os.environ.get('PROCS','6'))) as p:print('made',sum(p.map(one,J,chunksize=50)))
    k=[f for k in 'tmr' for f in sorted(O.glob(k+'*.png'))[:5]][:14];sh=Image.new('L',(1500,64*14),255)
    for i,f in enumerate(k):
        im=Image.open(f);im=im.resize((int(im.width*54/im.height),54),Image.LANCZOS);sh.paste(im,(0,i*64))
    sh.save(sys.argv[4])
    for f in k:print(f.stem,f.with_name(f.stem+'.dev.txt').read_text(encoding='utf8'))
