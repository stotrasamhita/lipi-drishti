#!/usr/bin/env python3
"""chanakya2unicode -- decode the legacy 8-bit Chanakya Devanagari font layer of
Gita Press PDFs (PageMaker 6.5 / Distiller) into Unicode Devanagari.

    python3 chanakya2unicode.py BOOK.pdf > book.txt
    python3 chanakya2unicode.py BOOK.pdf --pages 45,104 --report

Why a table of glyph NAMES and not of byte codes: each Chanakya subset in the
file carries its own /Differences map, so the same byte means different glyphs
in different subsets.  The content stream is walked font by font, every byte is
resolved to its glyph name through the /Differences of the font active at that
point, and the table below maps glyph names to Devanagari.

Font model (reverse engineered, see REPORT.md):
  * Glyphs are gathered into written syllables and each is put in Unicode order
    once complete, so the order they were typed in does not matter.
  * STEM  glyphs are drawn without the vertical bar.  Bare they are the HALF
    form (consonant + U+094D); followed by the bar glyph they are the full
    consonant; a further bar is the vowel sign AA.
  * CONS  glyphs carry their own stem, so a following bar is AA.
  * BARV  (Ugrave, dotlessi) are bar+hook composites: after a bare STEM the bar
    completes the letter and only the hook remains (-e / -ai), otherwise they
    read as -o / -au.
  * PRE   signs (short i; also with a reph, an anusvara or both in the glyph) are
    drawn before the cluster they belong to.
  * REPH  is detached and is inserted before the consonant it belongs to.
  * ABOVE (anusvara, candrabindu) is likewise drawn ahead of the cluster it is
    read after, and a bar may reach past it to complete a stem.  PageMaker also
    draws it twice for fake bold, which is one sign.
A justified line can break between a pre-posed matra and its consonant, so such
runs are joined before decoding (merge_dangling).
"""
import re, sys, json
from pypdf import PdfReader



# A long vocalic r is not one glyph: the typesetter drew the short hook, moved
# the pen down about a seventh of the type size and drew it again.  The same
# hook struck twice in ONE place is only fake bold (शृणु), so the readers give
# a hook that opens a run set slightly lower a name of its own.
LOWERED={"Icircumflex":"Icircumflex.low"}
LOW_MAX=0.4          # in ems; a real line is further down than this

def lower(run):
    """run, set slightly lower than the one before: name its opening hook."""
    for k,item in enumerate(run):
        if item[1] in LOWERED: return [(item[0],LOWERED[item[1]])+tuple(item[2:])]+run[k+1:]
        if item[1]!="space" and not _dropped(item[1]): break
    return run

def page_encodings(pg):
    res=pg.get("/Resources") or {}
    try: res=res.get_object()
    except Exception: pass
    res=res.get("/Font") if hasattr(res,"get") else None
    if res is None: return {}          # a page with no text (image only)
    try: res=res.get_object()
    except Exception: pass
    enc={}
    for key,fo in res.items():
        fo=fo.get_object(); bf=str(fo.get("/BaseFont",""))
        e=fo.get("/Encoding")
        try: e=e.get_object()
        except Exception: e=None
        m={}
        if hasattr(e,"get"):
            d=e.get("/Differences")
            if d is not None:
                try: d=d.get_object()
                except Exception: pass
                cur=0
                for it in d:
                    if isinstance(it,(int,float)): cur=int(it)
                    else: m[cur]=str(it).lstrip("/"); cur+=1
        enc["/"+str(key).lstrip("/")]=(bf,m)
    return enc

ESC={b'n':b'\n',b'r':b'\r',b't':b'\t',b'b':b'\b',b'f':b'\f'}
def unescape(b):
    b=re.sub(rb"\\([0-7]{1,3})", lambda m:bytes([int(m.group(1),8)&0xFF]), b)
    b=re.sub(rb"\\(.)", lambda m:ESC.get(m.group(1),m.group(1)), b)
    return b

TOK=re.compile(rb"/([A-Za-z0-9#_.+-]+)\s+[-\d.]+\s+Tf|\((?:[^()\\]|\\.)*\)\s*Tj|\[(?:\s|[-\d.]+|\((?:[^()\\]|\\.)*\))*\]\s*TJ|(?:([-\d.]+)\s+)?T[Dd]|T\*|ET", re.S)

