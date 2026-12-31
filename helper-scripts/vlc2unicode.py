#!/usr/bin/env python3
"""Read the Devanagari text out of a Vedic Literature Collection PDF.

The Maharishi University of Management "Vedic Literature Collection" PDFs (and
other books set the same way: QuarkXPress on Windows, printed to Acrobat
Distiller 5) carry a real text layer, but it is not Unicode.  The Devanagari
font is a pre-Unicode 8-bit one whose bytes name pieces of syllables, and the
subsets Distiller embedded are called things like MSTT31b3f9fa67O15204302, so
the original font name is gone.  Copying text out gives

    ai6pur;,m(          for    अग्निपुराणम्

Each byte is a glyph: `a` is अ, `¶` is the conjunct ग्न, `;` is the vowel sign
ा, `(` is virama.  The ToUnicode CMaps map those bytes back to the Latin and
symbol characters you see above, which is why pdftotext produces them; they say
nothing about the Devanagari.  So this script walks the content stream itself,
takes the byte stream font by font, and rebuilds the syllables.

Nothing is guessed: the table below was read off the rendered pages of
Agni_Puranam.pdf.  Three things are not linear and need rebuilding:

  * the vowel sign ि is written BEFORE its consonant (and the font has five
    width-matched variants of it: i … ≤ · æ);
  * repha, र्, is written AFTER the syllable it is read before (`sg;Rid"` is
    सर्गादिः), and `|` is repha and anusvara in one glyph;
  * a few ligatures take two codes (`ˇ_` is क्त).

Two more are visible only in the page geometry: the face overflows 256 slots,
so Quark writes a second subset with an encoding of its own, told from the
roman faces by its glyph widths; and a word space can be a move of the pen
rather than a space glyph.

Usage:
    python3 vlc2unicode.py BOOK.pdf             whole book, page markers
    python3 vlc2unicode.py BOOK.pdf --pages 35  one page or a range (35-40)
    python3 vlc2unicode.py BOOK.pdf --report    fonts, and every code the
                                                table does not cover
Needs pypdf and nothing else.
"""

import re
import sys
import zlib
import collections

# ---------------------------------------------------------------- the table
# Full consonants (they carry the inherent a).
CONS = {
    "k": "क", "%": "ख", "g": "ग", "`": "घ", "õ": "ङ",
    "c": "च", "z": "छ", "j": "ज", "Z": "झ", "H": "ञ्",
    "$": "ट", "#": "ठ", "@": "ड", "!": "ढ", ",": "ण",
    "t": "त", "q": "थ", "d": "द", "/": "ध", "n": "न",
    "p": "प", "f": "फ", "b": "ब", ".": "भ", "m": "म",
    "y": "य", "r": "र", "l": "ल", "v": "व",
    "x": "श", "W": "ष", "s": "स", "h": "ह",
}

# Half forms: a consonant with its virama, drawn without the vertical stroke.
HALF = {
    "K": "क्", "G": "ग्", "C": "च्", "T": "त्", "Q": "थ्", "N": "न्",
    "P": "प्", "B": "ब्", "M": "म्", "Y": "य्", "L": "ल्", "V": "व्",
    "X": "श्", "„": "ष्", "S": "स्", "J": "ज्", "?": "ध्", "<": "ण्",
    "~": "घ्",    # its own slot, drawn only before य and व (अर्घ्यं p. 49, लघ्वी)
}

