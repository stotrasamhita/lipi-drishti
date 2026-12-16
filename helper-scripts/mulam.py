#!/usr/bin/env python3
"""mulam -- the Devanagari mulam alone, clean, from a Gita Press PDF.

    python3 mulam.py BOOK.pdf > mulam.txt
    python3 mulam.py BOOK.pdf --pages 45-60 --page-marks
    python3 mulam.py BOOK.pdf --weight any --commentary    # keep everything

chanakya2unicode.py decodes every glyph in the file: verse, translation,
commentary, running heads, page numbers and ornaments alike.  This drops all but
the root text, using what the typesetting itself says rather than guessing from
the words:

  * the FONT FAMILY separates scripts.  The Sanskrit is in Chanakya, an English
    translation is in Nalanda, so keeping only Devanagari drops the translation.
    The filter runs per glyph, because one line holds a verse and its
    translation.
  * the STYLE and SIZE separate text from apparatus.  The mulam is bold at one
    size per book (14pt in the Ramayana kandas, 16 in the Bhagavata, 17 in
    Stotraratnavali); the Hindi commentary is regular and a point or two smaller,
    and so are the bold Hindi speaker headings set inside it ("सूतजी कहते हैं—"),
    which weight alone cannot tell from a verse.  Italic Chanakya is the Sanskrit
    speaker tag (सूत उवाच) and Sanskrit prose, never Hindi in any book checked,
    so it is kept whatever its size.  The sizes are learnt from the book itself:
    the bold size that carries the most characters is the verse size.  --weight
    any turns the whole filter off.
  * the COLUMNS are read one after the other.  The Ramayana sets its verses in
    two columns, so sorting the whole page by height interleaves them (verse 1,
    5, 2, 6 ...); lines right of the page centre are emitted after the ones left
    of it whenever the two sides cover the same band of the page.
  * the POSITION drops the furniture.  Running heads and page numbers sit in the
    top band of the page; the page number cannot be split off textually, since
    a page number followed by a heading reads as one number (page 46 before
    heading 15 is "4615-").
  * PageMaker fakes bold by drawing a heading several times, so runs that repeat
    at one position are collapsed.

Printed line structure is kept: one printed line per output line, one pada per
line as the book sets it.  Verse numbers are kept.  Nothing is normalised and
no editorial convention is applied -- this is the print, as printed.
"""
import argparse, importlib.util, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