def page_runs(pg):
    enc=page_encodings(pg)
    data=pg.get_contents().get_data()
    cur=None; runs=[]; buf=[]; dy=0.0
    for m in TOK.finditer(data):
        s=m.group(0)
        if s.endswith(b"Tf"): cur="/"+m.group(1).decode()
        elif s[-2:] in (b"TD",b"Td",b"T*",b"ET"):
            if buf: runs.append(lower(buf) if -LOW_MAX<dy<0 else buf); buf=[]
            dy=float(m.group(2)) if m.group(2) else 0.0
        else:
            bf,enc_m = enc.get(cur,("",{}))
            buf.extend((bf,g) for g in shown(s,bf,enc_m))
    if buf: runs.append(buf)
    return merge_dangling(runs)

# Chanakya glyph-name -> Devanagari.  Classes:
#  CONS  = consonant carrying its own stem
#  STEM  = stemless consonant: needs one following bar (Ecircumflex) to complete
#  BAR   = the vertical bar: completes a STEM, else is aa-matra
#  PRE   = pre-posed matra (written before consonant, logically after)
#  POST  = matra/sign placed after
#  SKIP  = zero-outline spacer
CONS={"p":"श्च","D":"ष्ठ","C":"ष्ट","E":"श्व","numbersign":"प्त","F":"स्न","paragraph":"ष्ट्व","Ntilde":"ल्ल","percent":"त्न","o":"श","at":"ञ्च","g":"द्द","W":"ङ्ख","T":"ञ्ज","Y":"ङ्घ","q":"ह्न","a":"ड्ड","i":"द्ब","underscore":"ट्ठ","e":"द्ग","circumflex":"ह्ण","b":"ड्ढ","h":"द्ध","X":"ङ्ग","m":"द्व","l":"द्य","guillemotright":"फ","ellipsis":"ढ","u":"ह्व","j":"द्भ","Q":"क्त","ae":"ङ","k":"द्म","d":"स्र","s":"ह्य","t":"ह्ल","asciicircum":"ट्ट","O":"ह्र","lozenge":"म","Ydieresis":"न","Atilde":"त","fl":"व","logicalnot":"प","quotesinglbase":"स","ydieresis":"य","OE":"द","ordmasculine":"द","guilsinglleft":"ल","exclamdown":"ज","ordfeminine":"ग","divide":"भ","oslash":"च","summation":"क","fraction":"र","pi":"ख","Otilde":"थ","oe":"ध","quoteright":"ब","periodcentered":"ष","guillemotleft":"ड","approxequal":"ट","copyright":"उ","germandbls":"इ","infinity":"ए","bullet":"अ","Delta":"ठ","M":"रू","L":"रु","trademark":"ऊ","acute":"ऋ","dotaccent":"ॐ","K":"्य","questiondown":"छ","N":"हृ","breve":"ऽ","V":"ङ्क",
      "mu":"द्ब्र","grave":"क्व","P":"क्क","J":"छ्व","guilsinglright":"ळ"}
STEM={"igrave":"च्च","icircumflex":"ज्ज","Ucircumflex":"न्न","atilde":"न","ecircumflex":"म","aring":"प","edieresis":"च","Udieresis":"ञ","Odieresis":"ज","acircumflex":"थ","eacute":"ब","Aring":"ख","egrave":"भ","plusminus":"ह","florin":"य","c":"ष","Adieresis":"क","agrave":"त","S":"स","Agrave":"ल","Ccedilla":"ग","radical":"व","daggerdbl":"श","aacute":"ण","ograve":"त्र","udieresis":"श्र","r":"ह्म","caron":"क्ष","adieresis":"ध","Eacute":"घ","ucircumflex":"त्त","currency":"झ","ocircumflex":"ज्ञ","ccedilla":"फ"}
HCONS="quotedblbase"   # -> ह ; Ocircumflex is its detached visual piece
BAR="Ecircumflex"
PRE={"Aacute":"ि","registered":"िं"}
POST={"Acircumflex":"ू","perthousand":"ु","Edieresis":"ी","Egrave":"ु","Ugrave":"ो","apple":"े","cent":"ं",
      "emdash":"ः","dotlessi":"ौ","degree":"ँ","Icircumflex":"ृ","Iacute":"ू","yen":"ं","tilde":"्","hungarumlaut":"्र","Ograve":"ै","product":"़","quoteleft":"े","ogonek":"्र","Uacute":"ॅ","odieresis":"\ua8f3","Icircumflex.low":"ॄ"}
