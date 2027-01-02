#!/usr/bin/env python3
"""Read the Devanagari text out of a PDF set in Baraha's BRH Devanagari font.

Baraha (the Indian-language word processor) has an "ANSI" export whose text is
ordinary Latin-1 characters that only look like Devanagari in its own fonts,
BRH Devanagari and BRH Devanagari Extra (the same encoding plus the Vedic
accents).  Books typed that way and printed from Word carry a real text layer,
but copying text out gives

    ´ÉÏÌuÉwhÉÑxiÉÑÌiÉqÉgeÉUÏ       for    श्रीविष्णुस्तुतिमञ्जरी

Like Gita Press's Chanakya this is a STROKE encoding, not one code per letter:

  * most consonants are a half form (`i` is त्) and a detached bar `É` makes it
    whole (`iÉ` is त); a second bar is the vowel sign ा (`iÉÉ` is ता);
  * round letters have no bar and are whole as they stand (`S` द, `U` र); क, फ,
    ह, ट, ठ, ड and others are followed by a tail (`ü`, `û`, `¡`) that is part
    of the drawing and means nothing.  It comes after any vowel sign that goes
    under the letter: `MÑü` is कु;
  * the vowel sign ि is written BEFORE its cluster, in three widths (Ì Í Î),
    and `Ë` is ि joined to र;
  * repha is written AFTER its whole syllable: `kÉqÉÉï` is धर्मा;
  * ो and ौ are ा + े and ा + ै; आ ओ औ are अ with the same pieces, ऐ is ए + े.

So a syllable is collected into slots (letters, repha, vowel sign, dot, accent)
and written out in Unicode order when the next one starts.  A piece that does
not fit its slot is reported, never guessed at.

Usage:
    python3 brh2unicode.py BOOK.pdf               whole book, page markers
    python3 brh2unicode.py BOOK.pdf --pages 35    one page or a range (35-40)
    python3 brh2unicode.py BOOK.pdf --headings    the large-type lines, by page
    python3 brh2unicode.py BOOK.pdf --report      fonts, codes the table does
                                                  not cover, misfit pieces
Needs pypdf and nothing else.  Every entry was read off a rendered page.
"""

import collections
import re
import sys

# ---------------------------------------------------------------- the table
BAR = "É"
TAILS = set("üû¡")

# Half forms: the bar É completes them.
STEM = {
    "Z": "ख", "a": "ग", "b": "घ", "c": "च", "e": "ज", "f": "झ", "g": "ञ",
    "h": "ण", "i": "त", "j": "थ", "k": "ध", "l": "न", "m": "प", "o": "ब",
    "p": "भ", "q": "म", "r": "य", "s": "ल", "u": "व", "z": "श", "w": "ष",
    "x": "स", "¤": "क्ष", "¥": "ज्ञ", "§": "त्र", "¨": "त्त", "³": "न्न",
    "´": "श्र", "µ": "श्व", "¶": "श्च", "¦": "त्न",
    # half forms of letters that are whole without a bar
    "Y": "क", "d": "छ", "t": "ळ", "y": "ह",
    "î": "ऱ",                            # the "eyelash" half र (p. 67)
}

# Letters and conjuncts that are whole as they stand.
WHOLE = {
    "M": "क", "X": "ङ", "N": "छ", "O": "ट", "P": "ठ", "Q": "ड", "R": "ढ",
    "S": "द", "T": "फ", "U": "र", "V": "ळ", "W": "ह",
    "¢": "क्र", "£": "क्त", "©": "द्म", "ª": "द्ग", "«": "द्घ", "¬": "द्द",
    "®": "द्ध", "¯": "द्ब", "°": "द्भ", "±": "द्य", "²": "द्व", "·": "ष्ट",
    "¸": "ष्ठ", "¹": "ष्ट", "º": "ह्ण", "»": "ह्न", "¼": "ह्म", "½": "ह्य",
    "¾": "ह्र", "¿": "ह्ल", "À": "ह्व", "ƒ": "ङ्क", "„": "ङ्ख", "…": "ङ्ग",
    "†": "ङ्घ", "‡": "ङ्क्त", "‰": "ङ्म", "•": "ट्ट", "›": "ट्ठ", "Œ": "ड्ड",
    "œ": "ठ्य", "Š": "च्च", "‹": "ज्ज", "š": "ट्य", "Ÿ": "द्र्य", "Ž": "ड्य",
    "ž": "ढ्य",
}
WHOLE_VOWEL = {"Â": ("र", "ु"), "Ã": ("र", "ू")}     # रु and रू, one glyph each