# Conjuncts and other syllable pieces the font draws as one glyph.
LIG = {
    "¶": "ग्न", "ˆ": "ह्न", "˜": "ह्म", "≈": "श्र", "ê": "श्व", "Á": "ह्य",
    "Ó": "ह्ल", "Ò": "ह्ल", "◊": "ह्व", "∑": "ष्ट", "Ç": "ष्ट्व", "¢": "प्त",
    "£": "क्र", "’": "कृ", "Í": "शृ", "ı": "द्ध", "ª": "म्न", "Ø": "ट्ट",
    "ˇ": "त्त", "Ê": "त्त्", "√": "द्व", "∆": "ज्ज", "ﬂ": "घ्न", "à": "त्न",
    "•": "न्न", "∞": "च्च", "ò": "स्न", "ñ": "स्न", "ß": "स्र", "\r": "ह्ण", "∂": "द्द", "∫": "द्भ",
    "Ô": "ञ्ज", "Î": "दृ", "“": "प्न", "\u201d": "ड्ड", "\u0152": "द्भ्य", "µ": "द्म", "Ì": "द्ग", "›": "ध्न",
    "&": "द्रु", "ä": "द्ब", "‘": "क्क", "§": "ङ्ग्र", "¤": "ङ्क्त", "Õ": "ङ्क्ष",
    "´": "द्घ", "\u2126": "छ्रु", "ƒ": "ङ्ख", "©": "ङ्ग", "Ï": "ङ्घ", "˚": "ङ्क",
    "ï": "ङ्कु", "Ñ": "ङ्म", "ç": "ञ्च", "í": "श्च", "D": "ज्ञ",
    ":": "ख्", "œ": "ष्ठ", "ﬁ": "घ्न", "¥": "द्य", "{": "द्र", "]": "त्र", "}": "त्र्",
    ">": "भ्", "=": "क्ष", "+": "क्ष्", "Â": "रू", "®": "रु",
    "Û": "हु", "¸": "हु", "Ù": "हू", "˙": "हृ",
}

# Independent vowels and the pranava.
VOWEL = {"a": "अ", "A": "ऋ", "\u00c5": "ॠ", "î": "इ", "È": "ई", "¨": "उ", "Ë": "ऊ",
         "E": "ए", "—": "ॐ"}

# Vowel signs written after their consonant, as Unicode wants them.
POST = {";": "ा", "u": "ु", "⁄": "ु", "ë": "ु", "ü": "ु",
        "U": "ू", "À": "ू", "Ü": "ू",
        "O": "ृ", "»": "ृ", "é": "ृ", "ø": "ॄ",
        "I": "ी", "°": "ी", "«": "ी",
        "e": "े", "º": "े", "π": "े", "É": "े", "w": "ै", "ì": "ै", "¯": "ै",
        "\u0178": "ै",                   # a wide ऐ-sign, over भ, ठ, ढ, ष्ट्व
        "o": "ो", "*": "ौ"}

# The vowel sign i, which this font writes before its consonant.
PRE = {"i": "ि", "…": "ि", "≤": "ि", "·": "ि", "æ": "ि", "‚": "ि",
       "\u00c6": "ि"}

# Marks and punctuation.
MARK = {"'": "ं", "˘": "ं", "÷": "ं", "\\": "ँ", '"': "ः",
        "\n": "",
        "å": "ऽ", "(": "्", "™": "्", "±": "्", ")": "।"}

PUNCT = {" ": " ", ".": None}        # '.' is भ; a real stop never occurs here
POSTBASE = {"[": "्र", "^": "्र", "\u00e2": "्र",   # drawn under the cluster
            "‰": "्य"}

# Spacing symbols of their own: the two visarga allophones this edition prints
# before a guttural (क, ख) and before a labial (प, फ).
SPACING = {"\u00e3": "\u1cf5"}        # jihvamuliya; upadhmaniya: see EXTRA
REPHA = {"R", "ú", "\u2039", "\u2265"}                   # र्, written after its syllable
REPHA_ANUSVARA = {"|"}               # र् and ं in one glyph
DIGITS = {str(n): chr(0x0966 + n) for n in range(10)}
SKIP = {"\u2260"}                    # a thin kerning piece, drawn as nothing
PASS = {"-", "(", ")", "\u1cf6"}     # real punctuation, left alone

# The Devanagari face needs more than 256 slots, so Quark writes a second
# subset for the few glyphs that do not fit, with an encoding of its own.  A
# code whose width differs from the main subset's is one of those: this maps
# (code, width) to the glyph the page actually shows.
EXTRA = {(230, 452): "\u1cf6"}       # upadhmaniya, printed before प and फ

# Pieces that belong to the letter before them: a gap in front of one of these
# is the pen placing a mark, never a word space.
HANGS_ON = (set(POST) | set(MARK) | set(POSTBASE) | REPHA | REPHA_ANUSVARA
            | SKIP)

# The roman faces are transliteration fonts: a few slots carry diacritics.
ROMAN = {"\u0152": "\u0101", "\u00e5": "\u0101", "\u00a5": "\u012b",
         "\u02c6": "\u1e47", "\u02c7": "\u1e6d", "\u00cd": "\u015a"}


def decode_roman(text):
    return "".join(ROMAN.get(ch, ch) for ch in text)