PUNCT={"H":"॥","oacute":"—","ampersand":"×","plus":"+","equal":"=","quotedbl":"\u0fd5",
       "AE":"0","v":"1","w":"2","x":"3","y":"4","z":"5","braceleft":"6","bar":"7","braceright":"8","asciitilde":"9",   # Latin digits
       "endash":"।","period":".","hyphen":"-","parenleft":"(",
       "parenright":")","bracketleft":"[","bracketright":"]","asterisk":"*","exclam":"!","comma":",","space":" ","semicolon":";","question":"?","quotedblleft":"‘","quotedblright":"’",   # single; a pair is one double quote
       "zero":"०","one":"१","two":"२","three":"३","four":"४","five":"५",
       "six":"६","seven":"७","eight":"८","nine":"९"}
SKIP={"U","section","Ocircumflex"}
REPH="cedilla"
POSTBASE={"A":"्न","sterling":"्ल"}   # a consonant drawn under the cluster
BARV={"Ugrave":"े","dotlessi":"ै"}  # bar+hook: after a BARE stem only the hook
# reph + pre-posed i in one glyph, without and with the anusvara; all of it
# belongs to the cluster that follows (महर्षि, महर्षिं)
REPH_I={"Igrave":"","Idieresis":"\u0902"}
REPH_ANUSVARA="Z"


def _dropped(g):
    """glyphs that occupy a slot but contribute nothing (spacers, CR line wraps)"""
    if g in SKIP: return True
    return g.startswith("?") and len(g)==3 and not 0x20<=int(g[1:],16)<0x7f

ABOVE={g for g,v in POST.items() if v in ("\u0902","\u0901")}   # anusvara / candrabindu

SHOWN=re.compile(rb"\((?:[^()\\]|\\.)*\)|-?\d*\.?\d+")
GAP=240              # thousandths of an em

def shown(op, basefont, enc_m):
    """The glyph names one Tj or TJ shows.

    A word space is sometimes no glyph but a jump of the pen, a number in the
    TJ array: a quarter of an em, against the 100 to 230 that only tightens a
    pair inside a word (वाङ्|मुख).  So a jump of GAP or more in front of a letter
    is read as a space.  The jump is the net one: a sign that takes no width is
    often reached by stepping back and then forward again (तर्|कयामास)."""
    out=[]; gap=0.0; dev=family(basefont)=="chanakya"
    placed=False         # until a glyph with a width is shown, the net jump is unknown
    for it in SHOWN.findall(op):
        if it[:1]!=b"(": gap+=-float(it); continue
        names=[enc_m.get(b, f"?{b:02X}") for b in unescape(it[1:-1])]
        if dev and placed and gap>=GAP and names and starts_letter(names[0]) \
           and out and not _dangling(out) and out[-1]!="space" and out[-1] not in STEM \
           and not (out[-1]=="tilde" and "ae" in out[-3:]):     # ङ् only inside a word
            out.append("space")
        out+=names
        if not all(g in NO_WIDTH for g in names): placed=True
        if not all(g in NO_WIDTH or _dropped(g) for g in names): gap=0.0
    return out

# signs drawn over or under the letter, with no advance of their own
NO_WIDTH={g for g in POST if g not in ("Edieresis","Ugrave","dotlessi","emdash","odieresis")} \
         | set(POSTBASE) | {REPH,REPH_ANUSVARA}

def starts_letter(g):
    return g in CONS or g in STEM or g in PRE or g in REPH_I or g==HCONS

