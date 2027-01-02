"""A StotraSamhita text as a book on the review site: its TeX files -> books/<id>/text/, and the edits made there -> TeX.

    python3 -m lipi.texbook check BOOK --repo CLONE       do the notes find their places? (writes nothing)
    python3 -m lipi.texbook build BOOK --repo CLONE       text/, flags/, answers.tsv, applied.json
    python3 -m lipi.texbook apply BOOK --repo CLONE [--live] [--write]   the editor's edits, put into the TeX
    python3 -m lipi.texbook refresh [BOOK …] --clones DIR  every text: clone it, pull the decisions, build (the daily workflow)

books/<id>/source.json says which files make the book:

    {"repo": "https://github.com/…", "volumes": [{"name": "…", "sections": [{"title": "…", "files": ["TeX/a*.tex"]}]}]}

and, where they are needed:
    "form": "veda"     a chapter is an anuvāka, a block a pañcāśat with its %K.P.A.N number. A section may name one praśna of a
                       file: "sect": 3 is the third \\sect in it; "ref": "3-10" numbers its blocks 3-10-1-1 …, where the file does not
    "form": "pada"     a table: the number, a tab, the padas. "sect": "1.1" is the praśna
    "form": "names"    every line that ends in \\\\ is a block of its own (nāmāvalis)
    "by_hand": [glob]  files made by a script: an edit in them is listed, never written

A chapter is a file, or a part of it that begins with \\sect or \\chapt. A block is a verse or a paragraph; each of its lines
is one line of the TeX file with the macro and braces around it taken off, so an edit goes back to the line it came from.
Keys are those of every text book: <vol>.<section>.<chapter>.b<N>, or .t for the title. A chapter keeps its number from one
build to the next (by file and title), so a new file does not move the decisions on the others.

Notes (shown under the verses, like Deivattin Kural's) come from two places, both kept in the book's folder:
notes.tsv and notes/<topic>.tsv, by place (`verse  kind  old  new  why`; `6:12-78` is 12-78 of volume 6; a file name will do),
and rounds/<ROUND>.json, the proofreader's round files, by file and line.
Each is a list of its own on the page: a notes file under its `#title:` and `#about:` lines, a round under each of its sections.
"""
import argparse
import csv
import datetime
import fnmatch
import hashlib
import re
import subprocess
import sys
from pathlib import Path

from .book import Book, read_json, write_json

DEVA = re.compile(r"[\u0900-\u097f]")
HEAD = re.compile(r"^\s*\\(?:sect|chapt)\*?\{(.*?)\}\s*(?:\\[A-Za-z]+(?:\{[^{}]*\})*\s*)*(?:%.*)?$")
WRAP = re.compile(r"^(\s*(?:\\[A-Za-z]+\*?)?\{)(.*)(\}\s*(?:%.*)?)$")
MACRO = re.compile(r"^\s*\\(?:[a-z]+shloka|uvacha|gadyam|dnsub|iti|onelineshloka)\*?\s*(?:\{|\[|%|$)")
NUM = re.compile(r"%\s*([0-9०-९]+(?:[-.][0-9०-९]+)*)\s*$")
REF = re.compile(r"^\s*%\s*(\d+(?:\.\d+){2,})\s*$")
ANUVAKA_END = re.compile(r"^(\s*\{?\\anuvakamend\[\{?)(.*?)(\}?\]\}?\s*(?:%.*)?)$")
IP = re.compile(r"^(\s*)(.*?)((?:~?\(\d+\))?\\ip\s*(?:%.*)?)$")
NAME = re.compile(r"^(\s*)(.*?)(\s*(?:\\hfill\s*)?(?:\\devanumber\{\d+\})?\\\\\s*(?:%.*)?)$")
EDITORS = ("karthikraman",)                                 # whose edits go into a text by themselves; anyone else's wait for theirs
DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
DEVADIGITS = str.maketrans("0123456789", "०१२३४५६७८९")
KINDS = {
    "question": ("question", "a place where the editor has to choose"),
    "sandhi": ("sandhi", "the house conventions: avagraha, words apart, the end of a pāda"),
    "slip": ("slip?", "a likely misprint or typing slip"),
    "meter": ("metre", "the line does not scan"),
    "svara": ("svara", "an accent mark: missing, misplaced or impossible here"),
    "pada": ("pada", "the pada pāṭha and the saṃhitā disagree"),
    "word": ("word", "a word the proofreader does not know; a proposal is given only where there is one"),
}