def _decoder():
    spec = importlib.util.spec_from_file_location(
        "chanakya2unicode", HERE / "chanakya2unicode.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

# Tf, the text-matrix and line operators, the CTM (a block of verse is often
# placed by its own cm) and the text-showing operators, so each run carries a
# position on the page.
TOK = re.compile(rb"""
      /(?P<font>[A-Za-z0-9\#_.+-]+)\s+(?P<tf>[-\d.]+)\s+Tf
    | (?P<ma>[-\d.]+)\s+[-\d.]+\s+[-\d.]+\s+(?P<md>[-\d.]+)\s+
      (?P<me>[-\d.]+)\s+(?P<mf>[-\d.]+)\s+(?P<mop>Tm|cm)
    | (?P<tx>[-\d.]+)\s+(?P<ty>[-\d.]+)\s+(?P<dop>TD|Td)
    | (?P<tl>[-\d.]+)\s+TL
    | (?P<show>\((?:[^()\\]|\\.)*\)\s*Tj|\[(?:[^\[\]\\]|\\.)*\]\s*TJ)
    | (?P<op>T\*|ET|q|Q)
""", re.S | re.X)


def placed_runs(c2u, pg):
    """[(x, y, [(basefont, glyphname, size), ...]), ...] in content-stream order.

    Positions are in page space: the text matrix is composed with the graphics
    CTM, because the books place a block of verse with its own `cm`, and without
    that two blocks on one page carry heights that cannot be compared.  The size
    is the Tf size times the VERTICAL scale: PageMaker condenses a tight line
    horizontally (a 16pt verse set at 14.4 wide), so the horizontal scale would
    split one size in two."""
    enc = c2u.page_encodings(pg)
    try:
        data = pg.get_contents().get_data()
    except Exception:
        return []
    cur = None; tf = 1.0; lead = 0.0
    tx = ty = 0.0; tscx = tscy = 1.0    # text matrix: position, and a and d
    ctm = (1.0, 1.0, 0.0, 0.0); stack = []       # (a, d, e, f)
    buf = []; out = []
    def place():
        a, d, e, f = ctm
        return round(a * tx + e, 1), round(d * ty + f, 1)
    def flush():
        nonlocal buf
        if buf:
            x, y = place(); out.append((x, y, buf)); buf = []
    for mt in TOK.finditer(data):
        if mt.group("font"):
            cur = "/" + mt.group("font").decode(); tf = float(mt.group("tf"))
        elif mt.group("mop"):
            if mt.group("mop") == b"Tm":
                flush()
                tscx, tscy = float(mt.group("ma")), float(mt.group("md"))
                tx, ty = float(mt.group("me")), float(mt.group("mf"))
            else:                                   # cm: compose, scale only
                flush()
                a, d, e, f = ctm
                ctm = (a * float(mt.group("ma")), d * float(mt.group("md")),
                       e + a * float(mt.group("me")), f + d * float(mt.group("mf")))
        elif mt.group("dop"):
            flush()
            # Td/TD offsets are TEXT space: the books put the point size in the
            # text matrix (14 0 0 14 ...), so one line down is -1.2, not -16.8
            tx += tscx * float(mt.group("tx"))
            ty += tscy * float(mt.group("ty"))
            if mt.group("dop") == b"TD": lead = -float(mt.group("ty"))
        elif mt.group("tl"):
            lead = float(mt.group("tl"))
        elif mt.group("op"):
            op = mt.group("op")
            if op == b"T*":              # next line: without the leading, every
                flush(); ty -= tscy * lead   # line of a T*-set block shares one y
            elif op == b"q":
                flush(); stack.append(ctm)
            elif op == b"Q":
                flush()
                if stack: ctm = stack.pop()
            else:
                flush()
        else:
            bf, em = enc.get(cur, ("", {}))
            size = round(tf * tscy * ctm[1], 1)
            for lit in re.findall(rb"\((?:[^()\\]|\\.)*\)", mt.group("show")):
                for byte in c2u.unescape(lit[1:-1]):
                    buf.append((bf, em.get(byte, f"?{byte:02X}"), size))
    flush()
    merged = []                      # a line broken mid-cluster (see c2u.merge_dangling)
    for x, y, run in out:
        if merged and (c2u._dangling([g for f, g, z in merged[-1][2]])
                       or c2u._continues([g for f, g, z in run])):
            merged[-1] = (merged[-1][0], merged[-1][1], merged[-1][2] + run)
        else:
            merged.append((x, y, run))
    return merged


def style(basefont):
    """bold / italic / reg -- the three Chanakya cuts the books use."""
    if basefont.endswith("Italic") and "Bold" not in basefont: return "italic"
    if "BoldItalic" in basefont: return "italic"
    return "bold" if "Bold" in basefont else "reg"


def wanted_glyph(c2u, basefont, size, mode, verse, comm):
    """Is this glyph part of what we are extracting?"""
    if c2u.family(basefont) != "chanakya":
        return False
    if mode == "any":
        return True
    st = style(basefont)
    if mode == "commentary":                 # Hindi: regular at the prose size,
        return st != "italic" and comm is not None \
               and abs(size - comm) < 0.5    # and its bold speaker headings
    if st == "italic":                       # Sanskrit speaker tag / prose
        return verse is None or size >= verse - 2.5
    # verse size or larger: a sarga heading is set bigger (20pt against 14),
    # while the Hindi speaker headings inside the commentary are smaller
    return st == "bold" and (verse is None or size > verse - 0.5)


def columns(lines, mid):
    """Two-column pages read column by column, not across the page.

    A page is two-column when lines start on both sides of its centre and the
    two sides cover the same band of it; a centred heading or a stray indent
    does not qualify, so single-column pages are left in reading order."""
    left  = [l for l in lines if l[1] < mid]
    right = [l for l in lines if l[1] >= mid]
    if len(right) < 2 or len(left) < 2:
        return lines
    def band(rows): return min(r[0] for r in rows), max(r[0] for r in rows)
    l0, l1 = band(left); r0, r1 = band(right)
    overlap = min(l1, r1) - max(l0, r0)
    if overlap <= 0 or overlap < 0.5 * min(l1 - l0, r1 - r0):
        return lines
    return left + right


def page_lines(c2u, pg, mode="mulam", verse=None, comm=None):
    """Devanagari lines of one page as [(y, x, text)], in reading order."""
    wanted = []
    for x, y, run in placed_runs(c2u, pg):
        keep = [(f, g) for f, g, z in run
                if wanted_glyph(c2u, f, z, mode, verse, comm)]
        if not keep:
            continue
        text = c2u.decode_run(keep)
        if text.strip():
            wanted.append((round(y, 1), round(x, 1), text))
    seen = set(); uniq = []                      # collapse fake-bold overprints
    for y, x, t in wanted:
        if (y, x, t) in seen: continue
        seen.add((y, x, t)); uniq.append((y, x, t))
    uniq.sort(key=lambda r: (-r[0], r[1]))
    box = pg.mediabox
    return columns(uniq, (float(box.left) + float(box.right)) / 2)


FOLIO = re.compile(r"^\(\s*[0-9\u0966-\u096f]{1,4}\s*\)$")


def book_profile(c2u, pages):
    """One pass over the book for what the whole file decides:

    * the point size the mulam is set at, and the one the commentary is: the
      bold and the regular size that carry the most characters;
    * which pages are FRONT MATTER.  Gita Press folios the front matter in
      parentheses -- "(४)", "(41)" -- and the body with a bare number beside a
      running head, so the front matter is every page up to the last
      parenthesised folio: title page, dedication, contents, and the pūjā and
      māhātmya extracts printed before the text.
    """
    bold = {}; reg = {}; folios = set()
    for pi, pg in enumerate(pages, 1):
        try: top = float(pg.mediabox.top)
        except Exception: top = 0.0
        for x, y, run in placed_runs(c2u, pg):
            for f, g, z in run:
                if c2u.family(f) != "chanakya": continue
                d = bold if style(f) == "bold" else (reg if style(f) == "reg" else None)
                if d is not None: d[z] = d.get(z, 0) + 1
            if y > top - 30 and FOLIO.match(c2u.decode_run(
                    [(f, g) for f, g, z in run]).strip()):
                folios.add(pi)
    pick = lambda d: max(d, key=d.get) if d else None
    return pick(bold), pick(reg), front_pages(folios, len(pages))


def front_pages(folios, n_pages):
    """Pages 1..k, where k ends the run of parenthesised folios that starts near
    the front of the book.  Not every front page carries one (the title page has
    no folio at all), and a stray parenthesised number elsewhere is not front
    matter -- the last page of the Bhagavata carries "(१०२४)"."""
    start = max(12, 0.12 * n_pages); last = 0
    for pi in sorted(folios):
        if (not last and pi <= start) or (last and pi - last <= 8): last = pi
        elif last: break
    return set(range(1, last + 1))


DIGITS = "०१२३४५६७८९0123456789"


def is_furniture(text, y, top, heads):
    """A running head or a page number: in the page's top band, and either a
    line that recurs there at one position across pages, or digits alone."""
    if y < top - 1.0:
        return False
    s = text.strip()
    return bool(s) and (s in heads or all(ch in DIGITS for ch in s))


def main(argv=None):
    ap = argparse.ArgumentParser(description="the Devanagari mulam alone, clean")
    ap.add_argument("pdf")
    ap.add_argument("--pages", help="e.g. 45-60,100 (the whole file is still "
                    "scanned, so that running heads are recognised)")
    ap.add_argument("--weight", choices=("bold", "any"), default="bold",
                    help="bold: mulam only (default); any: all Devanagari")
    ap.add_argument("--commentary", action="store_true",
                    help="the Hindi commentary instead of the mulam")
    ap.add_argument("--verse-size", type=float,
                    help="override the mulam's point size (normally learnt)")
    ap.add_argument("--page-marks", action="store_true",
                    help="emit '=== page N ===' before each page")
    ap.add_argument("--keep-front", action="store_true",
                    help="keep the front matter (title page, contents, the pūjā "
                         "and māhātmya extracts before the text)")
    ap.add_argument("--keep-heads", action="store_true",
                    help="keep running heads and page numbers")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args(argv)

    want = None
    if a.pages:
        want = set()
        for part in a.pages.split(","):
            if "-" in part:
                lo, hi = part.split("-"); want |= set(range(int(lo), int(hi) + 1))
            else:
                want.add(int(part))

    c2u = _decoder()
    pages = c2u.PdfReader(a.pdf).pages

    mode = "any" if a.weight == "any" else ("commentary" if a.commentary else "mulam")
    verse, comm, front = book_profile(c2u, pages)
    if a.keep_front: front = set()
    if a.verse_size: verse = a.verse_size

    # A running head is whatever short line recurs in the top band of many pages.
    tops = {}
    for pi, pg in enumerate(pages, 1):   # every page: the head set is learnt
        lines = page_lines(c2u, pg, mode, verse, comm)   # from the whole book,
                                                         # not from --pages
        if lines:
            tops[pi] = lines
    head_count = {}
    for lines in tops.values():          # the whole top band: the page number
        top = lines[0][0]                # sits beside the head, further left
        for y, x, t in lines:
            if y < top - 1.0: break
            k = (round(y), round(x), t.strip())   # a head recurs at one position
            head_count[k] = head_count.get(k, 0) + 1
    heads = {k[2] for k, c in head_count.items() if c >= 3}
    if mode != "any":          # the size filter already drops the running head
        heads = set()          # (13pt against a 16pt verse); learning one here
                               # would eat a real heading or speaker tag that
                               # happens to open a page

    kept = dropped = 0; front_dropped = 0
    for pi, lines in tops.items():
        if want and pi not in want: continue
        if pi in front:
            front_dropped += len(lines); continue
        body = []
        for y, x, t in lines:
            if not a.keep_heads and is_furniture(t, y, lines[0][0], heads):
                dropped += 1; continue
            body.append(t); kept += 1
        if not body: continue
        if a.page_marks: print(f"\n=== page {pi} ===")
        for t in body: print(t)
    if a.report:
        print(f"\n--- {len(tops)} pages, {kept} lines kept, "
              f"{dropped} head/page-number and {front_dropped} front-matter "
              f"lines dropped; "
              f"mulam {verse}pt, commentary {comm}pt", file=sys.stderr)
        if heads: print(f"    running head(s): {sorted(heads)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