def _dangling(names):
    """True when a run ends mid-cluster: a pre-posed i-matra (and an anusvara
    drawn with it) whose consonant is drawn in the next run."""
    nd=[g for g in names if not _dropped(g)]
    if not nd: return False
    if nd[-1] in PRE or nd[-1] in REPH_I: return True
    return (nd[-1] in ABOVE and len(nd)>1
            and (nd[-2] in PRE or nd[-2] in REPH_I))

def _continues(names):
    """True when a run OPENS with a combining mark -- a matra, a rakar, a reph
    or the shared bar -- which can only belong to a cluster drawn in the run
    before."""
    for g in names:
        if _dropped(g): continue
        return (g in POST or g==BAR or g in POSTBASE or g=="K"
                or g in (REPH,REPH_ANUSVARA))
    return False

def shapes(run):
    """The glyph names of a run, with those of other fonts marked: the `A` of a
    Roman line is a letter, the `A` of Chanakya a sign hung under one."""
    return [x[1] if x[1]=="space" or family(x[0])=="chanakya" else "roman."+x[1] for x in run]

def merge_onto(before, names):
    """How many runs back the run `names` has to be joined: 0 none, 1 the last
    one, 2 the one before it.  before: the glyph names of the runs so far.

    PageMaker breaks a justified line mid-word, which splits a cluster over two
    runs.  A footnote number set over a word does the same with a third run in
    between (परिभा|२|विताः), and the sign after it belongs to the letter before."""
    if not before: return 0
    if len(before)>1 and names[0] in LOWERED.values() and set(before[-1])=={"space"}:
        return 2                      # the pen moved back over a space: no word break
    if _continues(names) and len(before)>1:
        nd=[g for g in before[-1] if not _dropped(g) and g!="space"]
        prev=[g for g in before[-2] if not _dropped(g)]
        if nd and all(PUNCT.get(g,"") in DIGITS for g in nd) \
           and prev and prev[-1] not in PUNCT: return 2
    return 1 if _dangling(before[-1]) or _continues(names) else 0

def trim(run):
    """run without the spaces at its end"""
    k=len(run)
    while k and (run[k-1][1]=="space" or _dropped(run[k-1][1])): k-=1
    return run[:k]

DIGITS=tuple("०१२३४५६७८९")

def merge_dangling(runs):
    """Join the runs that a cluster is spread over, so it is decoded whole."""
    out=[]; before=[]
    for run in runs:
        names=shapes(run); k=merge_onto(before,names)
        if k:
            if names[0] in LOWERED.values(): out[-k]=trim(out[-k]); before[-k]=shapes(out[-k])
            out[-k]=out[-k]+run; before[-k]=before[-k]+names
            if k==2 and set(before[-1])=={"space"}: del out[-1], before[-1]
        else: out.append(run); before.append(names)
    return out


VIRAMA="\u094d"
RAKAR={"hungarumlaut","ogonek"}
# vowel signs met on one cluster (fake-bold doubles removed) -> the vowel
VOWELS={("ा","े"):"ो",("ा","ै"):"ौ",("ा","ॅ"):"ॉ"}
INDEPENDENT={("अ","ा"):"आ",("अ","े"):"ए",("अ","ै"):"ऐ",("अ","ो"):"ओ",("अ","ौ"):"औ",
             ("आ","े"):"ओ",("आ","ै"):"औ",("इ","ी"):"ई",("उ","ू"):"ऊ",("ए","े"):"ऐ",
             ("ऋ","ृ"):"ॠ",("अ","ॉ"):"ऑ",("अ","ॅ"):"ॲ"}