def balanced(s):
    n = 0
    for c in s:
        n += (c == "{") - (c == "}")
        if n < 0:
            return False
    return n == 0


def core(line, form=None):
    """(prefix, text, suffix) of a TeX line, or None when it holds nothing to read."""
    line = line.rstrip("\n")
    if form == "pada":
        c = line.split("\t", 2)
        return (c[0] + "\t", c[1], "\t" + c[2] if len(c) > 2 else "") if len(c) > 1 and DEVA.search(c[1]) else None
    if line.lstrip().startswith("%"):
        return None
    for rx in {"veda": (ANUVAKA_END, IP), "names": (NAME,)}.get(form, ()):
        m = rx.match(line)
        if m and DEVA.search(m[2]):
            return m.groups()
    m = WRAP.match(line)
    if m and balanced(m[2]):
        return m.groups() if DEVA.search(m[2]) else None
    m = re.match(r"^(\s*)(.*?)(\s*(?:(?<!\\)%.*)?)$", line)
    return m.groups() if DEVA.search(m[2]) and not re.match(r"^\\(?:input|label|renewcommand|newcommand)\b", m[2]) else None


def read_lines(path):
    """The lines as they are, a \\r at the end included, so that writing them back changes nothing else."""
    return Path(path).read_bytes().decode("utf-8").split("\n")


def parse(path, form=None):
    """[{title, tline, sect, blocks: [{lines: [line index], text, verse, num}]}]; sect counts the \\sect headings of the file."""
    lines = read_lines(path)
    if form == "pada":
        return parse_pada(lines)
    chapters, cur, block, ref, sect = [], None, None, None, 0

    def close():
        nonlocal block
        if block and block["lines"]:
            if cur is None:
                chapters.append(new_chapter("", None))
            block["text"] = "\n".join(core(lines[i], form)[1] for i in block["lines"])
            (chapters[-1] if cur is None else cur)["blocks"].append(block)
        block = None

    def new_chapter(title, i):
        return {"title": title, "tline": i, "blocks": [], "sect": sect}

    for i, line in enumerate(lines):
        h = HEAD.match(line)
        if h and DEVA.search(h[1]):
            close()
            sect += line.lstrip().startswith("\\sect")
            if cur is not None and not cur["blocks"]:       # \chapt followed at once by \sect: one heading
                chapters.pop()
            cur = new_chapter(h[1], i)
            chapters.append(cur)
            continue
        r = REF.match(line)
        if r:
            close()
            ref = r[1].replace(".", "-")
            continue
        if not line.strip() or line.lstrip().startswith("%"):
            close()
            continue
        cut = form == "veda" and "\\anuvakamend" in line.split("%")[0]       # alone, with the summary, or after the last words
        end = cut and line.lstrip(" {").startswith("\\anuvakamend")
        if MACRO.match(line) or end:
            close()
        c = core(line, form)
        if block is None:
            block = {"lines": [], "verse": bool(re.match(r"^\s*\\[a-z]*shloka", line)), "num": []}
            if c and ref and not end:
                block["num"].append(ref)
                ref = None
        if c:
            block["lines"].append(i)
            block["ip"] = block.get("ip") or form == "veda" and bool(re.search(r"\\ip(?![a-z])", line))
        n = NUM.search(line)
        if n and c and not end:
            block["num"].append(n[1].translate(DIGITS).replace(".", "-"))
        if cut:
            block["end"] = bool(end)
            close()
            if cur and cur["blocks"]:
                cur["blocks"][-1]["cut"] = True
        elif form == "names" and NAME.match(line):
            close()
    close()
    if any(c["tline"] is not None for c in chapters):       # what stands before the first heading is set-up, not text
        chapters = [c for c in chapters if c["tline"] is not None]
    if form == "veda":
        chapters = [a for c in chapters for a in anuvakas(c)]
    return [c for c in chapters if c["blocks"]]