VOWEL = {"A": "अ", "C": "इ", "D": "ई", "E": "उ", "F": "ऊ", "G": "ऋ",
         "H": "ॠ", "L": "ए", "Á": "ॐ"}

PRE = set("ÌÍÎ")                         # ि, before its cluster
PRE_RA = "Ë"                             # ि joined to the र that follows
SIGN = {"Ï": "ी", "Ð": "ी", "Ñ": "ु", "Ò": "ु", "Ó": "ु", "Ô": "ू", "Õ": "ू",
        "Ö": "ू", "×": "ृ", "Ø": "ृ", "Ù": "ृ", "Ú": "ॄ", "ã": "ॆ", "å": "े",
        "æ": "ै"}
RA_BELOW = set("ëìíê")                   # ्र, in the shapes its letter needs
VIRAMA = set("çèé")
REPHA = "ï"
NUKTA = "Ä"
DOT = {"Ç": "ं", "È": "ः", "Æ": "ँ", "ð": "ँ"}
ACCENT = {"ý": "\u0952", "þ": "\u0951", "ÿ": "\u1cda"}

OTHER = {"Å": "ऽ", "`": "‘"}
OTHER.update({str(n): chr(0x0966 + n) for n in range(10)})
PASS = set(" -.,;:!?()*=_}\\–’“”")       # drawn as what they are

JOIN = {("ा", "े"): "ो", ("ा", "ै"): "ौ", ("ा", "ॆ"): "ॊ"}
JOIN_VOWEL = {("अ", "ा"): "आ", ("अ", "ो"): "ओ", ("अ", "ौ"): "औ",
              ("अ", "ॊ"): "ऒ", ("ए", "े"): "ऐ", ("ए", "ॆ"): "ऎ"}

H = "्"


class Syllable:
    """One cluster, piece by piece."""

    def __init__(self):
        self.letters = ""       # consonants joined by virama, or one vowel
        self.half = False       # ends in a half form waiting for its bar
        self.killed = False     # ends in a virama that is drawn as a mark
        self.vowel = False      # an independent vowel
        self.pre = False        # a ि was written before it
        self.repha = self.nukta = False
        self.sign = ""
        self.dots = ""
        self.accents = ""

    def empty(self):
        return not self.letters

    def text(self):
        s = ("र" + H if self.repha else "") + self.letters
        if self.nukta:
            s += "़"
        if self.half or self.killed:
            s += H
        sign = self.sign
        if self.vowel and (self.letters, sign) in JOIN_VOWEL:
            s = s[:-1] + JOIN_VOWEL[self.letters, sign]
            sign = ""
        # the accent comes last, after ं and ः, as in books/ here
        return s + ("ि" if self.pre else "") + sign + self.dots + self.accents


