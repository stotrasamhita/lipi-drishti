"""Choose Bālakāṇḍa lines whose gold text is safely what is printed. Usage: pick.py MATCH.tsv LINES OUT
Label = the reading (its spaces and dandas), with wrong letters replaced from the gold.
Left out: weak matches, runs of 3+ differing letters (another edition's words), and differences in anusvara,
visarga, avagraha, final m/n or nasals, where the print may simply be spelt otherwise.
Pages ending in 0 are never used for training: they go to test, with a looser limit."""
import sys,re,os,difflib,unicodedata,collections
from pathlib import Path
from indic_transliteration import sanscript as T
M,L,O=sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]);n=collections.Counter()
for d in('train','test'):(O/d).mkdir(parents=True,exist_ok=True)
SP=set('\U00011300\U00011301\U00011302\U00011303\U0001133d\U0001132e\U00011328\U00011319\U0001131e\U00011323')
isl=lambda c:'\U00011300'<=c<='\U0001137f'
show=[]
# misreadings of this model that are not spelling variants (ल/ळ/ड, ब/व, श/स and vowel length are left out)
V=lambda t:{(T.transliterate(x,'devanagari','grantha'),T.transliterate(y,'devanagari','grantha')) for x,y in (p.split('>') for p in t.split())}
OK=V('च>व व>च व>द द>व क>त त>क क>र र>क ध>थ थ>ध घ>थ ग>श य>घ ष>ठ त>र म>ग ग>म प>व व>प य>ध ध>य भ>ग')
for row in open(M,encoding='utf8').read().split('\n'):
    if not row:continue
    f,e,sg,dv,rd=row.split('\t');e=float(e);test=int(f[1:5])%10==0;n['matched']+=1
    if e>(.3 if test else .15):n['weak']+=1;continue
    g=[c for c in unicodedata.normalize('NFC',T.transliterate(dv,'devanagari','grantha')) if isl(c)]
    ix=[i for i,c in enumerate(rd) if isl(c)];r=[rd[i] for i in ix];o=list(rd);bad=None;last=-9
    for a,i,j,c,d in difflib.SequenceMatcher(None,r,g,autojunk=False).get_opcodes():
        if a=='equal':continue
        if max(j-i,d-c)>=3:bad='long difference'
        elif (set(r[i:j])|set(g[c:d]))&SP:bad=bad or 'spelling'
        else:
            # one stray letter may be mended, but only a known misreading and not near another difference
            x,y=''.join(r[i:j]),''.join(g[c:d])
            if i-last<6 or not ((x,y) in OK or (x=='' and y=='\U0001134d')):bad=bad or 'other wording?'
        last=j
        for q in range(i,j):o[ix[q]]=''
        p=ix[i] if i<len(ix) else len(o)-1
        if i<len(ix) and j>i:o[p]=''.join(g[c:d])
        elif i<len(ix):o[p]=''.join(g[c:d])+o[p]
        else:o[ix[-1]]+=''.join(g[c:d])
    if re.search('[^\U00011300-\U0001137f ।॥]',rd.strip()) or re.search('[।॥].*[\U00011300-\U0001137f]',rd.strip().lstrip('।॥ ')):n['stray marks']+=1;continue
    if bad and not test:n[bad]+=1;continue
    t=' '.join(''.join(o).split());k='test' if test else 'train';n[k]+=1
    q=O/k/(f+'.png')
    if not q.exists():os.link(L/(f+'.png'),q)
    (O/k/(f+'.gt.txt')).write_text(t,encoding='utf8');(O/k/(f+'.dev.txt')).write_text(T.transliterate(t,'grantha','devanagari'),encoding='utf8')
    if not test and rd.strip()!=t:show.append((f,T.transliterate(rd,'grantha','devanagari'),T.transliterate(t,'grantha','devanagari')))
print(dict(n))
for x in show[::max(1,len(show)//10)][:10]:print(*x,sep='\n   ')