def anuvakas(c):
    """A praśna cut after each \\anuvakamend. What is left at the end is the closing words, or a text without those marks."""
    parts, cur = [], []
    marked = any(b.get("cut") for b in c["blocks"])         # Āraṇyaka 8 and 9 have none: there each numbered end closes one
    for b in c["blocks"]:
        cur.append(b)
        if b.get("cut") or not marked and b.get("ip"):
            parts.append(cur)
            cur = []
    if cur:
        parts[-1:] = [parts[-1] + cur] if parts else [cur]
    if len(parts) == 1:
        return [{**c, "blocks": parts[0]}]
    return [{"title": f"अनुवाकः {n}".translate(DEVADIGITS), "tline": None, "sect": c["sect"], "blocks": p} for n, p in enumerate(parts, 1)]


def parse_pada(lines):
    out = {}
    for i, line in enumerate(lines):
        c = core(line, "pada")
        if c and re.match(r"\d+(\.\d+){3}\t$", c[0]):
            k, p, a, _ = c[0].split(".")
            ch = out.setdefault((k, p, a), {"title": f"अनुवाकः {a}".translate(DEVADIGITS), "tline": None, "sect": f"{k}.{p}", "blocks": []})
            ch["blocks"].append({"lines": [i], "verse": False, "num": [c[0].strip().replace(".", "-")], "text": c[1]})
    return list(out.values())


def files_of(src, repo):
    for v, vol in enumerate(src["volumes"], 1):
        for s, sec in enumerate(vol["sections"], 1):
            for pat in sec["files"]:
                found = sorted(Path(repo).glob(pat))
                if not found:
                    raise SystemExit(f"no file for {pat} in {repo}")
                for f in found:
                    yield v, s, sec.get("sect"), f


def chapters(src, repo, text_dir=None):
    """Every chapter with its key, file and blocks, in the order of the book. text_dir: the last build, whose numbers stay."""
    parsed, out, form = {}, [], src.get("form")
    for v, s, sect, f in files_of(src, repo):
        if f not in parsed:
            parsed[f] = parse(f, form)
        for c in parsed[f]:
            if sect is None or c["sect"] == sect:
                c = dict(c, vol=v, sec=str(s), file=f.relative_to(repo).as_posix())
                sec = src["volumes"][v - 1]["sections"][s - 1]
                c["title"] = c["title"] or sec["title"]
                if sec.get("ref"):                          # a file without %K.P.A.N lines: number its daśatis
                    a, n, c["blocks"] = sum(x["sec"] == str(s) and x["vol"] == v for x in out) + 1, 1, [dict(b) for b in c["blocks"]]
                    for b in c["blocks"]:
                        if not b.get("end"):
                            b["num"] = [f"{sec['ref']}-{a}-{n}"]
                            n += bool(b.get("ip"))
                out.append(c)
    old = [dict(c, vol=int(c["id"].split(".")[0])) for p in (sorted(Path(text_dir).glob("*.json.gz")) if text_dir else []) for c in read_json(p)["chapters"]]
    place = lambda c: (c["vol"], c["sec"], c["file"])
    free = {}
    for c in old:
        free.setdefault((*place(c), c["title"]), []).append(c)
    for c in out:                                           # the same title in the same file
        same = free.get((*place(c), c["title"]))
        if same:
            c["id"] = same.pop(0)["id"]
    left, lost = {}, {}
    for c in (c for cs in free.values() for c in cs):
        lost.setdefault(place(c), []).append(c)
    for c in out:
        if "id" not in c:
            left.setdefault(place(c), []).append(c)
    for k, cs in left.items():                              # a title that was corrected: as many gone as new
        if len(cs) == len(lost.get(k, [])):
            for c, was in zip(cs, sorted(lost[k], key=lambda c: c["id"])):
                c["id"] = was["id"]
    top = {}
    for c in [*old, *(c for c in out if "id" in c)]:
        v, s, n = c["id"].split(".")
        top[int(v), str(int(s))] = max(top.get((int(v), str(int(s))), 0), int(n))
    for c in out:
        if "id" not in c:
            n = top[c["vol"], c["sec"]] = top.get((c["vol"], c["sec"]), 0) + 1
            c["id"] = f"{c['vol']}.{int(c['sec']):02d}.{n:03d}"
        c["ch"] = str(int(c["id"].split(".")[2]))
    return out