def decode(text, unknown=None, misfit=None):
    """Legacy characters of one line -> Devanagari.

    unknown counts characters the table lacks (they are passed through);
    misfit(reason, position) is called for a piece with no place to go.
    """
    out = []
    cur = Syllable()
    pos = 0

    def bad(why):
        if misfit:
            misfit(why, pos)

    def close():
        nonlocal cur
        if cur.empty():
            if cur.pre:
                bad("ि without a letter")
                out.append("ि")
            if cur.sign or cur.dots or cur.accents or cur.repha:
                out.append(cur.text())
        else:
            if cur.half:
                bad("half form left open")
            if cur.killed and (cur.sign or cur.pre):
                bad("virama and vowel sign")
            out.append(cur.text())
        cur = Syllable()

    def room():
        """Start a new cluster unless the current one is waiting for more."""
        if cur.half:
            return
        if cur.killed and cur.pre:      # ि waits across a drawn virama
            return
        if not cur.empty():
            close()

    def add(letters, half):
        room()
        if cur.letters:
            cur.letters += ("़" if cur.nukta else "") + H
            cur.nukta = False
        cur.letters += letters
        cur.half, cur.killed = half, False

    def sign(s):
        if cur.empty():
            bad("vowel sign without a letter")
        if cur.half:
            bad("vowel sign on a half form")
            cur.half = False
        if (cur.sign, s) in JOIN:
            cur.sign = JOIN[cur.sign, s]
        elif cur.sign == s:
            bad("vowel sign twice")
        elif cur.sign or cur.pre:
            bad("two vowel signs")
            cur.sign += s
        else:
            cur.sign = s

    last = this = ""
    for pos, ch in enumerate(text):
        if ch in TAILS:
            continue
        if ch not in ACCENT:
            last, this = this, ch
        if ch == BAR:
            if cur.half:
                cur.half = False
            else:
                sign("ा")
        elif ch in STEM:
            add(STEM[ch], True)
        elif ch in WHOLE:
            add(WHOLE[ch], False)
        elif ch in WHOLE_VOWEL:
            letter, s = WHOLE_VOWEL[ch]
            add(letter, False)
            sign(s)
        elif ch in VOWEL:
            close()
            cur.letters, cur.vowel = VOWEL[ch], True
        elif ch in PRE or ch == PRE_RA:
            close()
            cur.pre = True
        elif ch in SIGN:
            sign(SIGN[ch])
        elif ch in RA_BELOW:
            if cur.empty() or cur.vowel:
                bad("्र without a letter")
            if cur.letters.endswith(H + "र") and last in RA_BELOW:
                bad("्र twice")          # struck twice in one place (p. 2)
            else:
                cur.letters += H + "र"   # ब्र् before फ stays half
        elif ch in VIRAMA:
            if cur.empty():
                bad("virama without a letter")
                out.append(H)
            elif cur.killed or cur.half:
                bad("virama twice")
            cur.half = False
            cur.killed = not cur.empty()
        elif ch == REPHA:
            if cur.empty():
                bad("repha without a letter")
            if cur.repha:
                bad("repha twice")
            cur.repha = True
        elif ch == NUKTA:
            if cur.empty():
                bad("nukta without a letter")
            cur.nukta = True
        elif ch in DOT:
            if cur.empty():
                bad("dot without a letter")
            if DOT[ch] in cur.dots:
                bad("dot twice")
            else:
                cur.dots += DOT[ch]
        elif ch in ACCENT:
            if cur.accents[-1:] == ACCENT[ch]:
                bad("accent twice")      # zero width: it lies on the first
            elif cur.empty() and out:      # typed after a space: सर्वम् ᳚
                n = len(out)
                while n and out[n - 1] == " ":
                    n -= 1
                out.insert(n, ACCENT[ch])
            else:
                cur.accents += ACCENT[ch]
        else:
            close()
            if ch in OTHER:
                out.append(OTHER[ch])
            elif ch == "|":
                if out and out[-1] == "।":
                    out[-1] = "॥"
                else:
                    out.append("।")
            else:
                out.append(ch)
                if ch not in PASS and unknown is not None:
                    unknown[ch] += 1
    close()
    return "".join(out)


# ------------------------------------------------------- reading the PDF
def is_brh(name):
    return "BRH" in name and "Devanagari" in name


