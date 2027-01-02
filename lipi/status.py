"""Where every book on the review site stands, in a page of Markdown.

    python3 -m lipi.status [--days 7]

It only reads: the decisions through the site's public address and public key (review/config.js), the books from books/.
"""
import argparse
import datetime
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from .book import read_json

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://stotrasamhita.github.io/lipi-drishti/"


def site_config(path=ROOT / "review/config.js"):
    s = path.read_text(encoding="utf-8")
    val = lambda k: re.search(rf'{k}["\']?\s*:\s*["\']([^"\']+)', s)[1]
    return val("supabaseUrl").rstrip("/"), val("supabaseAnonKey")


def select(table, **params):
    url, key = site_config()
    out = []
    while True:
        q = urllib.parse.urlencode({**params, "offset": len(out), "limit": 1000})
        with urllib.request.urlopen(urllib.request.Request(f"{url}/rest/v1/{table}?{q}", headers={"apikey": key, "User-Agent": "lipi-drishti"}), timeout=60) as r:
            page = json.load(r)
        out += page
        if len(page) < 1000:
            return out


def text_book(root, dec):
    """A book with text/ and flags/: notes open, edits waiting to go into the text, chapters read."""
    flags, blocks, chapters = [], {}, 0
    for p in (root / "flags").glob("[0-9]*.json"):
        flags += read_json(p)["flags"]
    for p in (root / "text").glob("*.json.gz"):
        for c in read_json(p)["chapters"]:
            chapters += 1
            blocks[c["id"] + ".t"] = c["title"]
            blocks.update({f"{c['id']}.b{n}": b for n, b in enumerate(c["blocks"], 1)})

    p = root / "applied.json"
    applied = read_json(p) if p.exists() else {}
    past = {k for k, d in dec.items() if d.get("at") and applied.get(k) == d["at"]}       # edits already in the text

    def is_open(f):
        t = {} if f["key"] in past else dec.get(f["key"], {})
        gone = f["old"] not in blocks.get(f["key"], "")
        fixed = t.get("kind") == "text" and t.get("status") == "fix" and t.get("new") is not None and f["old"] not in t["new"]
        return not gone and not fixed and f"{f['key']}.x{f['id']}" not in dec

    edits = [(k, d) for k, d in dec.items() if d.get("kind") == "text" and k not in past]
    return {"open": sum(map(is_open, flags)), "total": len(flags), "chapters": chapters,
            "read": len({d["chapter"] for d in dec.values() if d.get("kind") == "read"}),
            "waiting": sum(d["status"] == "fix" and d.get("new") not in (None, blocks.get(k)) for k, d in edits),
            "flagged": [(k, d) for k, d in sorted(edits) if d["status"] == "doubt"]}


def ocr_book(root, dec):
    """An OCR book: flagged words with no decision covering them."""
    flagged = set()
    for p in [root / "suspects.json", *(root / "suggestions").glob("*.json")]:
        if p.exists() and p.name != "index.json":
            flagged |= {tuple(i["words"]) for i in read_json(p)["items"]}
    covered = {w for k, d in dec.items() for w in d.get("words") or [k]}
    return {"open": sum(not covered.issuperset(i) for i in flagged), "total": len(flagged)}


def report(days=7, now=None):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    since = (now - datetime.timedelta(days=days)).isoformat()
    local = {read_json(p)["id"]: p.parent for p in (ROOT / "books").glob("*/manifest.json")}
    own = [b["id"] for b in read_json(ROOT / "review/stotrasamhita/books.json")["books"]]
    shared = {b["id"]: b for b in select("books", select="id,title", order="created_at") if "~" not in b["id"]}
    rows = {}
    for r in select("decisions", select="book,key,doc,deleted,updated_by,updated_at", order="book,key"):
        rows.setdefault(r["book"], []).append(r)
    texts, ocr = [], []
    for bid in [*own, *(b for b in shared if b not in own)]:
        root, mine = local.get(bid), rows.get(bid, [])
        man = read_json(root / "manifest.json") if root else {}
        dec = {r["key"]: r["doc"] for r in mine if not r["deleted"]}
        week = [r for r in mine if r["updated_at"] >= since and r["updated_by"] != "lipi"]   # "lipi" is an upload, not a person
        by = {}
        for r in week:
            by[r["updated_by"]] = by.get(r["updated_by"], 0) + 1
        title = man.get("title") or shared.get(bid, {}).get("title") or bid
        page = "text.html" if man.get("kind") == "spelling" else ""
        line = f"- **[{title}]({SITE}{page}?book={bid})**: "
        part, flagged = [], []
        if root and (root / "flags").exists():
            s = text_book(root, dec)
            part.append(f"{s['open']} of {s['total']} notes open" + (" (parked)" if man.get("parked") else ""))
            if s["read"]:
                part.append(f"{s['read']} of {s['chapters']} chapters read")
            if s["waiting"]:
                part.append(f"**{s['waiting']} edits waiting to go into the text**")
            if s["flagged"]:
                part.append(f"**{len(s['flagged'])} flagged, to be done by hand**")
                flagged = [f"  - {k}, @{d.get('who') or '?'}: {' / '.join((d.get('note') or 'no note').split(chr(10)))}" for k, d in s["flagged"]]
        elif root and (root / "suspects.json").exists():
            s = ocr_book(root, dec)
            part.append(f"{s['open']} flagged words left of {s['total']}")
        else:
            part.append("its files are not in the repository, so only the decisions are counted")
        part.append(f"{len(dec)} decisions in all")
        part.append("this week: " + ", ".join(f"@{k} {v}" for k, v in sorted(by.items(), key=lambda x: -x[1])) if by else "nothing new")
        if bid in own and bid not in shared:
            part.append("**cannot be edited yet: it has no row in the shared table**")
        (texts if bid in own else ocr).append("\n".join([line + "; ".join(part) + ".", *flagged]))
    return "\n".join([f"# lipi-dṛṣṭi, {now:%-d %B %Y}", "", f"“This week” is the last {days} days.", "",
                      f"## [StotraSamhita texts]({SITE}stotrasamhita/)", "", *texts, "", "## Other books", "", *ocr, ""])


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m lipi.status", description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=int, default=7)
    print(report(ap.parse_args(argv).days))
    return 0


if __name__ == "__main__":
    sys.exit(main())
