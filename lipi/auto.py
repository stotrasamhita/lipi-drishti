"""Auto-resolve the mechanical suspects: decisions with "by": "auto", which the editor can undo.

Only where the evidence is unambiguous:
- punct: ASCII strokes read for dandas. `|` → ।, `||` and `।।` → ॥ always on a Devanagari page; `1`, `11`,
  `l`, `I` only between Devanagari words (or at a line's end) and with a tall box, like a danda.
- page numbers: a line of digits only, in the top or bottom band of the page, whose value is the PDF page
  minus the page offset there: one that 3+ number lines agree on within a few pages (missing or repeated
  leaves shift it inside a book), else the offset most lines of the book agree on. The printed page
  numbers found this way are written to pages.json.
- running heads and feet: a line in the top (or bottom) band whose text, with digits, spaces and
  punctuation removed, recurs in that band on 3+ pages, or is within two character edits of such a
  line (an OCR-garbled head: त्रतरत्नाकरः for व्रतरत्नाकरः). Printers' signature marks at the foot
  (Vratha - 2, Vratha - 3, ...) come under the same rule.
  So does a section name set off by a bracket in the head ([ सौंदर्यलहरी, देवीसूक्तम् ]), if 3+ pages have one.
- the top band is 7.5% of the page, or deeper where the book's own page numbers sit lower (top_band). In a scan
  with a wide margin above the print, it is measured from where the print begins (head_start).

An undone auto decision is listed in decisions.json `auto_declined` and never re-applied.
Every rule is in docs/SUSPECTS.md.
"""

import re
from collections import Counter, defaultdict

from .apply import _index
from .book import now
from .suspects import DEVA, page_is_deva, span_text

DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
TOP_BAND = 0.075      # a line ending above this (fraction of page height) is in the head band
BOTTOM_BAND = 0.93    # a line starting below this is in the foot band
TOP_SEARCH = 0.15     # a book's head band is never taken to reach below this
BAND_MARGIN = 0.005   # added below the lowest usual page number
NEAR = 8              # pages either side whose number lines vouch for an offset
AGREE = 3             # number lines that must agree on an offset
DANDA_ASPECT = 1.2    # height/width of a danda-like box (a real 1 or 11 in this size is rarer)


def _line_words(page, line):
    a, b = line["w"]
    return list(range(a, b + 1))


def _line_text(page, line):
    return " ".join(page["words"][k]["t"] for k in _line_words(page, line))


def _number(text):
    s = re.sub(r"[\s.\-–—()\[\]:*'\"]", "", text).translate(DIGITS)
    return int(s) if s.isdigit() and len(s) <= 4 else None


def _band(line, top=TOP_BAND):
    if not line.get("box"):
        return None
    if line["box"][3] <= top:
        return "top"
    if line["box"][1] >= BOTTOM_BAND:
        return "bottom"
    return None


def _aspect(page, w):
    x0, y0, x1, y1 = w["box"] or (0, 0, 1, 1)
    W, H = page.get("width") or 1, page.get("height") or 1
    return ((y1 - y0) * H) / max(1e-9, (x1 - x0) * W)


def punct_rules(page):
    """Yield (word index, new text, rule) for danda-like tokens."""
    if not page_is_deva(page):
        return
    ws = page["words"]
    for i, w in enumerate(ws):
        t = w["t"]
        if t == "|":
            yield i, "।", "punct: | → ।"
        elif t in ("||", "।।"):
            yield i, "॥", f"punct: {t} → ॥"
        elif t in ("1", "l", "I", "11", "ll", "II"):
            prev_ok = i == 0 or ws[i - 1]["brk"].endswith("\n") or bool(DEVA.search(ws[i - 1]["t"]))
            next_ok = w["brk"].endswith("\n") or i + 1 == len(ws) or bool(DEVA.search(ws[i + 1]["t"]))
            latin_near = any(re.search(r"[0-9A-Za-z]", ws[j]["t"]) for j in (i - 1, i + 1) if 0 <= j < len(ws))
            alone_on_line = (i == 0 or ws[i - 1]["brk"].endswith("\n")) and (w["brk"].endswith("\n") or i + 1 == len(ws))
            if prev_ok and next_ok and not latin_near and not alone_on_line and w.get("box") and _aspect(page, w) >= DANDA_ASPECT:
                new = "।" if len(t) == 1 else "॥"
                yield i, new, f"punct: {t} → {new} (between Devanagari words, danda-shaped box)"


