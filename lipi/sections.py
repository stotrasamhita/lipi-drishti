"""Sections: named stretches of one book (a stotra, a chapter), to review and extract on their own.

BOOK/sections.json (docs/FORMATS.md):
  {"schema": "lipi-drishti/sections@1", "book": ID,
   "skip": [130, 131],                       PDF pages in no section (a leaf scanned twice)
   "sections": [{"id": "410", "title": "...", "from": "p425.w25", "to": "p438.w5", "note": "..."}]}

`from` and `to` are word ids, both included, so a section can begin or end inside a page. Nothing
else is stored per section: flags and decisions stay the book's, and a section only selects them.
The file is the editor's: `lipi sections` drafts it once from the printed headings, never over it.
"""

import re
from collections import Counter

from .apply import _index, check, page_clean_text

SECTIONS_SCHEMA = "lipi-drishti/sections@1"
DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
HEADING = re.compile(r"^[^\w०-९]*([०-९](?:\s?[०-९]){0,3})\s*[.,]\s*([^\d०-९।॥|]{4,70}?)[\s.।॥|]*$")


# ---------------------------------------------------------------- draft from the printed headings

def repeated_pages(pages, near=4, same=0.8):
    """PDF pages that repeat one just before them (a leaf scanned twice)."""
    words = {p["n"]: {w["t"] for w in p["words"]} for p in pages}
    out = []
    for p in pages:
        b = words[p["n"]]
        if len(b) > 20 and any(len(words.get(m, ())) > 20 and len(b & words[m]) >= same * min(len(b), len(words[m]))
                               for m in range(p["n"] - near, p["n"])):
            out.append(p["n"])
    return out


def _increasing(nums):
    """Indices of the longest strictly increasing subsequence."""
    best, prev = [], []
    for i, v in enumerate(nums):
        j = max((j for j in range(i) if nums[j] < v), key=lambda j: best[j], default=None)
        prev.append(j)
        best.append(1 + (best[j] if j is not None else 0))
    i = max(range(len(best)), key=best.__getitem__, default=None)
    out = []
    while i is not None:
        out.append(i)
        i = prev[i]
    return out[::-1]


def draft(ocr):
    """Sections from numbered headings (`४१०. आदित्यहृदयम् ।`), whose numbers must run upwards. A number that
    breaks the run by one digit is taken as misread, and noted."""
    from .auto import _line_text, top_band

    pages = [p for p in ocr["pages"] if p["words"]]
    band = top_band(pages)
    skip = repeated_pages(pages)
    cand = []
    for p in pages:
        if p["n"] in skip:
            continue
        for line in p["lines"]:
            if line.get("box") and line["box"][3] <= band:
                continue
            m = HEADING.match(_line_text(p, line))
            if m:
                cand.append((int(re.sub(r"\s", "", m[1]).translate(DIGITS)), re.sub(r"\s+", " ", m[2]).strip(), p["n"], line["w"][0]))
    run = set(_increasing([c[0] for c in cand]))
    found, last = [], None
    for i, (num, title, n, k) in enumerate(cand):
        note = None
        if i not in run:
            after = next((cand[j][0] for j in range(i + 1, len(cand)) if j in run), None)
            if last is None or after is None:
                continue
            fits = [v for v in range(last + 1, after) if len(str(v)) == len(str(num)) and sum(a != b for a, b in zip(str(v), str(num))) == 1]
            if not fits:
                continue
            note = f"number read as {num}; {fits[0]} by its place" + (f" (or {', '.join(map(str, fits[1:]))})" if fits[1:] else "")
            num = fits[0]
        last = num
        found.append({"id": str(num), "title": title, "from": f"p{n}.w{k + 1}", **({"note": note} if note else {})})
    order = [w["id"] for p in pages if p["n"] not in skip for w in p["words"]]
    at = {w: i for i, w in enumerate(order)}
    for s, nxt in zip(found, found[1:] + [None]):
        s["to"] = order[at[nxt["from"]] - 1] if nxt else order[-1]
    return {"schema": SECTIONS_SCHEMA, "book": ocr.get("book"), "skip": skip, "sections": found}


# ---------------------------------------------------------------- edits made on the site (review/sections.html)

SHARED_SUFFIX = "~sections"  # they are rows of the shared store under this book id, apart from decisions


