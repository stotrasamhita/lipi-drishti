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
  * a PLATE goes: a page that carries a full-page illustration and whose every
    line is set larger than the verse is the plate and its caption, not text.
    --keep-plates keeps them.

Printed line structure is kept: one printed line per output line, one pada per
line as the book sets it: runs shown at one height in one column are joined, so
a justified line whose closing danda or verse number is shown separately comes
out whole, and a line that holds nothing but a number is folded into the line
above it.  Verse numbers are kept as the book prints them -- the Ramayana
closes them ("॥२४॥"), the Bhagavata opens them only ("॥९"); nothing is added.  Nothing is normalised and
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
    | (?P<show>\((?:[^()\\]|\\.)*\)\s*Tj|\[(?:\s|[-\d.]+|\((?:[^()\\]|\\.)*\))*\]\s*TJ)
    | (?P<op>T\*|ET|q|Q)
""", re.S | re.X)


def raw_runs(c2u, pg):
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
            buf.extend((bf, g, size) for g in c2u.shown(mt.group("show"), bf, em))
    flush()
    return out


def placed_runs(c2u, pg):
    """raw_runs with the runs that a cluster is spread over joined up."""
    merged = []; names = []; last = None
    for x, y, run in raw_runs(c2u, pg):
        if last is not None and 0.03 < (last - y) / (run[0][2] or 1) < c2u.LOW_MAX:
            run = c2u.lower(run)
        last = y
        here = c2u.shapes(run)
        k = c2u.merge_onto(names[-2:], here)
        if k:
            mx, my, before = merged[-k]
            if here[0] in c2u.LOWERED.values():
                before = c2u.trim(before)
            merged[-k] = (mx, my, before + run)
            names[-k] = c2u.shapes(merged[-k][2])
            if k == 2 and set(names[-1]) == {"space"}:
                del merged[-1], names[-1]
        else:
            merged.append((x, y, run)); names.append(here)
    return raised_spaces(merged)


def raised_spaces(runs):
    """runs, with a word space that was set at the height of a footnote mark put
    back on the line.

    A footnote mark over a line (or the empty place of one that was taken out)
    is a run of its own, set smaller and higher, and the space between the two
    words is often typed there: "मुख्यैः", raised " ", "परिसेवितं".  That run is not
    text, so the space went with it.  A mark without a space may stand inside a
    word (गृ|२|णन्ति), and gives none."""
    out = list(runs)
    for (i, (x0, y0, a)), (x1, y1, mark), (x2, y2, b) in zip(enumerate(runs), runs[1:], runs[2:]):
        up = (y1 - y0) / (a[-1][2] or 1)
        if abs(y0 - y2) <= 0.2 and 0.05 < up < 0.75 and x0 < x1 < x2 \
                and any(g == "space" for f, g, z in mark) \
                and a[-1][1] != "space" and b[0][1] not in ("space", "H", "endash"):
            out[i] = (x0, y0, a + [(a[-1][0], "space", a[-1][2])])
    return out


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
    if st == "italic":       # the Sanskrit speaker tag, Sanskrit prose and the
                             # colophon that closes a stotra, which the books
                             # set at 14-15pt whatever their verse size -- so
                             # the verse-relative floor is capped at 14, or
                             # Stotraratnavali (17pt verse) loses its colophons
        return size >= min(14.0, verse - 2.5) if verse else size >= 14.0
    # verse size or larger: a sarga heading is set bigger (20pt against 14),
    # while the Hindi speaker headings inside the commentary are smaller
    return st == "bold" and (verse is None or size > verse - 0.5)


def footer(lines, mid):
    """Split off the page-wide lines printed UNDER both columns.

    A sarga's colophon is centred at the foot of the page, below both columns,
    so it starts left of the page centre and is read with the left column --
    which puts it ahead of the verses in the right column (Kiṣkindhā p81 ended
    the left column with the colophon of sarga 5 and then ran on into verses
    29-31).  Height cannot tell it apart, because the left column normally
    reaches further down the page than the right.  The content stream can:
    PageMaker writes one block at a time, left column, right column, footer, so
    a line left of the centre that is written after the whole right column is
    one of two things, and the two are told apart by height: a footer, below
    everything else on the page, or the heading of the next sarga, written last
    but set at the top (Kiṣkindhā p72).  Returns (body, footer)."""
    right = [l for l in lines if l[1] >= mid]
    if len(right) < 2:
        return lines, []
    last_right = max(l[4] for l in right)
    cand = [l for l in lines if l[1] < mid and l[4] > last_right]
    rest = [l for l in lines if l not in cand]
    if not cand or not rest:
        return lines, []
    bottom = min(l[0] for l in rest)       # and it has to BE at the foot: the
    foot = [l for l in cand if l[0] < bottom]   # heading of the next sarga is
    if not foot:                                # written last too, at the top
        return lines, []
    return [l for l in lines if l not in foot], foot


def column_edge(lines, mid):
    """The x the second column starts at, or None on a one-column page.

    Only lines of some length count: a justified line's closing danda is shown
    on its own at the right-hand end of its column (x=254 of a 288pt page in
    Stotraratnavali), and a page of them looks like a second column of single
    characters.  The second column proper is where the long lines start again
    right of the page centre."""
    long_rows = [l for l in lines if len(l[2].strip()) >= 8]
    right = [l for l in long_rows if l[1] >= mid]
    if len(right) < 2 or len(long_rows) - len(right) < 2:
        return None
    return min(l[1] for l in right)


def columns(lines, mid):
    """Two-column pages read column by column, not across the page.

    A page is two-column when long lines start on both sides of its centre and
    the two sides cover the same band of it; a centred heading or a stray
    indent does not qualify, so single-column pages are left in reading order.
    The split itself is at the second column's own left edge, so a fragment
    shown at the right-hand end of the first column stays with it."""
    edge = column_edge(lines, mid)
    if edge is None:
        return lines
    left  = [l for l in lines if l[1] < edge]
    right = [l for l in lines if l[1] >= edge]
    def band(rows): return min(r[0] for r in rows), max(r[0] for r in rows)
    l0, l1 = band(left); r0, r1 = band(right)
    overlap = min(l1, r1) - max(l0, r0)
    if overlap <= 0 or overlap < 0.4 * min(l1 - l0, r1 - r0):
        return lines
    return left + right


def join_runs(lines, edge=None, tol=0.2):
    """One printed line per output line.

    A justified line is often shown in several runs, so its closing danda or
    verse number arrives as a run of its own at the same height: "... वीरः
    प्रतिज्ञामनुपालयन्" then "।".  Runs at one height, in one column, are one
    printed line, and are joined left to right in the order the print sets
    them.  A join never crosses `edge`, the second column's left edge, because
    the two columns of a page share every height -- and that holds even on a
    page whose columns were not split, where the lines are still interleaved."""
    def crosses(a, b):          # the two columns of a page share every height
        return edge is not None and (a[1] < edge) != (b[1] < edge)
    out = []
    for row in lines:
        if out and abs(out[-1][0] - row[0]) <= tol and not crosses(out[-1], row):
            a = list(out[-1])
            a[2] += row[2]; a[3] = max(a[3], row[3])
            out[-1] = tuple(a)
        else:
            out.append(row)
    return out


def stray(c2u, basefont, name, size, verse):
    """A letter at exactly the verse size, but in the regular cut."""
    return verse is not None and c2u.family(basefont) == "chanakya" \
        and style(basefont) == "reg" and abs(size - verse) < 0.5 \
        and name not in ("space", "asterisk")


def verse_glyphs(c2u, runs, mode, verse, comm):
    """The wanted glyphs of each run, with the letters typed in the wrong weight.

    A letter of the verse is now and then not bold (the रु of one रुधिर and the
    श्र of one श्रुत्वा in the Yuddha-kāṇḍa).  On a line that has wanted glyphs it
    is part of the text; the Hindi is never set at the verse size on such a line.
    Nine places in ten books."""
    want = [[wanted_glyph(c2u, f, z, mode, verse, comm) for f, g, z in run]
            for x, y, run in runs]
    if mode == "mulam":
        rows = [y for (x, y, run), w in zip(runs, want)
                if any(k and g != "space" for k, (f, g, z) in zip(w, run))]
        for (x, y, run), w in zip(runs, want):
            st = [stray(c2u, f, g, z, verse) for f, g, z in run]
            if any(st) and any(abs(y - r) < 1.5 for r in rows):
                w[:] = [a or b for a, b in zip(w, st)]
    return [[t for t, k in zip(run, w) if k] for (x, y, run), w in zip(runs, want)]


def page_lines(c2u, pg, mode="mulam", verse=None, comm=None):
    """Devanagari lines of one page as [(y, x, text, size)], in reading order.

    The size is the largest the line carries: it says whether the line is a
    plate caption or a display heading rather than text (see display_page)."""
    wanted = []
    runs = placed_runs(c2u, pg)
    for i, keep in enumerate(verse_glyphs(c2u, runs, mode, verse, comm)):
        if not keep:
            continue
        x, y, run = runs[i]
        text = c2u.decode_run([(f, g) for f, g, z in keep])
        if text.strip():
            size = max(z for f, g, z in keep)
            wanted.append((round(y, 1), round(x, 1), text, size, i))
    seen = set(); uniq = []                      # collapse fake-bold overprints
    for y, x, t, z, i in wanted:
        if (y, x, t) in seen: continue
        seen.add((y, x, t)); uniq.append((y, x, t, z, i))
    uniq.sort(key=lambda r: (-r[0], r[1]))
    mid = (float(pg.mediabox.left) + float(pg.mediabox.right)) / 2
    body, foot = footer(uniq, mid)               # the colophon under both columns
    edge = column_edge(body, mid)
    rows = join_runs(columns(body, mid), edge) + join_runs(foot, edge)
    return [(y, x, t, z) for y, x, t, z, i in rows]


def plate_image(pg):
    """Does this page carry a full-page illustration?

    The plates are a single large image XObject (1639x2270 pixels on a 444x672
    page); a rule or an ornament is small, and a page of text carries none."""
    try:
        xo = pg["/Resources"].get("/XObject")
        xo = xo.get_object() if xo is not None else {}
    except Exception:
        return False
    for v in (xo or {}).values():
        try:
            o = v.get_object()
            if o.get("/Subtype") == "/Image" and int(o.get("/Width", 0)) >= 500 \
               and int(o.get("/Height", 0)) >= 500:
                return True
        except Exception:
            pass
    return False


def plate_page(lines, verse, image):
    """A plate: a full-page illustration with its caption, and no text.

    The books print the plates with a caption under them ("ध्यानमग्न
    श्रीसीताजी", bold at 16pt in a book whose verse is 14pt), which weight and
    size alone keep.  Two things have to hold, because neither is enough: the
    page carries the illustration, and every line on it is set LARGER than the
    verse, which a page of text never is -- Stotraratnavali sets whole stotras
    at 19pt against a modal 17, and an illustration printed beside text leaves
    the verse at the verse size."""
    return bool(lines) and image and verse is not None \
           and all(z > verse + 0.5 for y, x, t, z in lines)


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
NUMBER_ONLY = re.compile("^(?=[^" + DIGITS + "]*[" + DIGITS + "]|.?.?$)"
                         "[" + DIGITS + "।॥\u0970 ]+$")


def fold_numbers(body):
    """A line that holds nothing but a number belongs to the line before it.

    Two things in the print arrive on a line of their own: a verse number that
    did not fit at the end of a long prose line ("॥३५॥" under a paragraph of
    the Bhagavata's gadya), and a superscript footnote marker, which carries a
    baseline of its own between two lines of verse.  Both read as the end of
    the line above, so that is where they go; a page that opens with one has no
    line above and keeps it as it stands."""
    out = []
    for t in body:
        if out and NUMBER_ONLY.match(t.strip()):
            out[-1] = out[-1].rstrip() + t.strip()
        else:
            out.append(t)
    return out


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
    ap.add_argument("--keep-plates", action="store_true",
                    help="keep the plates: a full-page illustration and "
                         "the caption under it")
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
        for y, x, t, z in lines:
            if y < top - 1.0: break
            k = (round(y), round(x), t.strip())   # a head recurs at one position
            head_count[k] = head_count.get(k, 0) + 1
    heads = {k[2] for k, c in head_count.items() if c >= 3}
    if mode != "any":          # the size filter already drops the running head
        heads = set()          # (13pt against a 16pt verse); learning one here
                               # would eat a real heading or speaker tag that
                               # happens to open a page

    kept = dropped = 0; front_dropped = 0; plate_dropped = 0
    for pi, lines in tops.items():
        if want and pi not in want: continue
        if pi in front:
            front_dropped += len(lines); continue
        if not a.keep_plates and plate_page(lines, verse, plate_image(pages[pi - 1])):
            plate_dropped += len(lines); continue
        body = []
        for y, x, t, z in lines:
            if not a.keep_heads and is_furniture(t, y, lines[0][0], heads):
                dropped += 1; continue
            body.append(t); kept += 1
        body = fold_numbers(body)
        if not body: continue
        if a.page_marks: print(f"\n=== page {pi} ===")
        for t in body: print(t)
    if a.report:
        print(f"\n--- {len(tops)} pages, {kept} lines kept, "
              f"{dropped} head/page-number, {front_dropped} front-matter and "
              f"{plate_dropped} plate-caption lines dropped; "
              f"mulam {verse}pt, commentary {comm}pt", file=sys.stderr)
        if heads: print(f"    running head(s): {sorted(heads)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