# अ followed by a vowel sign is one letter in Unicode.
NORM = [("अा", "आ"), ("अै", "ऐ"), ("अौ", "औ"), ("अे", "ए"), ("अो", "ओ"), ("एे", "ऐ"),
        ("ाे", "ो"), ("ाै", "ौ"),       # the font writes ो as ा + े
        ("ुू", "ू"),                     # ू under a conjunct: hook plus tail
        ("ंं", "ं"),                     # the same mark struck twice, width 0
        ("र्र्", "र्"),                    # likewise the repha
        ("ं्", "्ं")]                    # the virama belongs to the consonant


def decode(text, unknown=None):
    """One font run of legacy characters -> Devanagari.

    The vowel sign ि is held until its whole cluster is written, since the
    font puts it first and Unicode wants it last: `ip[y` is प्रिय, not पि्रय.
    """
    out = []           # finished clusters
    cluster = []
    pending = ""       # a pre-posed ि waiting for its cluster
    placed = False     # ... and whether its consonant has been written yet

    def close():
        if cluster:
            out.append("".join(cluster))
            del cluster[:]

    def flush():
        nonlocal pending, placed
        if pending and placed:
            cluster.append(pending)
            pending = ""
            placed = False

    i = 0
    while i < len(text):
        ch = text[i]
        i += 1
        if ch == "\u02c7":              # त्त, or क् when its त follows
            j = i
            while j < len(text) and (text[j] in MARK or text[j] in POST):
                j += 1
            if text[j:j + 1] == "_":
                flush()
                close()
                cluster.append("क्त")
                placed = bool(pending)
                flush()                  # शक्तिं is written x i ˇ ' _
                for mark in text[i:j]:
                    cluster.append(MARK[mark] if mark in MARK else POST[mark])
                i = j + 1
                continue

        if ch in SKIP:
            continue
        if ch in PRE:
            flush()
            pending = PRE[ch]
            placed = False
        elif ch in HALF:
            flush()
            if not cluster or cluster[-1] not in HALF.values():
                close()
            cluster.append(HALF[ch])
        elif ch in CONS or ch in LIG or ch in VOWEL:
            flush()
            if not (cluster and cluster[-1].endswith("्")):
                close()
            piece = CONS.get(ch) or LIG.get(ch) or VOWEL[ch]
            cluster.append(piece)
            if pending and ch not in VOWEL and not piece.endswith("्"):
                placed = True       # a half form is not the ि's consonant
        elif ch in POSTBASE:
            cluster.append(POSTBASE[ch])
        elif ch in POST or ch in MARK:
            if MARK.get(ch) == "्" and pending:
                cluster.append("्")      # षट्त्रिं: an explicit virama does not
                placed = False          # end the ि's cluster, like a half form
                continue
            flush()
            if ch in POST and cluster and cluster[-1].endswith("्"):
                cluster[-1] = cluster[-1][:-1]   # the sign supplies the stem
            cluster.append(POST.get(ch) if ch in POST else MARK[ch])
        elif ch in REPHA or ch in REPHA_ANUSVARA:
            flush()
            if ch in REPHA and cluster == ["इ"]:
                cluster[0] = "ई"        # ई is drawn as इ plus that same hook
            else:
                cluster.insert(0, "र्")  # read before its own syllable
                if ch in REPHA_ANUSVARA:
                    cluster.append("ं")
        elif ch in SPACING:
            flush()
            close()
            out.append(SPACING[ch])
        elif ch in DIGITS:
            flush()
            close()
            out.append(DIGITS[ch])
        elif ch == " ":
            flush()
            close()
            out.append(" ")
        else:
            flush()
            close()
            out.append(ch)
            if unknown is not None and ch not in PASS:
                unknown[ch] += 1
    flush()
    close()
    if pending:
        out.append(pending)
    s = "".join(out)
    for a, b in NORM:
        s = s.replace(a, b)
    # शिशुं may be typed with its dot first; Unicode wants the vowel sign first
    return re.sub("([ंँ])([ािीुूृॄेैोौ])", r"\2\1", s)


