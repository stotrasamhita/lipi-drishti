"""Auto-resolve the mechanical suspects: decisions with "by": "auto", which the editor can undo.

Only where the evidence is unambiguous:
- punct: ASCII strokes read for dandas. `|` → ।, `||` and `।।` → ॥ always on a Devanagari page; `1`, `11`,
  `l`, `I` only between Devanagari words (or at a line's end) and with a tall box, like a danda.
- page numbers: a line of digits only, in the top or bottom band of the page, whose value is the PDF page
  minus the book's page offset (the offset most page-number lines agree on). The printed page numbers
  found this way are written to pages.json.
- running heads and feet: a line in the top (or bottom) band whose text, with digits, spaces and
  punctuation removed, recurs in that band on 3+ pages, or is within two character edits of such a
  line (an OCR-garbled head: त्रतरत्नाकरः for व्रतरत्नाकरः). Printers' signature marks at the foot
  (Vratha - 2, Vratha - 3, ...) come under the same rule.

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
DANDA_ASPECT = 1.2    # height/width of a danda-like box (a real 1 or 11 in this size is rarer)


def _line_words(page, line):
    a, b = line["w"]
    return list(range(a, b + 1))


def _line_text(page, line):
    return " ".join(page["words"][k]["t"] for k in _line_words(page, line))


def _number(text):
    s = re.sub(r"[\s.\-–—()\[\]:*'\"]", "", text).translate(DIGITS)
    return int(s) if s.isdigit() and len(s) <= 4 else None


def _band(line):
    if not line.get("box"):
        return None
    if line["box"][3] <= TOP_BAND:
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


def page_offset(pages):
    """The printed-page offset most edge-band number lines agree on, and how many agree."""
    votes = Counter()
    for p in pages:
        for line in p["lines"]:
            if _band(line):
                v = _number(_line_text(p, line))
                if v is not None:
                    votes[p["n"] - v] += 1
    if not votes:
        return None, 0
    off, n = votes.most_common(1)[0]
    return off, n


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
    off, agree = page_offset(pages)
    printed = {}
    seen = {"top": defaultdict(set), "bottom": defaultdict(set)}
    for p in pages:
        for line in p["lines"]:
            band = _band(line)
            if band:
                key = _head_key(_line_text(p, line))
                if len(key) >= 4:
                    seen[band][key].add(p["n"])
    frequent = {band: {k: v for k, v in d.items() if len(v) >= min_repeat} for band, d in seen.items()}
    found = []
    for p in pages:
        for line in p["lines"]:
            band = _band(line)
            if not band:
                continue
            text = _line_text(p, line)
            v = _number(text)
            idx = _line_words(p, line)
            if v is not None and off is not None and agree >= 3 and p["n"] - v == off:
                printed[p["n"]] = v
                found.append((p, idx, f"layout: page number {v} ({band} of the page; PDF page − {off})", "layout: page number"))
                continue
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