class Font:
    """Turns the bytes of a show operator into (character, width) pairs."""

    def __init__(self, f):
        self.name = str(f.get("/BaseFont", "")).lstrip("/")
        self.brh = is_brh(self.name)
        self.wide = f.get("/Subtype") == "/Type0"
        self.map, self.width, self.default = {}, {}, 0
        tu = f.get("/ToUnicode")
        if self.wide:
            if tu is not None:
                self.read_cmap(tu.get_object().get_data().decode("latin-1"))
            d = f["/DescendantFonts"][0].get_object()
            self.default = float(d.get("/DW", 1000))
            w = list(d.get("/W", []) or [])
            while w:
                first, nxt = int(w.pop(0)), w.pop(0)
                nxt = nxt.get_object() if hasattr(nxt, "get_object") else nxt
                if isinstance(nxt, list):
                    for n, v in enumerate(nxt):
                        self.width[first + n] = float(v)
                else:
                    v = float(w.pop(0))
                    for c in range(first, int(nxt) + 1):
                        self.width[c] = v
        else:                            # WinAnsi, as Word writes it
            for c in range(256):
                self.map[c] = bytes([c]).decode("cp1252", "replace")
            self.map[0x8f] = "•"         # no such WinAnsi code: PDF says bullet
            first = int(f.get("/FirstChar", 0))
            for n, v in enumerate(f.get("/Widths") or []):
                self.width[first + n] = float(v)

    def read_cmap(self, data):
        def u(h):
            return bytes.fromhex(h).decode("utf-16-be")
        for block in re.findall(r"beginbfchar(.*?)endbfchar", data, re.S):
            for a, b in re.findall(r"<(\w+)>\s*<(\w+)>", block):
                self.map[int(a, 16)] = u(b)
        for block in re.findall(r"beginbfrange(.*?)endbfrange", data, re.S):
            for a, b, many, one in re.findall(
                    r"<(\w+)>\s*<(\w+)>\s*(?:\[(.*?)\]|<(\w+)>)", block, re.S):
                a, b = int(a, 16), int(b, 16)
                if one:
                    for n in range(b - a + 1):
                        self.map[a + n] = chr(ord(u(one)) + n)
                else:
                    for n, h in enumerate(re.findall(r"<(\w+)>", many)):
                        self.map[a + n] = u(h)

    def chars(self, raw):
        codes = ([raw[i] << 8 | raw[i + 1] for i in range(0, len(raw) - 1, 2)]
                 if self.wide else raw)
        return [(self.map.get(c, "\ufffd"), self.width.get(c, self.default))
                for c in codes]


def times(a, b):
    """The PDF matrix product a x b."""
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
            a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


Line = collections.namedtuple("Line", "y size brh text")


def page_lines(page, reader, cache):
    """The printed lines of a page, top to bottom."""
    from pypdf.generic import ContentStream

    fonts = {}
    for key, ref in ((page.get("/Resources") or {}).get("/Font") or {}).items():
        num = getattr(ref, "idnum", id(ref))
        if num not in cache:
            cache[num] = Font(ref.get_object())
        fonts[key] = cache[num]
    if page.get_contents() is None:
        return []

    unit = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    ctm, stack, tm, lm = unit, [], unit, unit
    font, size, tc, tw, tl, tz = None, 0.0, 0.0, 0.0, 0.0, 1.0
    runs = []                            # (y, x0, x1, size, font, text)

    def show(items):
        nonlocal tm
        text, start = "", times(tm, ctm)
        adv = 0.0
        for it in items:
            if isinstance(it, (int, float)):
                adv -= float(it) / 1000 * size * tz
                continue
            raw = it.original_bytes if hasattr(it, "original_bytes") else bytes(it)
            for ch, w in font.chars(raw):
                text += ch
                adv += (w / 1000 * size + tc
                        + (tw if ch == " " and not font.wide else 0)) * tz
        tm = times((1, 0, 0, 1, adv, 0), tm)
        end = times(tm, ctm)
        if text:
            runs.append((start[5], start[4], end[4], size * abs(start[3]), font,
                         text))

    for args, op in ContentStream(page.get_contents(), reader).operations:
        if op == b"q":
            stack.append((ctm, font, size, tc, tw, tl, tz))
        elif op == b"Q" and stack:
            ctm, font, size, tc, tw, tl, tz = stack.pop()
        elif op == b"cm":
            ctm = times(tuple(map(float, args)), ctm)
        elif op == b"BT":
            tm = lm = unit
        elif op == b"Tf":
            font, size = fonts.get(args[0]), float(args[1])
        elif op == b"Tc":
            tc = float(args[0])
        elif op == b"Tw":
            tw = float(args[0])
        elif op == b"TL":
            tl = float(args[0])
        elif op == b"Tz":
            tz = float(args[0]) / 100
        elif op == b"Tm":
            tm = lm = tuple(map(float, args))
        elif op in (b"Td", b"TD"):
            if op == b"TD":
                tl = -float(args[1])
            tm = lm = times((1, 0, 0, 1, float(args[0]), float(args[1])), lm)
        elif op == b"T*":
            tm = lm = times((1, 0, 0, 1, 0, -tl), lm)
        elif op == b"Tj" and font:
            show([args[0]])
        elif op == b"TJ" and font:
            show(args[0])
        elif op in (b"'", b'"') and font:
            tm = lm = times((1, 0, 0, 1, 0, -tl), lm)
            show([args[-1]])

    rows = collections.defaultdict(list)
    for r in runs:
        rows[round(r[0], 1)].append(r)
    lines = []
    for y in sorted(rows, reverse=True):
        text, pen, size, brh = "", None, 0.0, False
        for _, x0, x1, sz, f, t in rows[y]:
            # a gap with no space glyph (a tab) is still a word space
            if (pen is not None and x0 - pen > 0.2 * sz and text
                    and not text.endswith(" ") and not t.startswith(" ")):
                text += " "
            text += t
            pen = x1
            if t.strip():
                size = max(size, sz)
                brh = brh or f.brh
        if text.strip():
            lines.append(Line(y, size, brh, text))
    return lines


