"""Add proposals from a proofreading pass (e.g. Claude reading the page images) to suggestions/NAME.json.

Input: a TSV, one proposal per line (# comments allowed):
    first_word_id  last_word_id  new_text  kind  reason
  - first/last word ids on one page (last may be "-" for a single word), e.g. p150.w64  p150.w65
  - new_text: the reading of the print for that span ("\\n" for a line break; "=" means "the OCR matches
    the print": a confirmation, kind ok)
  - kind: fix (the print clearly differs), doubt (print unclear or itself faulty), ok (checked, OCR right)
  - reason: one line for the reviewer
Proposals only: nothing here touches decisions.json.
"""

from collections import Counter

from . import SUSPECTS_SCHEMA
from .book import now, read_json, write_json

KIND_SCORE = {"fix": 6.0, "doubt": 3.0, "ok": 0.5}


def load_tsv(path):
    rows = []
    for ln, line in enumerate(open(path, encoding="utf-8"), 1):
        line = line.rstrip("\n")
        if not line.strip() or line.startswith("#"):
            continue
        cols = line.split("\t")
        if len(cols) < 5:
            raise ValueError(f"{path}:{ln}: need 5 tab-separated columns")
        first, last, new, kind, reason = cols[:5]
        if kind not in KIND_SCORE:
            raise ValueError(f"{path}:{ln}: kind must be fix, doubt or ok")
        rows.append((first, None if last in ("", "-") else last, new.replace("\\n", "\n"), kind, reason))
    return rows


def add(book, name, rows, source="claude", whole_pages=True):
    ocr = read_json(book.ocr_path)
    where = {}
    for p in ocr["pages"]:
        for k, w in enumerate(p["words"]):
            where[w["id"]] = (p, k)
    path = book.suggestions_dir / f"{name}.json"
    doc = read_json(path) if path.exists() else {"schema": SUSPECTS_SCHEMA, "book": ocr.get("book"), "source": source, "items": []}
    items = {tuple(it["words"]): it for it in doc["items"]}
    problems = []
    for first, last, new, kind, reason in rows:
        if first not in where or (last and last not in where):
            problems.append(f"{first}: unknown word id")
            continue
        p, a = where[first]
        b = where[last][1] if last else a
        if last and where[last][0] is not p or b < a:
            problems.append(f"{first}..{last}: not a span on one page")
            continue
        ws = p["words"][a:b + 1]
        text = "".join(w["t"] + w["brk"] for w in ws[:-1]) + ws[-1]["t"]
        if new == "=":
            new = text
        it = {
            "id": ws[0]["id"] if len(ws) == 1 else f"{ws[0]['id']}-{ws[-1]['id'].rsplit('.w', 1)[1]}",
            "page": p["n"], "words": [w["id"] for w in ws], "text": text,
            "kinds": [source] + ([] if kind == "fix" else [f"{source}-{kind}"]),
            "score": KIND_SCORE[kind],
            "reasons": [f"{source}, reading the print: {reason}"],
            "suggest": [new] if new != text or kind == "doubt" else [],
        }
        items[tuple(it["words"])] = it
    doc["items"] = sorted(items.values(), key=lambda it: (it["page"], int(it["words"][0].rsplit(".w", 1)[1])))
    doc["counts"] = dict(Counter(k for it in doc["items"] for k in it["kinds"]))
    doc["pages_read"] = sorted(set(doc.get("pages_read", [])) | {where[r[0]][0]["n"] for r in rows if whole_pages and r[0] in where})
    write_json(path, doc)
    return path, doc, problems


def accept(doc, decisions):
    """Turn a pass's certain verdicts into decisions, in place: fix -> its reading, ok -> keep. Doubts stay for the editor,
    and nothing decided (or un-resolved) already is touched. Returns {status: count}. Only on the editor's word."""
    source, stamp, added = doc["source"], now(), Counter()
    covered = {w for k, d in decisions["items"].items() for w in d.get("words") or [k]} | set(decisions.get("auto_declined", []))
    for it in doc["items"]:
        ok = f"{source}-ok" in it["kinds"]
        if f"{source}-doubt" in it["kinds"] or covered & set(it["words"]) or not (ok or it["suggest"]):
            continue
        d = {"words": it["words"], "old": it["text"], "status": "keep" if ok else "fix", "by": source, "rule": f"{source}: read against the print", "at": stamp}
        if not ok:
            d["new"] = it["suggest"][0]
        decisions["items"][it["words"][0]] = d
        covered.update(it["words"])
        added[d["status"]] += 1
    return dict(added)
