"""A StotraSamhita text as a book on the review site: its TeX files -> books/<id>/text/, and the edits made there -> TeX.

    python3 -m lipi.texbook build BOOK --repo CLONE       text/ and index.json (flags/ from notes.tsv and rounds)
    python3 -m lipi.texbook apply BOOK --repo CLONE [--write]   the edits in decisions.json (after `lipi pull`), put into the TeX

books/<id>/source.json says which files make the book:

    {"repo": "https://github.com/…", "volumes": [{"name": "…", "sections": [{"title": "…", "files": ["TeX/a*.tex"]}]}]}

A chapter is a file, or a part of it that begins with \\sect or \\chapt. A block is a verse or a paragraph; each of its lines
is one line of the TeX file with the macro and braces around it taken off, so an edit goes back to the line it came from.
Keys are those of every text book: <vol>.<section>.<chapter>.b<N>, or .t for the title.

Notes (shown under the verses, like Deivattin Kural's) come from two places, both kept in the book's folder:
notes.tsv, by verse number (`verse  kind  old  new  why`; `6:12-78` is 12-78 of volume 6), and rounds/<ROUND>.json, the proofreader's round files, by file and line.
"""
import argparse
import csv
import datetime
import hashlib
import re
import sys
from pathlib import Path

from .book import Book, read_json, write_json

DEVA = re.compile(r"[\u0900-\u097f]")
HEAD = re.compile(r"^\s*\\(?:sect|chapt)\*?\{(.*?)\}\s*(?:%.*)?$")
WRAP = re.compile(r"^(\s*(?:\\[A-Za-z]+\*?)?\{)(.*)(\}\s*(?:%.*)?)$")
MACRO = re.compile(r"^\s*\\(?:[a-z]+shloka|uvacha|gadyam|dnsub|iti|onelineshloka)\*?\s*(?:\{|\[|%|$)")
NUM = re.compile(r"%\s*([0-9०-९]+(?:[-.][0-9०-९]+)*)\s*$")
DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
KINDS = {
    "question": ("question", "a place where the editor has to choose"),
    "sandhi": ("sandhi", "the house conventions: avagraha, words apart, the end of a pāda"),
    "slip": ("slip?", "a likely misprint or typing slip"),
    "meter": ("metre", "the line does not scan"),
    "word": ("word", "a word the proofreader does not know; a proposal is given only where there is one"),
}


def balanced(s):
    n = 0
    for c in s:
        n += (c == "{") - (c == "}")
        if n < 0:
            return False
    return n == 0


def core(line):
    """(prefix, text, suffix) of a TeX line, or None when it holds nothing to read."""
    line = line.rstrip("\n")
    if line.lstrip().startswith("%"):
        return None
    m = WRAP.match(line)
    if m and balanced(m[2]):
        return m.groups() if DEVA.search(m[2]) else None
    m = re.match(r"^(\s*)(.*?)(\s*(?:(?<!\\)%.*)?)$", line)
    return m.groups() if DEVA.search(m[2]) and not re.match(r"^\\(?:input|label|renewcommand|newcommand)\b", m[2]) else None


def parse(path):
    """[{title, tline, blocks: [{lines: [line index], text, verse, num}]}]"""
    lines = path.read_text(encoding="utf-8").split("\n")
    chapters, cur, block = [], None, None

    def close():
        nonlocal block
        if block and block["lines"]:
            if cur is None:
                chapters.append(new_chapter("", None))
            block["text"] = "\n".join(core(lines[i])[1] for i in block["lines"])
            (chapters[-1] if cur is None else cur)["blocks"].append(block)
        block = None

    def new_chapter(title, i):
        return {"title": title, "tline": i, "blocks": []}

    for i, line in enumerate(lines):
        h = HEAD.match(line)
        if h and DEVA.search(h[1]):
            close()
            if cur is not None and not cur["blocks"]:       # \chapt followed at once by \sect: one heading
                chapters.pop()
            cur = new_chapter(h[1], i)
            chapters.append(cur)
            continue
        if not line.strip() or line.lstrip().startswith("%"):
            close()
            continue
        if MACRO.match(line):
            close()
        c = core(line)
        if block is None:
            block = {"lines": [], "verse": bool(re.match(r"^\s*\\[a-z]*shloka", line)), "num": []}
        if c:
            block["lines"].append(i)
        n = NUM.search(line)
        if n and c:
            block["num"].append(n[1].translate(DIGITS).replace(".", "-"))
    close()
    if any(c["tline"] is not None for c in chapters):       # what stands before the first heading is set-up, not text
        chapters = [c for c in chapters if c["tline"] is not None]
    return [c for c in chapters if c["blocks"]]