def book(path, pages=None):
    """(page number, its lines), without the folio at the head of the page."""
    from pypdf import PdfReader

    reader = PdfReader(path)
    cache = {}
    for pno in pages or range(1, len(reader.pages) + 1):
        lines = page_lines(reader.pages[pno - 1], reader, cache)
        if lines and not lines[0].brh and lines[0].text.strip(" |").isdigit():
            lines = lines[1:]
        yield pno, lines, cache


def main(argv):
    path = argv[1]
    pages = None
    if "--pages" in argv:
        a, _, b = argv[argv.index("--pages") + 1].partition("-")
        pages = range(int(a), int(b or a) + 1)

    report = "--report" in argv
    unknown, misfits, places = collections.Counter(), [], {}
    sizes, cache = collections.Counter(), {}
    everything = []
    for pno, lines, cache in book(path, pages):
        everything.append((pno, lines))
        for ln in lines:
            sizes[round(ln.size)] += len(ln.text)
    body = sizes.most_common(1)[0][0] if sizes else 0

    for pno, lines in everything:
        if not report and "--headings" not in argv:
            print("=== page %d ===" % pno)
        for ln in lines:
            if report:
                seen = collections.Counter()
                decode(ln.text, seen, lambda why, at: misfits.append(
                    (why, pno, ln.text[max(0, at - 8):at + 5],
                     decode(ln.text[max(0, at - 8):at + 5]))))
                for ch in seen:
                    places.setdefault(ch, (pno, ln.text.strip()[:50]))
                unknown.update(seen)
                continue
            text = re.sub(" +", " ", decode(ln.text)).strip()
            if "--headings" in argv:
                if round(ln.size) > body:
                    print("%d\t%s" % (pno, text))
            else:
                print(text)

    if report:
        print("fonts:")
        for name, brh in sorted({(f.name, f.brh) for f in cache.values()}):
            print("  %-36s %s" % (name, "BRH Devanagari" if brh else "as it is"))
        print("\nunresolved codes (%d distinct, %d in all):"
              % (len(unknown), sum(unknown.values())))
        for ch, n in unknown.most_common():
            print("  %s U+%04X %5d   p%d %s" % ((ch, ord(ch), n) + places[ch]))
        print("\nmisfit pieces (%d):" % len(misfits))
        for why, n in collections.Counter(m[0] for m in misfits).most_common():
            print("  %5d  %s" % (n, why))
        for why, pno, raw, dec in misfits:
            print("  p%-4d %-28s %-16s %s" % (pno, why, raw, dec))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