def shown(b):
    return f"```verse sa\n{b['text']}\n```" if b["verse"] else b["text"]


def fid(f):
    return hashlib.sha1("\x1f".join(str(f.get(k) or "") for k in ("key", "kind", "old", "new")).encode()).hexdigest()[:8]


def find(old, text):
    """`old` as it stands in the text, where TeX may have put \\- (a break for the line) into the words; None if it is not there."""
    if old in text:
        return old
    m = re.search(r"(?:\\-)?".join(map(re.escape, old.replace("\\-", ""))), text) if old else None
    return m[0] if m else None


def read_notes(p):
    """(title, about, rows) of a notes file. `#title: …` and `#about: …` before the heading line say what the check was."""
    lines = p.read_text(encoding="utf-8").splitlines()
    said = dict(re.match(r"#\s*(\w+):\s*(.*)", x).groups() for x in lines if re.match(r"#\s*(title|about):", x))
    plain = "Places to decide" if p.stem == "notes" else p.stem.replace("-", " ").replace("_", " ").capitalize()
    rows = csv.DictReader([x for x in lines if not x.startswith("#")], delimiter="\t", quoting=csv.QUOTE_NONE)
    return said.get("title") or plain, said.get("about", ""), rows


def note_files(book):
    return [p for p in [book.root / "notes.tsv", *sorted((book.root / "notes").glob("*.tsv"))] if p.exists()]


def notes(book, chs):
    """Notes from notes.tsv, notes/*.tsv and rounds/*.json, each tied to its block; the rows that found no place; and how many are done."""
    flags, lost, done, lists = [], [], 0, {}                # lists: {id: what the check behind these questions was}
    by_num, by_line, by_file, where = {}, {}, {}, {}        # where: what the page's list of questions calls the place
    for c in chs:
        if c["tline"] is not None:
            by_line[c["file"], c["tline"] + 1] = (c["id"] + ".t", {"text": c["title"]})
        where[c["id"] + ".t"] = {"verse": "", "in": c["title"]}
        for n, b in enumerate(c["blocks"], 1):
            at = (f"{c['id']}.b{n}", b)
            where[at[0]] = {"verse": ", ".join(b["num"]), "in": c["title"]}
            by_file.setdefault(c["file"], []).append(at)
            for k in b["num"]:
                by_num.setdefault(k, []).append(at)
                by_num.setdefault(f"{c['vol']}:{k}", []).append(at)     # numbers that begin again in each volume
            for i in b["lines"]:
                by_line[c["file"], i + 1] = at
    for p in note_files(book):
        title, about, rows = read_notes(p)
        lists[p.stem] = {"id": p.stem, "title": title, "about": about}
        for r in rows:
            if not r.get("verse"):
                continue
            if None in r.values() or None in r:
                lost.append(f"{p.name}: {r['verse']}: not five columns")
                continue
            old, new = (r[k].replace("\\n", "\n") for k in ("old", "new"))
            path = by_file.get(r["verse"])
            spots = path or by_num.get(r["verse"].replace(".", "-"), [])
            hits = [(key, find(old, b["text"])) for key, b in spots if find(old, b["text"])]
            if r["kind"] not in KINDS:
                lost.append(f"{p.name}: {r['verse']} {old}: no such kind as {r['kind']!r}")
            elif hits and (len(hits) == 1 or not path):
                flags.append(dict(key=hits[0][0], kind=r["kind"], old=hits[0][1], new=new or None, why=r["why"], lists=[p.stem]))
            elif not hits and new and any(find(new, b["text"]) for _, b in spots):
                done += 1
            else:
                lost.append(f"{p.name}: {r['verse']} {old}" + (": in several places" if hits else ""))
    for p in sorted(book.rounds_dir.glob("*.json")) if book.rounds_dir.exists() else []:
        sections = {}
        for r in read_json(p)["rows"]:
            if r["section"] not in sections:
                sections[r["section"]] = f"{r['round']}-{len(sections) + 1}"
                title = re.sub(r"^\d+\.\s*|\s*·\s*\d+\b", "", r["section"])
                m = re.match(r"(.*?)\s*\((.*)\)$", title)
                lists[sections[r["section"]]] = {"id": sections[r["section"]], "title": m[1] if m else title, "about": m[2] if m else ""}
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
                              old=r["current"], new=new, why=why, row=f"{r['round']}-{r['id']}", lists=[sections[r["section"]]]))
    was = published(book)
    kept = {(a["chapter"], a["verse"], a["old"]): a["id"] for a in answers(book).values() if a["answer"] == "kept"}
    out, same = {}, {}
    for f in flags:
        f = {"id": fid(f), **f, **where[f["key"]]}
        twin = kept.get((f["key"].rsplit(".", 1)[0], f["verse"], f["old"].replace("\n", " / ")))
        if twin and twin != f["id"]:                        # the editor has said that this stands as it is
            done += 1
            continue
        k = (f["key"], f["old"], f["new"])
        if f["id"] in out or k in same:                     # two checks with one question: it stands once, in both lists
            other = out[f["id"] if f["id"] in out else same[k]]
            whys = other["why"] if f["why"] in other["why"] else f["why"] if other["why"] in f["why"] else f"{other['why']} · {f['why']}"
            other["why"] = f["why"] = whys                  # they may ask about different words of the passage
            f["lists"] = [*other["lists"], *(x for x in f["lists"] if x not in other["lists"])]
            if other["id"] == f["id"] or not (f["id"] in was and other["id"] not in was):       # the one already on the page stays
                other["lists"] = f["lists"]
                continue
            del out[other["id"]]
        same[k] = f["id"]
        out[f["id"]] = f
    at, text = {k: n for n, k in enumerate(where)}, {k: b["text"] for c in by_file.values() for k, b in c}
    flags = sorted(out.values(), key=lambda f: (at[f["key"]], text.get(f["key"], "").find(f["old"])))     # the order of the book
    return flags, lost, done, list(lists.values())