def merge(doc, rows, ocr):
    """The draft with the site's edits laid over it (same rules as review/lipi-sections.js)."""
    by = {str(s["id"]): s for s in (doc or {}).get("sections", [])}
    skip = (doc or {}).get("skip", [])
    for r in rows:
        if r.get("deleted"):
            continue
        if r["key"] == "@skip":
            skip = r["doc"].get("pages", [])
        elif r["doc"].get("removed"):
            by.pop(r["key"], None)
        else:
            by[r["key"]] = {"id": r["key"], **{k: r["doc"][k] for k in ("title", "from", "to", "note") if r["doc"].get(k)}}
    idx = _index(ocr)
    at = lambda s: (idx[s["from"]][0]["n"], idx[s["from"]][1]) if s.get("from") in idx else (10**9, 0)
    return {"schema": SECTIONS_SCHEMA, "book": ocr.get("book"), "skip": list(skip), "sections": sorted(by.values(), key=at)}


# ---------------------------------------------------------------- use

def ranges(ocr, doc):
    """({id: (start, end)} with (page, word index) ends included, [problems])."""
    idx = _index(ocr)
    out, problems = {}, []
    last = None
    for s in doc["sections"]:
        sid = str(s["id"])
        ends = [idx.get(s.get(k)) for k in ("from", "to")]
        if sid in out:
            problems.append(f"{sid}: two sections with this id")
        elif None in ends:
            problems.append(f"{sid}: no such word: {s.get('from')} or {s.get('to')}")
        else:
            a, b = [(p["n"], k) for p, k in ends]
            if a > b:
                problems.append(f"{sid}: ends before it starts")
                continue
            if last and a <= last[1]:
                problems.append(f"{sid}: overlaps {last[0]}")
            out[sid] = (a, b)
            last = (sid, b)
    return out, problems


def section_of(rng, skip, pos):
    if pos[0] in skip:
        return None
    return next((sid for sid, (a, b) in rng.items() if a <= pos <= b), None)


def counts(ocr, doc, item_docs, decisions):
    """{section id, or None for outside: [flagged places, still to decide]}, counted as the review page does."""
    idx = _index(ocr)
    rng, _ = ranges(ocr, doc)
    skip = set(doc.get("skip") or [])
    cover = {w: k for k, d in decisions["items"].items() for w in d.get("words") or [k]}
    total, left = Counter(), Counter()
    for words in {tuple(it["words"]) for d in item_docs for it in d["items"]}:
        if words[0] not in idx:
            continue
        p, k = idx[words[0]]
        sid = section_of(rng, skip, (p["n"], k))
        total[sid] += 1
        if words[0] not in cover or any(cover.get(w) != cover[words[0]] for w in words):
            left[sid] += 1
    return {sid: [total[sid], left[sid]] for sid in [*rng, None]}


def section_text(ocr, decisions, doc, sid, markers=True, digits=4, doubt_mark=" [?]"):
    """Clean text of one section. Returns (text, problems)."""
    from .normalize import old_format_page

    rng, problems = ranges(ocr, doc)
    if sid not in rng:
        raise KeyError(sid)
    a, b = rng[sid]
    valid, bad = check(ocr, decisions)
    problems = [p for p in problems if p.startswith(sid + ":")]
    skip = set(doc.get("skip") or [])
    parts = []
    for p in ocr["pages"]:
        if not a[0] <= p["n"] <= b[0] or p["n"] in skip:
            continue
        lo = a[1] if p["n"] == a[0] else 0
        hi = b[1] + 1 if p["n"] == b[0] else len(p["words"])
        ids = [w["id"] for w in p["words"]]
        inside = set(ids[lo:hi])
        for key, d in valid.items():
            n = sum(w in inside for w in d["words"])
            if 0 < n < len(d["words"]) and d["status"] != "keep":
                problems.append(f"{key}: a decision runs across the edge of the section; applied whole or not at all")
                if d["words"][0] in inside:
                    hi = max(hi, ids.index(d["words"][-1]) + 1)
                else:
                    lo = max(lo, ids.index(d["words"][-1]) + 1)
        t = page_clean_text({**p, "words": p["words"][lo:hi]}, valid, doubt_mark).rstrip("\n")
        if markers:
            parts.append(old_format_page(p["n"], t, digits))
        elif t:
            parts.append(t + "\n")
    problems += [f"{k}: {m}" for k, m in bad if k in {w["id"] for q in ocr["pages"] if a[0] <= q["n"] <= b[0] for w in q["words"]}]
    return "".join(parts), problems