# ------------------------------------------------------- reading the PDF
def font_chars(font):
    """byte -> the legacy character the font draws.

    The glyph names in /Differences are the authority (they are stock Adobe
    names, carrying no Devanagari meaning, but they name the byte the same way
    every tool sees it).  ToUnicode fills any gap; it is often incomplete.
    """
    from pypdf._codecs import adobe_glyphs

    table = {}
    tu = font.get("/ToUnicode")
    if tu is not None:
        data = tu.get_object().get_data()
        if isinstance(data, bytes):
            data = data.decode("latin-1", "replace")
        for a, b in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", data):
            if len(a) <= 4 and len(b) >= 4:
                try:
                    table[int(a, 16)] = "".join(
                        chr(int(b[j:j + 4], 16)) for j in range(0, len(b), 4))
                except ValueError:
                    pass
    enc = font.get("/Encoding")
    if enc is not None and not isinstance(enc, str):
        code = 0
        for d in (enc.get_object().get("/Differences") or []):
            if isinstance(d, int):
                code = d
            else:
                ch = adobe_glyphs.get(str(d))
                if ch:
                    table[code] = ch
                code += 1
    return table


def is_devanagari(font):
    """The Devanagari subsets carry the whole 8-bit page; the roman ones don't."""
    enc = font.get("/Encoding")
    if enc is None or isinstance(enc, str):
        return False
    diffs = enc.get_object().get("/Differences") or []
    return len([d for d in diffs if not isinstance(d, int)]) >= 120


def font_widths(font):
    """code -> advance width, in 1/1000 em, so it does not depend on the size."""
    first = int(font.get("/FirstChar", 0))
    return {first + i: int(w) for i, w in enumerate(font.get("/Widths") or [])}


def same_typeface(font, chars, main):
    """Is this small subset the Devanagari face too?

    A subset that holds only a handful of glyphs cannot be told apart by the
    size of its /Differences, and the glyph names say nothing.  Its metrics do:
    the widths are in em units, so the same typeface at another size still
    gives the same numbers.  Only the codes the subset really draws count --
    the rest of its /Widths is a filler value.
    """
    own = font_widths(font)
    shared = [c for c in chars if c in own and c in main]
    if len(shared) < 3:
        return False
    return sum(own[c] == main[c] for c in shared) >= 0.6 * len(shared)


ESC = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}


def unescape(b):
    out, i = bytearray(), 0
    while i < len(b):
        if b[i:i + 1] == b"\\" and i + 1 < len(b):
            nxt = b[i + 1:i + 2]
            if nxt.isdigit():
                j = i + 1
                while j < len(b) and j < i + 4 and b[j:j + 1].isdigit():
                    j += 1
                out.append(int(b[i + 1:j], 8) & 0xFF)
                i = j
                continue
            out += ESC.get(nxt, nxt)
            i += 2
            continue
        out += b[i:i + 1]
        i += 1
    return bytes(out)


NUM = rb"[-\d.]+"
TOK = re.compile(rb"/([A-Za-z0-9#_.+-]+)\s+" + NUM + rb"\s+Tf"
                 rb"|(" + NUM + rb")\s+(" + NUM + rb")\s+(?:Td|TD)"
                 rb"|" + NUM + rb"\s+" + NUM + rb"\s+" + NUM + rb"\s+"
                 + NUM + rb"\s+(" + NUM + rb")\s+(" + NUM + rb")\s+Tm"
                 rb"|(" + NUM + rb")\s+TL"
                 rb"|\((?:[^()\\]|\\.)*\)\s*Tj"
                 rb"|\[(?:\s|" + NUM + rb"|\((?:[^()\\]|\\.)*\))*\]\s*TJ"
                 rb"|T\*|BT|ET", re.S)
STR = re.compile(rb"\((?:[^()\\]|\\.)*\)", re.S)