def published(book):
    return {f["id"]: f for p in (book.root / "flags").glob("[0-9]*.json") for f in read_json(p)["flags"]}


ANSWER = ["id", "chapter", "verse", "in", "old", "new", "answer", "by", "date", "list", "why"]


def answers(book):
    """answers.tsv: every question that has been answered, so that no chat asks it again. {decision key: row}"""
    p = book.root / "answers.tsv"
    if not p.exists():
        return {}
    with open(p, encoding="utf-8") as fh:
        return {f"{r['chapter']}.{r['id']}": r for r in csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE)}


def write_answers(book, flags, items):
    rows, past = answers(book), read_applied(book)
    for f in [*published(book).values(), *flags]:
        d, t = items.get(f"{f['key']}.x{f['id']}"), items.get(f["key"]) or {}
        t = {} if t.get("at") and past.get(f["key"]) == t["at"] else t     # an edit of long ago answers nothing new
        edited = t.get("status") == "fix" and t.get("new") is not None and f["old"] not in t["new"]
        c = f["key"].rsplit(".", 1)[0]
        if not d and not edited:
            rows.pop(f"{c}.{f['id']}", None)                # taken back on the page
            continue
        said = "kept" if d and d["status"] == "ok" else "accepted" if edited and f.get("new") and f["new"] in t["new"] else "edited"
        d = d or t
        flat = lambda x: re.sub(r"\s*[\n\t]\s*", " / ", str(x or ""))
        rows[f"{c}.{f['id']}"] = dict(zip(ANSWER, map(flat, [f["id"], c, f.get("verse"), f.get("in"), f["old"], f.get("new"), said,
                                                             d.get("who"), (d.get("at") or "")[:10], ", ".join(f.get("lists", [])), f["why"]])))
    if rows or (book.root / "answers.tsv").exists():
        text = "\n".join("\t".join(r[k] for k in ANSWER) for r in [dict(zip(ANSWER, ANSWER)), *(rows[k] for k in sorted(rows))]) + "\n"
        (book.root / "answers.tsv").write_text(text, encoding="utf-8")