class _Cluster:
    """One written syllable: everything drawn on it, in whatever order."""
    __slots__=("base","open","pre","vowels","virama","reph","above","visarga","nukta","nasal_l","under_i")
    def __init__(self):
        self.base=""; self.open=False      # open: a stem still waiting for its bar
        self.pre=False; self.vowels=[]; self.virama=False; self.reph=False
        self.above=[]; self.visarga=False; self.nukta=False
        self.under_i=False    # a dot typed straight after the pre-posed i
        self.nasal_l=False    # candrabindu typed inside ल्ल: the first l is nasal

    def takes_more(self):
        """Is the cluster unfinished, so that the next consonant joins it?"""
        if self.vowels or self.visarga: return False
        if not self.base: return True                     # only pre-posed signs yet
        if self.open: return True                         # a bare stem is a half form
        return self.virama and self.pre  # an i cannot sit on a consonant with a virama

    def join(self,text,is_open):
        if self.base:
            self.base+=("\u093c" if self.nukta else "")+VIRAMA; self.nukta=False
        self.base+=text; self.open=is_open; self.virama=False

    def text(self,odd):
        b=self.base
        if not b and self.virama and self.above==["\u0901"]: return "\ua8f3"   # Vedic, built up
        if not b: odd.append("signs without a letter")
        v=list(self.vowels)
        if self.pre: v.insert(0,"ि")
        if self.open and not v and not self.visarga: self.virama=True
        elif self.open: odd.append("stem without its bar")
        if "ॄ" in v:                       # the lowered hook: long only over another
            v=["ॄ" if "ृ" in v else "ृ"]+[x for x in v if x not in "ृॄ"]
        w=[]                                              # drawn twice = fake bold
        for x in v:
            if x in w: odd.append("a vowel sign twice")
            else: w.append(x)
        v=w
        if v and b and b in "अआइउएऋ":
            for x in list(v):
                if (b,x) in INDEPENDENT: b=INDEPENDENT[b,x]; v.remove(x)
        if len(v)>1:
            k=tuple(sorted(v,key="ाेैॅ".find))
            if k in VOWELS: v=[VOWELS[k]]
            else: odd.append("two vowel signs")
        if v and self.virama: odd.append("a vowel sign and a virama")
        first=""
        if self.nasal_l and b.startswith("ल"+VIRAMA+"ल"):  # सर्वाँल्लोकान्: written on
            first="\u0901"; self.above.remove("\u0901")      # the vowel before it
        return (first+(REPH_TEXT if self.reph else "")+b+("\u093c" if self.nukta else "")
                +"".join(v)+(VIRAMA if self.virama else "")
                +"".join(self.above)+("ः" if self.visarga else ""))

REPH_TEXT="र"+VIRAMA

def _has_its_nasal(base,before):
    """A dot typed straight after a pre-posed i is usually covered by the hook of
    the i in print; it shows over a wide letter (भक्तिं).  It is read (भक्तिं, पाणिं),
    except where the syllable has its nasal already (सञ्चिन्तित, अङ्गिरस्, किंचित्):
    there it is a slip of the typist's that the page does not show."""
    if base[:2] in ("ञ"+VIRAMA,"ङ"+VIRAMA): return base[2:3] in tuple("कखगघचछजझ")
    return before.endswith(("\u0902","ञ"+VIRAMA,"ङ"+VIRAMA)) and base in tuple("कखगघचछजझ")