def page_lines(pg):
    """[(is_devanagari, text)] in reading order, one entry per printed line.

    Quark sets a line in several pieces, repositioning between them for
    kerning, so runs are grouped by their baseline rather than taken one Tj at
    a time.
    """
    res = pg.get("/Resources", {})
    fonts = (res.get("/Font") or {})
    tables, kinds, widths = {}, {}, {}
    main = {}
    for ref in fonts.values():
        f = ref.get_object()
        if is_devanagari(f):
            main = font_widths(f)
            break
    for key, ref in fonts.items():
        f = ref.get_object()
        table = font_chars(f)
        dev = is_devanagari(f)
        if not dev and main and same_typeface(f, table, main):
            dev = True                  # the second Devanagari subset
            own = font_widths(f)

            def reencoded(c, ch):
                """A code this subset draws at another width is another glyph."""
                if c not in own or c not in main or own[c] == main[c]:
                    return ch
                return EXTRA.get((c, own[c]), "\ufffd")

            table = {c: reencoded(c, ch) for c, ch in table.items()}
        tables[key] = table
        kinds[key] = dev
        widths[key] = font_widths(f)
    try:
        content = pg.get_contents().get_data()
    except Exception:
        return []
    if content[:2] == b"\x78\x9c":
        content = zlib.decompress(content)

    runs = []                 # (y, x, is_devanagari, text, space_before)
    x = y = 0.0
    leading = 0.0
    font = None
    pen = None                # where the previous run ended, in text units
    for m in TOK.finditer(content):
        tok = m.group(0)
        if tok.endswith(b"Tf"):
            font = "/" + m.group(1).decode("latin-1")
        elif tok.endswith(b"Td") or tok.endswith(b"TD"):
            x += float(m.group(2))
            y += float(m.group(3))
            if tok.endswith(b"TD"):
                leading = -float(m.group(3))
        elif tok.endswith(b"Tm"):
            x = float(m.group(4))
            y = float(m.group(5))
            pen = None        # a new matrix: x is no longer comparable
        elif tok.endswith(b"TL"):
            leading = float(m.group(6))
        elif tok == b"T*":
            y -= leading
            pen = None
        elif tok.endswith(b"Tj") or tok.endswith(b"TJ"):
            table = tables.get(font, {})
            codes = [c for s in STR.findall(tok) for c in unescape(s[1:-1])]
            text = "".join(table.get(c, chr(c)) for c in codes)
            width = widths.get(font, {})
            adv = sum(width.get(c, 0) for c in codes) / 1000.0
            # Quark often makes a word space by moving the pen instead of
            # drawing one, so a gap wider than half a space is a space.
            gap = pen is not None and x - pen >= 0.5 * (width.get(32) or 250) / 1000.0
            if text:
                runs.append((round(y, 1), x, kinds.get(font, False), text, gap))
            pen = x + adv

    lines = collections.defaultdict(list)
    for n, (ry, rx, kind, text, gap) in enumerate(runs):
        lines[ry].append((n, kind, text, gap))

    out = []
    for ry in sorted(lines, reverse=True):          # top of the page first
        parts = sorted(lines[ry])                   # as written: Quark sets a
        joined, kind = [], parts[0][1]              # line left to right, and
        for _, k, t, gap in parts:                  # only the pen's x moves
            if k != kind and joined:
                out.append((kind, "".join(joined)))
                joined, kind = [], k
            if (gap and joined and not joined[-1].endswith(" ")
                    and not t.startswith(" ")
                    and not (k and t[:1] in HANGS_ON)):
                joined.append(" ")
            joined.append(t)
        if joined:
            out.append((kind, "".join(joined)))
    return out


def main(argv):
    from pypdf import PdfReader

    path = argv[1]
    report = "--report" in argv
    marks = "--page-marks" in argv or not report
    pages = None
    if "--pages" in argv:
        spec = argv[argv.index("--pages") + 1]
        a, _, b = spec.partition("-")
        pages = range(int(a), int(b or a) + 1)

    reader = PdfReader(path)
    unknown = collections.Counter()
    where = {}
    if report:
        print("fonts:")
        seen = set()
        for pno in (pages or range(1, min(60, len(reader.pages)) + 1)):
            for key, ref in (reader.pages[pno - 1].get("/Resources", {})
                             .get("/Font") or {}).items():
                f = ref.get_object()
                name = str(f.get("/BaseFont"))
                if name in seen:
                    continue
                seen.add(name)
                print("  %-40s %s" % (
                    name.lstrip("/"),
                    "devanagari" if is_devanagari(f) else "roman"))

    for pno in (pages or range(1, len(reader.pages) + 1)):
        if marks:
            print("=== page %d ===" % pno)
        for kind, text in page_lines(reader.pages[pno - 1]):
            if kind:
                line = decode(text, unknown if report else None)
                for ch in set(text):
                    if ch in unknown and ch not in where:
                        where[ch] = (pno, text.strip()[:60])
            else:
                line = decode_roman(text)
            if not report:
                print(line)

    if report:
        print("\nunresolved codes (%d distinct, %d in all):"
              % (len(unknown), sum(unknown.values())))
        for ch, n in unknown.most_common():
            pno, ctx = where.get(ch, ("?", ""))
            print("  %-3s U+%04X %6d   p%-4s %s" % (repr(ch)[1:-1], ord(ch),
                                                    n, pno, ctx))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