def build(root, repo, commit=""):
    book = Book(root)
    src = read_json(book.root / "source.json")
    chs = chapters(src, Path(repo), book.text_dir)
    flags, lost, done, lists = notes(book, chs)
    items = read_json(book.decisions_path)["items"] if book.decisions_path.exists() else {}
    write_answers(book, flags, items)
    applied = {k: d["at"] for k, d, state, *_ in edits(items, chs, read_applied(book)) if state == "done" and d.get("at")}
    if applied or (book.root / "applied.json").exists():
        write_json(book.root / "applied.json", applied)
    vols, outline, changed = [], [], False
    for v, vol in enumerate(src["volumes"], 1):
        mine = [c for c in chs if c["vol"] == v]
        changed |= put(book.text_dir / f"{v}.json.gz", {
            "schema": "lipi-drishti/text@1", "vol": v,
            "sections": [{"n": str(s), "title": sec["title"]} for s, sec in enumerate(vol["sections"], 1)],
            "chapters": [{"id": c["id"], "sec": c["sec"], "ch": c["ch"], "title": c["title"], "file": c["file"],
                          "labels": [", ".join(b["num"]) for b in c["blocks"]], "blocks": [shown(b) for b in c["blocks"]]} for c in mine]}, indent=None)
        vf = [f for f in flags if f["key"].startswith(f"{v}.")]
        changed |= put(book.root / "flags" / f"{v}.json", {"flags": vf})
        vols.append({"vol": v, "name": vol["name"], "chapters": len(mine), "blocks": sum(len(c["blocks"]) for c in mine)})
        outline.append({"vol": v, "sections": [{"n": str(s), "title": sec["title"], "chapters": [c["id"] for c in mine if c["sec"] == str(s)]}
                                               for s, sec in enumerate(vol["sections"], 1)]})
    used = {f["kind"] for f in flags}
    index = {"schema": "lipi-drishti/flags@1", "made": datetime.date.today().isoformat(),
             "kinds": [{"kind": k, "label": a, "about": b} for k, (a, b) in KINDS.items() if k in used], "lists": lists, "lost": lost,
             "volumes": [{"vol": v["vol"], "flags": sum(f["key"].startswith(f"{v['vol']}.") for f in flags)} for v in vols], "outline": outline}
    p = book.root / "flags" / "index.json"
    was = read_json(p) if p.exists() else {}
    if changed or {**was, "made": ""} != {**index, "made": ""}:       # a build that finds nothing new leaves no trace
        write_json(p, index)
        write_json(book.text_dir / "index.json", {"volumes": vols, "commit": commit})
    return chs, flags, lost, done


def put(path, obj, indent=1):
    if path.exists() and read_json(path) == obj:
        return False
    write_json(path, obj, indent=indent)
    return True


def read_applied(book):
    p = book.root / "applied.json"
    return read_json(p) if p.exists() else {}


def strip(s):
    return re.sub(r"^```verse \S*\n|\n?```$", "", s)


def edits(items, chs, applied=None):
    """(key, decision, 'write' | 'done' | why it must be done by hand, chapter, its lines) for every 'fix' edit.

    A block is looked for at its key, and if it has moved, by its words, as long as they stand in one place only."""
    by_id, by_text = {c["id"]: c for c in chs}, {}
    for c in chs:
        for b in c["blocks"]:
            by_text.setdefault(shown(b), []).append((c, b["lines"]))
    for key, d in sorted(items.items()):
        if d.get("kind") != "text":
            continue
        if d.get("at") and (applied or {}).get(key) == d["at"]:
            yield key, d, "done", None, []
            continue
        if d.get("status") == "doubt":                      # a flag: somebody has to read the note and do what it says
            yield key, d, "flagged", by_id.get(key.rsplit(".", 1)[0]), []
            continue
        if d.get("status") != "fix" or d.get("new") is None:
            continue
        cid, b = key.rsplit(".", 1)
        c = by_id.get(cid)
        if b == "t":
            now, lines = (c["title"], [c["tline"]]) if c else (None, [])
            if now == d["old"] and lines == [None]:
                yield key, d, "this title is made up by the page", c, []
                continue
        else:
            blk = c["blocks"][int(b[1:]) - 1] if c and int(b[1:]) <= len(c["blocks"]) else None
            now, lines = (shown(blk), blk["lines"]) if blk else (None, [])
            if now not in (d["old"], d["new"]):
                for want in (d["old"], d["new"]):
                    if len(by_text.get(want, [])) == 1:
                        now, (c, lines) = want, by_text[want][0]
                        break
        if now == d["new"]:
            yield key, d, "done", c, lines
        elif now != d["old"]:
            yield key, d, "the text has changed since", c, []
        elif len(strip(d["new"]).split("\n")) != len(lines):
            yield key, d, "the number of lines differs", c, []
        elif odd_tex(strip(d["old"]), strip(d["new"])):
            yield key, d, "it changes the TeX, not only the words", c, []
        else:
            yield key, d, "write", c, lines