def decode(names, odd=None):
    """Glyph names -> Devanagari.

    The glyphs are gathered cluster by cluster and each cluster is written in
    Unicode order once it is complete, so the order they were typed in does not
    matter.  odd, a list, collects what does not fit the model as
    (index, reason)."""
    out=[]; cur=None; notes=[]
    def close():
        nonlocal cur
        if cur is not None:
            n0=[]
            if cur.under_i and _has_its_nasal(cur.base,out[-1] if out else ""):
                cur.above.remove("\u0902")
            out.append(cur.text(n0)); notes.extend((i,x) for x in n0)
            cur=None
    def on():                      # the cluster a following sign is drawn on
        nonlocal cur
        if cur is None: cur=_Cluster()
        return cur
    i=-1; g=None
    for i,x in enumerate(names):
        if _dropped(x): continue
        last,g=g,x
        if g=="K" and cur is not None and cur.base and not cur.visarga:
            cur.join("य",False); continue                 # -ya drawn onto the letter
        if g==HCONS or g in CONS or g in STEM:
            t="ह" if g==HCONS else CONS.get(g) or STEM[g]
            if g=="K": t="य"; notes.append((i,"joined ya without a letter"))
            if cur is not None and not cur.takes_more(): close()
            on().join(t,g in STEM)
        elif g in PRE or g in REPH_I:
            if cur is not None and not (cur.open and cur.takes_more()) : close()
            c=on(); c.pre=True
            if g in REPH_I: c.reph=True
            m=REPH_I.get(g,"") or PRE.get(g,"")[1:]
            if m and m not in c.above: c.above.append(m)
        elif g==BAR:
            c=on()
            if c.open: c.open=False
            else: c.vowels.append("ा")
        elif g in BARV:                                   # bar + hook
            c=on()
            if c.open: c.open=False; c.vowels.append(BARV[g])
            else: c.vowels.append(POST[g])
        elif g in RAKAR or g in POSTBASE:
            t=VIRAMA+"र" if g in RAKAR else POSTBASE[g]
            if names[i-1]!=g or not on().base.endswith(t): on().base+=t   # else fake bold
            if g in POSTBASE: cur.open=False
        elif g in (REPH,REPH_ANUSVARA):
            c=on()
            if c.base=="इ": c.base="ई"                    # the same hook spells II
            else: c.reph=True
            if g==REPH_ANUSVARA and "\u0902" not in c.above: c.above.append("\u0902")
        elif g in POST:
            v=POST[g]; c=on()
            if v in ("\u0902","\u0901","\ua8f3"):
                if v not in c.above: c.above.append(v)
                if g=="cent" and last=="Aacute": c.under_i=True
                if v=="\u0901" and not c.vowels and c.base[:1]=="ल": c.nasal_l=True
            elif v==VIRAMA: c.virama=True; c.open=False
            elif v=="ः": c.visarga=True
            elif v=="\u093c": c.nukta=True
            else: c.vowels.append(v)
        else:
            close()
            if g in PUNCT: out.append(PUNCT[g])
            elif g.startswith("?") and len(g)==3: out.append(chr(int(g[1:],16)))
            else: out.append(f"⟨{g}⟩"); notes.append((i,"unknown glyph"))
    close()
    if odd is not None: odd.extend(notes)
    return "".join(out).replace("‘‘","“").replace("’’","”").replace(" \ua8f3","\ua8f3")

# ---------------------------------------------------------------- Nalanda ---
# Nalandatim / Nalandahel are NOT Devanagari: they are Roman transliteration
# faces (Times / Helvetica clones) carrying IAST diacritics in symbol slots.
# Most glyph names are the Latin letter itself; only the diacritics are parked.
# The same name means different things in the two families -- OE is "da" in
# Chanakya and "d-dot-under" here -- so a run must be split by font before it
# is decoded.
ROMAN = {
    "aring":"\u0101","Aring":"\u0100",            # a-macron
    "partialdiff":"\u012b","integral":"\u012a",   # i-macron
    "florin":"\u1e47",         # n-dot-under
    "paragraph":"\u1e63","registered":"\u1e62",   # s-dot-under
    "guilsinglleft":"\u015b","guilsinglright":"\u015a",   # s-acute
    "ae":"\u1e5b","OE":"\u1e0d","oe":"\u1e0c",   # r-dot-under, d-dot-under
    "cent":"\u1e6d","currency":"\u00f1","Delta":"\u1e45",
    "approxequal":"\u1e43","Agrave":"\u1e43","dieresis":"\u1e25",
    "igrave":"\u201c","icircumflex":"\u201d","edieresis":"\u2018",
    "iacute":"\u2019","oacute":"\u2014",
    "bracketleft":"[","bracketright":"]","exclamdown":"\u1e5b",
}
ROMAN_DIGITS = {"zero":"0","one":"1","two":"2","three":"3","four":"4",
                "five":"5","six":"6","seven":"7","eight":"8","nine":"9"}
ROMAN_PUNCT = {"space":" ","period":".","comma":",","hyphen":"-","colon":":",
    "semicolon":";","parenleft":"(","parenright":")","exclam":"!","question":"?",
    "quoteright":"\u2019","quoteleft":"\u2018","quotedblleft":"\u201c",
    "quotedblright":"\u201d","emdash":"\u2014","endash":"\u2013","slash":"/",
    "asterisk":"*","numbersign":"#","percent":"%","fi":"fi","fl":"fl","equal":"=",
}
# diacritics drawn BEFORE the letter they sit under
ROMAN_PRE = {("section","R"):"\u1e5a", ("degree","N"):"\u1e46",
             ("mu","u"):"\u016b",     ("ordfeminine","U"):"\u016a"}

