"""Text of a PDF whose ToUnicode map is lossy, read back from the glyph names of its embedded fonts.

  python3 helper-scripts/glyphnames2unicode.py BOOK.pdf > book.txt
  python3 helper-scripts/glyphnames2unicode.py BOOK.pdf --pages 5-12

Calibre (and other) PDFs set in Lohit Tamil map only the base letters in ToUnicode, so copying text
loses every ligature (கி, க்ஷ, ஜு...). The subset TrueType font keeps its glyph names (u0B95_u0BBF.abvs,
u0B95_u0BCD_u0BB7.akhn): each name is read as the code points it lists, its .suffix dropped, and the
pre-base vowel signs (ெ ே ை), drawn before the consonant, are moved after it and composed (ொ ோ ௌ).
Glyphs whose names say nothing (glyph175) are listed in FIX; any other unknown glyph prints as ⁇ and is
counted on stderr, never guessed. Glyphs with ordinary names (period, quotedblleft) and fonts without
usable names fall back to the ToUnicode map, which is right for them.

Output: `### NNNN` before each page, then one text box (a paragraph, a heading, a verse line) per line.
Needs pdfminer.six and fontTools.
"""
import argparse
import collections
import io
import re
import sys
import unicodedata

from fontTools.ttLib import TTFont
from pdfminer.high_level import extract_pages
from pdfminer.layout import LAParams, LTTextBox
from pdfminer.pdffont import PDFCIDFont
from pdfminer.pdftypes import resolve1

FIX = {'glyph175': 'ஜு', 'glyph194': 'ஜூ'}     # Lohit Tamil: unnamed ligatures, read from the outlines
UNK = collections.Counter()
PRE = 'ெேை'
CONS = ''.join(chr(c) for c in range(0x0B95, 0x0BBA))


def name2text(n):
    if n in FIX:
        return FIX[n]
    if re.fullmatch(r'uni[0-9A-Fa-f]{4}', n):
        return chr(int(n[3:], 16))
    out = ''
    for part in n.split('_'):
        part = part.split('.')[0]
        if not re.fullmatch(r'u[0-9A-Fa-f]{4,5}', part):
            return None
        out += chr(int(part[1:], 16))
    return out


def font_map(font):
    """CID -> text from the embedded TrueType's glyph names (CID = GID for Identity-H), or None."""
    try:
        desc = resolve1(font.descriptor) if hasattr(font, 'descriptor') else None
        ff = resolve1(desc.get('FontFile2')) if desc else None
        if ff is None:
            return None
        order = TTFont(io.BytesIO(ff.get_data())).getGlyphOrder()
    except Exception:
        return None
    m = {i: name2text(n) for i, n in enumerate(order)}
    named = sum(1 for v in m.values() if v)
    return (m, order) if named > len(m) // 2 else None


_orig = PDFCIDFont.to_unichr


def to_unichr(self, cid):
    if not hasattr(self, '_gn'):
        self._gn = font_map(self)
    if self._gn is None:
        return _orig(self, cid)
    m, order = self._gn
    t = m.get(cid)
    if t is not None:
        return t
    try:                                         # a name the table does not read (period, glyph42): ToUnicode
        t = _orig(self, cid)
    except Exception:
        t = None
    if not t:
        UNK[(self.basefont, cid, order[cid] if cid < len(order) else '?')] += 1
        return '⁇'
    return t


PDFCIDFont.to_unichr = to_unichr


def reorder(s):
    """Visual order (ெ க ா) to logical (கொ)."""
    s = re.sub('([%s])((?:[%s]்)*[%s])' % (PRE, CONS, CONS), r'\2\1', s)
    s = s.replace('ொ', 'ொ').replace('ோ', 'ோ').replace('ௌ', 'ௌ')
    return unicodedata.normalize('NFC', s)


def pages(path, first=1, last=None):
    for no, page in enumerate(extract_pages(path, laparams=LAParams(line_margin=0.5)), 1):
        if no < first:
            continue
        if last and no > last:
            break
        boxes = []
        for el in page:
            if isinstance(el, LTTextBox):
                t = ' '.join(reorder(ln.get_text()).strip() for ln in el)
                t = re.sub(r'\s+', ' ', t).strip()
                if t:
                    boxes.append(t)
        yield no, boxes


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('pdf')
    ap.add_argument('--pages', help='A-B')
    a = ap.parse_args()
    first, last = (int(x) for x in a.pages.split('-')) if a.pages else (1, None)
    for no, boxes in pages(a.pdf, first, last):
        print(f'### {no:04d}')
        for b in boxes:
            print(b)
    if UNK:
        print('unknown glyphs:', dict(UNK), file=sys.stderr)
    else:
        print('unknown glyphs: none', file=sys.stderr)


if __name__ == '__main__':
    main()