def odd_tex(old, new):
    tex = lambda s: sorted(re.findall(r"\\[A-Za-z]+|\\\\|(?<!\\)[%&#$]|[{}\t]", s))
    return tex(old) != tex(new)


def apply(root, repo, write=False, log=print, items=None, by=None):
    """Put the 'fix' edits into the TeX: those of decisions.json, or of `items`; only those made by the people in `by`, if given.
    An edit whose block has changed since, or that would change a file made by a script, is listed, never forced."""
    book, repo = Book(root), Path(repo)
    src = read_json(book.root / "source.json")
    form = src.get("form")
    items = read_json(book.decisions_path)["items"] if items is None else items
    chs = chapters(src, repo, book.text_dir)
    synced = {}
    if (repo / "source-files.tsv").exists():                # a stotra book that takes verses from the full texts
        with open(repo / "source-files.tsv", encoding="utf-8") as fh:
            synced = {r["files"]: r["source"] for r in csv.DictReader(fh, delimiter="\t")}
    done, by_hand, wait, texts = 0, [], [], {}
    for key, d, state, c, idx in edits(items, chs, read_applied(book)):
        if state == "done":
            continue
        who = (d.get("who") or "").lower()
        if by and who not in by:
            wait.append((key, who, d.get("new") if state != "flagged" else f"flagged: {d.get('note') or 'no note'}"))
            continue
        if state == "flagged":
            by_hand.append((key, state, d.get("note") or "no note"))
            continue
        if state == "write" and any(fnmatch.fnmatch(c["file"], g) for g in src.get("by_hand", [])):
            state = f"{c['file']} is made by a script"
        if state == "write" and c["file"] in synced:
            state = f"{c['file']} takes its verses from {synced[c['file']]}: correct it there"
        if state != "write":
            by_hand.append((key, state, strip(d["new"])))
            continue
        if c["file"] not in texts:
            texts[c["file"]] = read_lines(repo / c["file"])
        lines = texts[c["file"]]
        old, new = strip(d["old"]).split("\n"), strip(d["new"]).split("\n")
        for i, t, was in zip(idx, new, old):
            if key.endswith(".t"):
                lines[i] = lines[i].replace("{" + was + "}", "{" + t + "}", 1)
            else:
                pre, _, post = core(lines[i], form)
                lines[i] = pre + t + post
        log(f"{key}  {c['file']}:{idx[0] + 1}  {' / '.join(old)}  ->  {' / '.join(new)}")
        done += 1
    if write:
        for f, lines in texts.items():
            (repo / f).write_bytes("\n".join(lines).encode("utf-8"))
    flat = lambda s: " / ".join(s.split("\n"))              # one line each: the nightly commit message leaves these lines out
    for key, why, new in by_hand:
        log(f"BY HAND {key}: {why}: {flat(new)}")
    for key, who, new in wait:
        log(f"WAITS FOR THE EDITOR {key}, by @{who}: {flat(strip(new))}")
    log(f"{done} edits {'written' if write else 'to write (--write)'}; {len(by_hand)} by hand; {len(wait)} by others, waiting for the editor")
    return done, by_hand