ROMAN_MARK={"section":"\u0323","degree":"\u0323","mu":"\u0304","ordfeminine":"\u0304"}

def decode_roman(names):
    """A Nalanda (or plain Latin) run -> Unicode, IAST diacritics included."""
    out=[]; i=0; n=len(names)
    while i<n:
        g=names[i]
        if i+1<n and (g,names[i+1]) in ROMAN_PRE:
            out.append(ROMAN_PRE[(g,names[i+1])]); i+=2; continue
        if g in ROMAN_MARK:            # its letter is in the next run, or repeated
            out.append(ROMAN_MARK[g]); i+=1; continue
        if len(g)==1: out.append(g); i+=1; continue
        c=ROMAN.get(g) or ROMAN_DIGITS.get(g) or ROMAN_PUNCT.get(g)
        if c is not None: out.append(c); i+=1; continue
        if g.startswith("?") and len(g)==3:
            b=int(g[1:],16)
            if 0x20<=b<0x7f: out.append(chr(b))
            i+=1; continue
        out.append(f"\u27e8{g}\u27e9"); i+=1
    return "".join(out)

# Legacy Devanagari faces that share the Chanakya layout, and the Roman faces.
# Getting this wrong is the one error that is NOT loud: the wrong table yields
# confident nonsense rather than an unresolved marker, so the families are
# listed explicitly instead of guessed.
DEVANAGARI_FONTS = ("Chanakya", "Balram")
ROMAN_FONTS = ("Nalanda", "Helvetica", "Times", "Arial", "Courier")
# purely decorative faces: their glyphs carry no text and are dropped
ORNAMENT_FONTS = ("Dingbits", "Dingbats")

def family(basefont):
    if any(k in basefont for k in DEVANAGARI_FONTS): return "chanakya"
    if any(k in basefont for k in ROMAN_FONTS): return "nalanda"
    if any(k in basefont for k in ORNAMENT_FONTS): return "ornament"
    return "other"          # dingbats and ornaments: Latin names pass through,
                            # anything else surfaces as an unresolved marker

def decode_run(run, odd=None):
    """run: [(basefont, glyphname), ...] -- split by font family, decode each
    with its own table.  A single line often switches between the two."""
    segs=[]
    for item in run:
        if isinstance(item,(tuple,list)): f,g=item
        else: f,g="/Chanakya",item      # a bare name list: Chanakya, as before
        fam=family(f)
        if segs and segs[-1][0]==fam: segs[-1][1].append(g)
        else: segs.append((fam,[g]))
    return "".join("" if fam=="ornament" else
                   decode(names,odd) if fam=="chanakya" else decode_roman(names)
                   for fam,names in segs)


def main(argv):
    if not argv or argv[0] in ("-h","--help"): print(__doc__); return 0
    path=argv[0]; want=None; report="--report" in argv
    if "--pages" in argv: want={int(x) for x in argv[argv.index("--pages")+1].split(",")}
    pages=PdfReader(path).pages
    seen=0; unknown={}; misfits=[]
    for pi,pg in enumerate(pages,1):
        if want and pi not in want: continue
        print(f"\n=== page {pi} ===")
        for r in page_runs(pg):
            odd=[]; s=decode_run(r,odd); seen+=len(r)
            misfits+=[(pi,why,s) for i,why in odd if why!="unknown glyph"]
            for g in re.findall(r"⟨(\w+)⟩",s): unknown[g]=unknown.get(g,0)+1
            print(s)
    if report:
        print(f"\n--- {seen} glyphs, {sum(unknown.values())} unresolved "
              f"({len(unknown)} distinct)", file=sys.stderr)
        for pi,why,s in misfits: print(f"    p{pi}: {why}: {s.strip()[:70]}", file=sys.stderr)
        if unknown: print("    "+json.dumps(unknown,ensure_ascii=False), file=sys.stderr)
    return 0

if __name__=="__main__": sys.exit(main(sys.argv[1:]))
