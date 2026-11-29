"""Clean text = the frozen words + the editor's decisions.

decisions.json:
  {"schema": "lipi-drishti/decisions@1", "book": ID, "pdf_sha256": ...,
   "items": {FIRST_WORD_ID: {"words": [ids...], "old": TEXT, "new": TEXT,
                             "status": "fix" | "keep" | "doubt", "src": [...], "at": ISO}}}

A span is consecutive words on one page. `old` is the span's OCR text (words joined by
their breaks, without the last break) and must still match, else the decision is stale.
`fix` replaces the span by `new` (an empty `new` deletes the span and its last break);
`doubt` writes `new` if given (a tentative reading), else the OCR text, followed by the doubt mark
(" [?]", as in the Smriti-kaustubha edition); `keep` changes nothing.
review/lipi-core.js implements the same rules for the browser; tests check they agree.
"""

from . import DECISIONS_SCHEMA


def empty_decisions(ocr):
    return {
        "schema": DECISIONS_SCHEMA,
        "book": ocr.get("book"),
        "pdf_sha256": (ocr.get("pdf") or {}).get("sha256"),
        "items": {},
    }


def _index(ocr):
    idx = {}
    for p in ocr["pages"]:
        for k, w in enumerate(p["words"]):
            idx[w["id"]] = (p, k)
    return idx


def check(ocr, decisions):
    """Return (valid {first id: item}, problems [(id, message)])."""
    idx = _index(ocr)
    valid, problems = {}, []
    covered = {}
    for key, d in sorted(decisions.get("items", {}).items(), key=lambda kv: _order(idx, kv[0])):
        ids = d.get("words") or [key]
        if ids[0] != key:
            problems.append((key, "key is not the span's first word"))
            continue
        if any(i not in idx for i in ids):
            problems.append((key, "unknown word id"))
            continue
        page, k0 = idx[ids[0]]
        ks = [idx[i][1] for i in ids]
        if any(idx[i][0] is not page for i in ids) or ks != list(range(k0, k0 + len(ids))):
            problems.append((key, "span is not consecutive words on one page"))
            continue
        old = "".join(page["words"][k]["t"] + page["words"][k]["brk"] for k in ks[:-1]) + page["words"][ks[-1]]["t"]
        if d.get("old") is not None and d["old"] != old:
            problems.append((key, f"stale: decision was made on {d['old']!r}, OCR has {old!r}"))
            continue
        status = d.get("status")
        if status not in ("fix", "keep", "doubt"):
            problems.append((key, f"unknown status {status!r}"))
            continue
        if status == "fix" and d.get("new") is None:
            problems.append((key, "fix without new text"))
            continue
        clash = [covered[i] for i in ids if i in covered]
        if clash:
            problems.append((key, f"overlaps the decision at {clash[0]}"))
            continue
        for i in ids:
            covered[i] = key
        valid[key] = d
    return valid, problems


def _order(idx, wid):
    if wid in idx:
        p, k = idx[wid]
        return (p["n"], k)
    return (10**9, 0)


def page_clean_text(page, valid, doubt_mark=" [?]"):
    ws = page["words"]
    out = []
    k = 0
    while k < len(ws):
        w = ws[k]
        d = valid.get(w["id"])
        if d and d["status"] in ("fix", "doubt"):
            n = len(d["words"])
            last = ws[k + n - 1]
            if d["status"] == "fix":
                if d["new"] != "":
                    out.append(d["new"] + last["brk"])
            elif d.get("new") is not None:
                out.append(d["new"] + doubt_mark + last["brk"])
            else:
                out.append("".join(x["t"] + x["brk"] for x in ws[k:k + n - 1]) + last["t"] + doubt_mark + last["brk"])
            k += n
            continue
        out.append(w["t"] + w["brk"])
        k += 1
    return "".join(out)


def clean_text(ocr, decisions, markers=True, digits=4, doubt_mark=" [?]"):
    from .normalize import old_format_page

    valid, problems = check(ocr, decisions)
    parts = []
    for p in ocr["pages"]:
        t = page_clean_text(p, valid, doubt_mark)
        if markers:
            parts.append(old_format_page(p["n"], t, digits))
        else:
            parts.append(t + "\n" if t else "")
    return "".join(parts), valid, problems


def corrections_tsv(ocr, valid):
    idx = _index(ocr)
    rows = ["page\tline\twords\tstatus\told\tnew\tsource"]
    for key, d in sorted(valid.items(), key=lambda kv: _order(idx, kv[0])):
        if d["status"] == "keep":
            continue
        page, k = idx[key]
        line = page["words"][k].get("line", 0) + 1
        esc = lambda s: (s or "").replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t")
        rows.append("\t".join([
            str(page["n"]), str(line), ",".join(d["words"]), d["status"],
            esc(d.get("old")), esc(d.get("new") or ""), ",".join(d.get("src") or []),
        ]))
    return "\n".join(rows) + "\n"