def live(bid):
    """The decisions as they are on the site now."""
    from .status import select
    return {r["key"]: {**r["doc"], "who": r["updated_by"]} for r in select("decisions", select="key,doc,deleted,updated_by", book=f"eq.{bid}", order="key")
            if not r["deleted"]}


def own_books():
    """The StotraSamhita texts, as review/stotrasamhita/books.json lists them: [(id, folder)]"""
    here = Path(__file__).resolve().parent.parent
    return [(b["id"], here / "books" / b["id"]) for b in read_json(here / "review/stotrasamhita/books.json")["books"]]


def clone(url, into):
    """The TeX and the tables of a repository, without its PDFs and its history."""
    into = Path(into)
    if not into.exists():
        git = lambda *a, **k: subprocess.run(["git", *a], check=True, **k)
        git("clone", "-q", "--depth", "1", "--filter=blob:none", "--no-checkout", url, str(into))
        git("-C", str(into), "sparse-checkout", "set", "--no-cone", "*.tex", "*.tsv")
        git("-C", str(into), "checkout", "-q")
    return into


def report(bid, chs, flags, lost, done):
    print(f"{bid}: {len(chs)} chapters, {sum(len(c['blocks']) for c in chs)} blocks, {len(flags)} notes; {done} more are already settled")
    for x in lost:
        print("  no place found for", x)


def refresh(only, clones):
    """Every text from its repository's default branch, with the decisions of the site."""
    from concurrent.futures import ThreadPoolExecutor
    from types import SimpleNamespace

    from .shared import pull
    from .status import select
    client = SimpleNamespace(select=lambda table, params: select(table, **params))
    bad, books = [], [(bid, root) for bid, root in own_books() if not only or bid in only]
    url_of = {bid: read_json(root / "source.json")["repo"] for bid, root in books}
    with ThreadPoolExecutor(6) as pool:
        jobs = {url: pool.submit(clone, url, Path(clones) / url.rsplit("/", 1)[1]) for url in sorted(set(url_of.values()))}
        said = {bid: pool.submit(live, bid) for bid, _ in books}
    for bid, root in books:
        try:
            repo = jobs[url_of[bid]].result()
            if said[bid].result() or (root / "decisions.json").exists():
                pull(Book(root), client, log=lambda *_: None)
            head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
            report(bid, *build(root, repo, head))
        except (Exception, SystemExit) as e:                # one broken text must not hold up the others
            bad.append(bid)
            print(f"{bid}: FAILED: {type(e).__name__}: {e}")
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m lipi.texbook", description=__doc__.split("\n")[0])
    ap.add_argument("do", choices=["check", "build", "apply", "refresh"])
    ap.add_argument("book", nargs="*", help="books/<ID>; for refresh, IDs (all if none)")
    ap.add_argument("--repo", help="a clone of the text's repository")
    ap.add_argument("--clones", help="refresh: the folder that holds the clones")
    ap.add_argument("--commit", default="", help="build: the commit of that clone, kept in text/index.json")
    ap.add_argument("--live", action="store_true", help="apply: the decisions on the site now, not those in decisions.json")
    ap.add_argument("--by", nargs="*", default=EDITORS, help="apply: whose edits (GitHub names); none means everybody's")
    ap.add_argument("--write", action="store_true", help="apply: change the files (without it, only show)")
    a = ap.parse_args(argv)
    if a.do == "refresh":
        return refresh(a.book, a.clones or ap.error("--clones"))
    if len(a.book) != 1 or not a.repo:
        ap.error("one book and --repo")
    root = Path(a.book[0])
    if a.do == "apply":
        items = live(Book(root).manifest()["id"]) if a.live else None
        return 1 if apply(root, a.repo, a.write, items=items, by=[x.lower() for x in a.by])[1] else 0
    if a.do == "check":
        chs = chapters(read_json(root / "source.json"), Path(a.repo), root / "text")
        flags, lost, done, _ = notes(Book(root), chs)
    else:
        chs, flags, lost, done = build(root, a.repo, a.commit)
    report(root.name, chs, flags, lost, done)
    return 1 if lost and a.do == "check" else 0


if __name__ == "__main__":
    sys.exit(main())