def files_of(src, repo):
    for v, vol in enumerate(src["volumes"], 1):
        for s, sec in enumerate(vol["sections"], 1):
            for pat in sec["files"]:
                found = sorted(Path(repo).glob(pat))
                if not found:
                    raise SystemExit(f"no file for {pat} in {repo}")
                for f in found:
                    yield v, s, f


def chapters(src, repo):
    """Every chapter with its key, file and blocks, in the order of the book."""
    count = {}
    for v, s, f in files_of(src, repo):
        for c in parse(f):
            n = count[v, s] = count.get((v, s), 0) + 1
            c.update(id=f"{v}.{s:02d}.{n:03d}", vol=v, sec=str(s), ch=str(n), file=f.relative_to(repo).as_posix())
            c["title"] = c["title"] or src["volumes"][v - 1]["sections"][s - 1]["title"]
            yield c


def shown(b):
    return f"```verse sa\n{b['text']}\n```" if b["verse"] else b["text"]


def fid(f):
    return hashlib.sha1("\x1f".join(str(f.get(k) or "") for k in ("key", "kind", "old", "new")).encode()).hexdigest()[:8]


def notes(book, chs):
    """Notes from notes.tsv and rounds/*.json, each tied to its block; and the rows that found no place."""
    flags, lost = [], []
    by_num, by_line, where = {}, {}, {}                     # where: what the page's list of questions calls the place
    for c in chs:
        if c["tline"] is not None:
            by_line[c["file"], c["tline"] + 1] = (c["id"] + ".t", {"text": c["title"]})
        where[c["id"] + ".t"] = {"verse": "", "in": c["title"]}
        for n, b in enumerate(c["blocks"], 1):
            at = (f"{c['id']}.b{n}", b)
            where[at[0]] = {"verse": ", ".join(b["num"]), "in": c["title"]}
            for k in b["num"]:
                by_num.setdefault(k, at)
                by_num.setdefault(f"{c['vol']}:{k}", at)     # numbers that begin again in each volume
            for i in b["lines"]:
                by_line[c["file"], i + 1] = at
    p = book.root / "notes.tsv"
    if p.exists():
        with open(p, encoding="utf-8") as fh:
            for r in csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE):
                key, b = by_num.get(r["verse"], (None, None))
                old, new = (r[k].replace("\\n", "\n") for k in ("old", "new"))
                if key and old in b["text"]:
                    flags.append(dict(key=key, kind=r["kind"], old=old, new=new or None, why=r["why"]))
                else:
                    lost.append(f"{r['verse']} {old}")
    for p in sorted(book.rounds_dir.glob("*.json")) if book.rounds_dir.exists() else []:
        for r in read_json(p)["rows"]:
            key, b = by_line.get((r["file"], r["line"]), (None, None))
            if b and r["current"] not in b["text"]:         # a word the check joined across two lines, or two braces
                m = re.search(r"(?:-?\n|\}\{)?".join(map(re.escape, r["current"])), b["text"])
                if m:
                    r = {**r, "current": m[0], "proposed": m[0],
                         "note": r["note"] + (f" · proposed: {r['proposed']}" if r["proposed"] != r["current"] else "")}
            if not b or r["current"] not in b["text"]:      # lines move when the file is edited: look for the line itself
                want = [x for x in (core(t) for t in r["context"].split(" / ")) if x] or [(None, r["context"], None)]
                hits = {id(x[1]): x for (f, _), x in by_line.items()
                        if f == r["file"] and want[0][1] in x[1]["text"] and r["current"] in x[1]["text"]}
                key, b = next(iter(hits.values())) if len(hits) == 1 else (None, None)
            if not b:
                lost.append(f"{r['round']}-{r['id']} {r['file']}:{r['line']} {r['current']!r}")
                continue
            new = r["proposed"] if r["proposed"] != r["current"] else None
            why = re.sub(r"^\[(?!→)[^\]]*\]\s*", "", r["note"])
            if r.get("page") and r.get("ocr"):
                why += f" · scan p. {r['page']}{' or near it' if r.get('page_approx') else ''}: {r['ocr']}"
            flags.append(dict(key=key, kind="slip" if r["section"].startswith("1. Clear slips") else "meter" if r["category"] == "meter" else "word",
                              old=r["current"], new=new, why=why, row=f"{r['round']}-{r['id']}"))
    out = {}
    for f in flags:
        f = {"id": fid(f), **f, **where[f["key"]]}
        out.setdefault(f["id"], f)
    return list(out.values()), lost