def _number_lines(pages, top):
    """[(PDF page, offset, line)] for the digits-only lines in the edge bands."""
    out = []
    for p in pages:
        for line in p["lines"]:
            if _band(line, top):
                v = _number(_line_text(p, line))
                if v is not None:
                    out.append((p["n"], p["n"] - v, line))
    return out


def _local_offsets(numbers):
    """{offset: sorted PDF pages} -> function(n, off): do AGREE number pages near n have this offset?"""
    at = defaultdict(set)
    for n, off, _line in numbers:
        at[off].add(n)

    def supported(n, off):
        return sum(1 for m in at.get(off, ()) if abs(m - n) <= NEAR) >= AGREE

    return supported


def head_start(pages):
    """Where the print usually begins, if the scan has a margin so wide that the heads lie below TOP_SEARCH; else 0."""
    tops = sorted(min(line["box"][1] for line in p["lines"] if line.get("box")) for p in pages
                  if any(line.get("box") for line in p["lines"]))
    return tops[len(tops) // 2] if tops and tops[len(tops) // 2] > TOP_SEARCH else 0


def top_band(pages):
    """Depth of the head band: TOP_BAND, or deeper if this book's page numbers sit lower.

    Measured on number lines whose offset the pages around confirm, so a verse number alone on a
    line does not count. The deepest 2% are left out (skewed scans)."""
    start = head_start(pages)
    search, least, margin = (start + 0.05, start + 0.025, 2 * BAND_MARGIN) if start else (TOP_SEARCH, TOP_BAND, BAND_MARGIN)
    numbers = [x for x in _number_lines(pages, search) if x[2]["box"][3] <= search]
    supported = _local_offsets(numbers)
    ends = sorted(line["box"][3] for n, off, line in numbers if supported(n, off))
    if len(ends) < 10:
        return least
    return min(search, max(least, ends[int(0.98 * (len(ends) - 1))] + margin))


def page_offset(pages, top=TOP_BAND):
    """The printed-page offset most edge-band number lines agree on, and how many agree."""
    votes = Counter(off for _n, off, _line in _number_lines(pages, top))
    if not votes:
        return None, 0
    return votes.most_common(1)[0]


def offset_runs(printed):
    """{PDF page: printed page} -> [[first PDF page, last PDF page, offset], ...]."""
    runs = []
    for n in sorted(printed):
        off = n - printed[n]
        if runs and runs[-1][2] == off:
            runs[-1][1] = n
        else:
            runs.append([n, n, off])
    return runs


BRACKET = re.compile(r"^\s*\[|\]\s*$|\s[\[\]]\s")


def _bracketed(text):
    """A section name set off by a bracket, as in a running head; never a line of verse (dandas)."""
    return bool(BRACKET.search(text)) and not re.search("[।॥|]", text)


CLOSED_HEAD = re.compile(r"^\s*[\d०-९][^।॥|\[\]]*\][^।॥|\[\]]*[।॥|]?\s*$")


def _closed_head(text):
    """`२२१ एकविंशोऽध्यायः ] पद्मपुराणम् ।`: a number, the chapter closed by a bracket, the book. Its danda is no verse's."""
    return bool(CLOSED_HEAD.match(text))


def _head_key(text):
    return re.sub(r"[\s\d\u0966-\u096F.,:;'\"()\[\]|।॥\-–—]", "", text)


def _close(a, b, k=2):
    """Levenshtein distance(a, b) <= k (small k, short strings)."""
    if abs(len(a) - len(b)) > k:
        return False
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        if min(cur) > k:
            return False
        prev = cur
    return prev[-1] <= k


def layout_rules(pages, min_repeat=3):
    """Yield (page, [word indices], rule, group) for page-number and running-head lines; also the page map."""
    top = top_band(pages)
    off, agree = page_offset(pages, top)
    numbers = _number_lines(pages, top)
    supported = _local_offsets(numbers)
    offsets = {o for _n, o, _line in numbers}
    # a page has one number: of several that fit, the one most pages around agree with
    strength = lambda n, o: len({m for m, x, _line in numbers if x == o and abs(m - n) <= NEAR})
    best = {}
    for n, o, _line in numbers:
        if n not in best or strength(n, o) > strength(n, best[n]):
            best[n] = o

    def fits(n, v):
        if best.get(n) != n - v:
            return False
        if supported(n, n - v):
            return True
        # no local support: the book's main offset, unless the pages around have another
        # (agreed by 1 page in 20 at least: a few verse numbers alone on the last line can agree by chance)
        return n - v == off and agree >= max(AGREE, len(pages) / 20) and not any(supported(n, o) for o in offsets)

    printed = {}
    bracketed = set()
    seen = {"top": defaultdict(set), "bottom": defaultdict(set)}
    for p in pages:
        for line in p["lines"]:
            band = _band(line, top)
            if band:
                text = _line_text(p, line)
                if band == "top" and (_bracketed(text) or _closed_head(text)):
                    bracketed.add(p["n"])
                key = _head_key(text)
                if len(key) >= 4:
                    seen[band][key].add(p["n"])
    frequent = {band: {k: v for k, v in d.items() if len(v) >= min_repeat} for band, d in seen.items()}
    found = []
    for p in pages:
        for line in p["lines"]:
            band = _band(line, top)
            if not band:
                continue
            text = _line_text(p, line)
            v = _number(text)
            idx = _line_words(p, line)
            if v is not None and fits(p["n"], v):
                printed[p["n"]] = v
                found.append((p, idx, f"layout: page number {v} ({band} of the page; PDF page − {p['n'] - v})", "layout: page number"))
                continue
            if band == "top" and line["box"][3] > TOP_BAND and re.search("[।॥|]", text) and not _closed_head(text):
                continue  # in a deepened band a danda means verse, or a section's title page
            key = _head_key(text)
            if len(key) < 4:
                continue
            what = "running head" if band == "top" else "running foot / signature mark"
            if key in frequent[band]:
                found.append((p, idx, f"layout: {what} ({band} of the page, on {len(frequent[band][key])} pages)", f"layout: {what}"))
            elif len(key) >= 6:
                near = [k for k in frequent[band] if _close(key, k)]
                if near:
                    found.append((p, idx, f"layout: {what}, OCR-garbled ({band} of the page; like {near[0]})", f"layout: {what}"))
                    continue
            if band == "top" and len(bracketed) >= min_repeat and (_bracketed(text) or _closed_head(text)):
                found.append((p, idx, f"layout: {what}, bracketed ({band} of the page)", f"layout: {what}"))
    return found, printed, off


def resolve(ocr, decisions):
    """Add auto decisions to `decisions` in place. Returns ({rule: count}, printed page map, offset)."""
    declined = set(decisions.get("auto_declined", []))
    items = decisions.setdefault("items", {})
    covered = set()
    for k, d in items.items():
        covered.update(d.get("words") or [k])
    added = Counter()
    stamp = now()

    def add(page, idx, new, rule, group):
        ids = [page["words"][k]["id"] for k in idx]
        if ids[0] in declined or any(i in covered for i in ids):
            return
        items[ids[0]] = {"words": ids, "old": span_text(page, idx), "new": new, "status": "fix",
                         "by": "auto", "rule": rule, "at": stamp}
        covered.update(ids)
        added[group] += 1

    pages = [p for p in ocr["pages"] if p["words"]]
    found, printed, off = layout_rules(pages)
    for p, idx, rule, group in found:
        add(p, idx, "", rule, group)
    for p in pages:
        for i, new, rule in punct_rules(p):
            add(p, [i], new, rule, rule.split(" (")[0])
    return dict(added), printed, off
