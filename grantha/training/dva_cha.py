"""Can the gold texts tell द्व from च, by the letters around? Usage: dva_cha.py TEXTS_ROOT BOOKS
TEXTS_ROOT holds the text repositories (the paths in gold.txt start there); BOOKS is this repository's books folder."""
import re,glob,os,random,collections,sys
R=os.path.join(sys.argv[1],'')
random.seed(1)
gold=[l.split('#')[0].strip() for l in open(R+'lipi-drishti/proofreader/gold.txt',encoding='utf8')]
gold=[g for g in gold if g];print('gold.txt lines',len(gold),gold[:4])
fs=[]
for g in gold:
    p=R+g.split()[0]
    fs+= [p] if os.path.isfile(p) else glob.glob(p+'/**/*.tex',recursive=True) if os.path.isdir(p) else glob.glob(p,recursive=True)
fs=sorted(set(f for f in fs if f.endswith(('.tex','.txt'))));print('files',len(fs))
def clean(t):
    t=re.sub(r'(?m)(?<!\\)%.*$','',t);t=re.sub(r'\\[A-Za-z]+','',t)
    return ''.join(re.findall('[ऀ-ॣऽ]+',t))
random.shuffle(fs);k=max(1,len(fs)//10);test,train=fs[:k],fs[k:]
S='(?<!्)(द्व|च)(?!्)'
VS='[ािीुूृॄेैोौंःँ]*'
AK=re.compile('(?:[क-ह]़?्)*[क-ह]़?्?'+VS+'|[अ-औऽॐ]'+VS+'|.')
def ctx(t):
    # tokens: aksharas; targets are aksharas whose base is च or द्व alone
    a=AK.findall(t)
    for i,x in enumerate(a):
        m=re.match('^(द्व|च)('+VS+')$',x)
        if m: yield i,a,m.group(1),m.group(2)
W=[(l,r) for l in range(4) for r in range(4)]
def feats(i,a,v):
    for l,r in W: yield (l,r,''.join(a[max(0,i-l):i]),v,''.join(a[i+1:i+1+r]))
C=collections.defaultdict(lambda:[0,0]);n=0
def mask(a): return ['C'+re.sub('^(द्व|च)','',x) if re.match('^(द्व|च)'+VS+'$',x) else x for x in a]
for f in train:
    t=clean(open(f,encoding='utf8',errors='ignore').read());n+=len(t)
    a=AK.findall(t);b=mask(a)
    for i,x in enumerate(a):
        if b[i]!=x or x[:1]=='C':
            y=0 if x.startswith('च') else 1
            for q in feats(i,b,b[i][1:]):C[q][y]+=1
print('train chars',n,'contexts',len(C))
import math
def score(i,b):
    # backoff mix, prior from shorter contexts
    p=.1
    for (l,r) in sorted(W,key=sum):
        pass
    for s in range(7):
        c=[0,0]
        for q in feats(i,b,b[i][1:]):
            if q[0]+q[1]==s and q in C: c[0]+=C[q][0];c[1]+=C[q][1]
        p=(c[1]+2*p)/(sum(c)+2)
    return p
def ev(name,texts):
    N=[0,0];E=[0,0];sure=0;sw=0;ex=[]
    for t in texts:
        a=AK.findall(t);b=mask(a)
        for i,x in enumerate(a):
            if b[i]==x:continue
            y=0 if x.startswith('च') else 1;N[y]+=1;p=score(i,b);h=p>.5
            bad=h!=y;E[y]+=bad;s=p>.97 or p<.03;sure+=s;sw+=s and bad
            if bad:ex.append(''.join(a[max(0,i-4):i])+'['+x+']'+''.join(a[i+1:i+4])+' %.2f'%p)
    print(name,'cha',N[0],'wrong',E[0],'| dva',N[1],'wrong',E[1],'| sure',sure,'of',sum(N),'wrong among sure',sw);print('   ',ex[:14])
T=[clean(open(f,encoding='utf8',errors='ignore').read()) for f in test];ev('held-out gold',T)
B=os.path.join(sys.argv[2],'')
for bk in('vratachudamani','gangavataranam'):
    L=[''.join(re.findall('[ऀ-ॣऽ]+',l)) for f in sorted(glob.glob(B+bk+'/reading/*.txt')) for l in open(f,encoding='utf8')]
    ev(bk,L)