def build(root, repo, commit=""):
    book = Book(root)
    src = read_json(book.root / "source.json")
    chs = list(chapters(src, Path(repo)))
    flags, lost = notes(book, chs)
    vols, outline = [], []
    made = datetime.date.today().isoformat()
    for v, vol in enumerate(src["volumes"], 1):
        mine = [c for c in chs if c["vol"] == v]
        write_json(book.text_dir / f"{v}.json.gz", {
            "schema": "lipi-drishti/text@1", "vol": v,
            "sections": [{"n": str(s), "title": sec["title"]} for s, sec in enumerate(vol["sections"], 1)],
            "chapters": [{"id": c["id"], "sec": c["sec"], "ch": c["ch"], "title": c["title"], "file": c["file"],
                          "labels": [", ".join(b["num"]) for b in c["blocks"]], "blocks": [shown(b) for b in c["blocks"]]} for c in mine]}, indent=None)
        vf = [f for f in flags if f["key"].startswith(f"{v}.")]
        write_json(book.root / "flags" / f"{v}.json", {"flags": vf})
        vols.append({"vol": v, "name": vol["name"], "chapters": len(mine), "blocks": sum(len(c["blocks"]) for c in mine)})
        outline.append({"vol": v, "sections": [{"n": str(s), "title": sec["title"], "chapters": [c["id"] for c in mine if c["sec"] == str(s)]}
                                               for s, sec in enumerate(vol["sections"], 1)]})
    used = {f["kind"] for f in flags}
    write_json(book.text_dir / "index.json", {"volumes": vols, "commit": commit})
    write_json(book.root / "flags" / "index.json", {
        "schema": "lipi-drishti/flags@1", "made": made, "kinds": [{"kind": k, "label": a, "about": b} for k, (a, b) in KINDS.items() if k in used],
        "volumes": [{"vol": v["vol"], "flags": sum(f["key"].startswith(f"{v['vol']}.") for f in flags)} for v in vols], "outline": outline})
    return chs, flags, lost


def apply(root, repo, write=False, log=print):
    """Put the 'fix' edits of decisions.json into the TeX. An edit whose block has changed since is listed, never forced."""
    book = Book(root)
    items = read_json(book.decisions_path)["items"]
    chs = {c["id"]: c for c in chapters(read_json(book.root / "source.json"), Path(repo))}
    done, by_hand = 0, []
    for key, d in sorted(items.items()):
        if d.get("kind") != "text" or d.get("status") != "fix" or d.get("new") is None:
            continue
        cid, b = key.rsplit(".", 1)
        c = chs.get(cid)
        if b == "t":
            old, idx, wrap = (c["title"], [c["tline"]], str) if c and c["tline"] is not None else (None, [], str)
        else:
            blk = c["blocks"][int(b[1:]) - 1] if c and int(b[1:]) <= len(c["blocks"]) else None
            old, idx = (shown(blk), blk["lines"]) if blk else (None, [])
        strip = lambda s: re.sub(r"^```verse \S*\n|\n?```$", "", s)
        new = strip(d["new"]).split("\n")
        if old == d["new"]:
            continue                                        # already in the text
        if old != d["old"] or len(new) != len(idx):
            by_hand.append((key, "the text has changed since" if old != d["old"] else "the number of lines differs", d["new"]))
            continue
        path = Path(repo) / c["file"]
        lines = path.read_text(encoding="utf-8").split("\n")
        for i, t, was in zip(idx, new, strip(old).split("\n")):
            if b == "t":
                lines[i] = lines[i].replace("{" + was + "}", "{" + t + "}", 1)
            else:
                pre, _, post = core(lines[i])
                lines[i] = pre + t + post
        log(f"{key}  {c['file']}:{idx[0] + 1}  {' / '.join(strip(old).split(chr(10)))}  ->  {' / '.join(new)}")
        if write:
            path.write_text("\n".join(lines), encoding="utf-8")
        done += 1
    for key, why, new in by_hand:
        log(f"BY HAND {key}: {why}: {new}")
    log(f"{done} edits {'written' if write else 'to write (--write)'}; {len(by_hand)} by hand")
    return done, by_hand


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m lipi.texbook", description=__doc__.split("\n")[0])
    ap.add_argument("do", choices=["build", "apply"])
    ap.add_argument("book")
    ap.add_argument("--repo", required=True, help="a clone of the text's repository")
    ap.add_argument("--commit", default="", help="build: the commit of that clone, kept in text/index.json")
    ap.add_argument("--write", action="store_true", help="apply: change the files (without it, only show)")
    a = ap.parse_args(argv)
    if a.do == "apply":
        return 1 if apply(a.book, a.repo, a.write)[1] else 0
    chs, flags, lost = build(a.book, a.repo, a.commit)
    print(f"{a.book}: {len(chs)} chapters, {sum(len(c['blocks']) for c in chs)} blocks, {len(flags)} notes")
    for x in lost:
        print("  no place found for", x)
    return 0


if __name__ == "__main__":
    sys.exit(main())
