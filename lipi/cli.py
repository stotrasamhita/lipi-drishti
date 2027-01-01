"""lipi: the lipi-dṛṣṭi command line. `lipi COMMAND -h` for each command."""

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import __version__
from .book import Book, new_manifest, read_json, sha256_file, write_json


def parse_pages(spec):
    if not spec:
        return None
    out = set()
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            out.update(range(int(a), int(b) + 1))
        elif part:
            out.add(int(part))
    return sorted(out)


def slug(s):
    s = re.sub(r"[^\w\-]+", "-", s, flags=re.UNICODE).strip("-").lower()
    return s or "book"


def _derive(book, lang="sa", vedic=False, confusions=None, quiet=False):
    """Everything regenerable from raw/: ocr.json.gz, raw/ocr.txt, suspects.json."""
    from . import normalize, suspects

    ocr = normalize.normalise_book(book)
    write_json(book.ocr_path, ocr, indent=None)
    normalize.write_ocr_txt(book)
    s = suspects.find(ocr, lang=lang, vedic=vedic, confusions=confusions)
    write_json(book.suspects_path, s)
    if not quiet:
        _summary(book, ocr, s)
    return ocr, s


def _summary(book, ocr, s=None):
    pages = ocr["pages"]
    words = sum(len(p["words"]) for p in pages)
    confs = [w["c"] for p in pages for w in p["words"] if w.get("c") is not None]
    errs = [p["n"] for p in pages if p.get("error")]
    empty = [p["n"] for p in pages if not p["words"] and not p.get("error")]
    differs = [p["n"] for p in pages if p.get("text_differs")]
    print(f"{book.root}: {len(pages)} pages, {words} words"
          + (f", mean word confidence {sum(confs) / len(confs):.3f}" if confs else ""))
    if errs:
        print(f"  pages with errors: {_ranges(errs)}")
    if empty:
        print(f"  pages with no text: {_ranges(empty)}")
    if differs:
        print(f"  pages where the word layer's text differs from Vision's own text: {_ranges(differs)}")
    if s:
        kinds = ", ".join(f"{k} {v}" for k, v in sorted(s["counts"].items(), key=lambda kv: -kv[1]))
        print(f"  suspects: {len(s['items'])} ({kinds})")


def _ranges(ns):
    ns = sorted(ns)
    out, i = [], 0
    while i < len(ns):
        j = i
        while j + 1 < len(ns) and ns[j + 1] == ns[j] + 1:
            j += 1
        out.append(str(ns[i]) if i == j else f"{ns[i]}-{ns[j]}")
        i = j + 1
    return ",".join(out)


def _hint(a, book):
    """Say what is still to do; not inside `lipi prepare`, which says it once at the end."""
    from . import steps

    if not getattr(a, "quiet", False):
        steps.report(book)


# ---------------------------------------------------------------- commands

def cmd_ocr(a):
    from . import vision

    pdf = Path(a.pdf)
    book = Book(a.out or pdf.with_suffix(""))
    if book.exists():
        m = book.manifest()
        if m.get("pdf") and m["pdf"]["sha256"] != sha256_file(pdf):
            sys.exit(f"{book.root} was made from a different PDF ({m['pdf']['name']}); use another --out")
        if book.frozen and not a.pages:
            sys.exit(f"{book.root} is frozen (raw/SHA256SUMS). Its raw OCR is final; nothing to do.")
    else:
        n = vision.pdf_page_count(pdf)
        engine = {
            "name": "google-cloud-vision", "feature": vision.FEATURE, "api": "files:annotate",
            "language_hints": a.lang_hints, "lipi": __version__,
        }
        m = new_manifest(a.id or slug(pdf.stem), pdf, pages=n, engine=engine, title=a.title)
        book.save_manifest(m)
        print(f"new book {m['id']}: {pdf.name}, {n} pages -> {book.root}")
    client = vision.Client(project=a.project)
    status = vision.run(book, pdf, client, language_hints=a.lang_hints, pages=parse_pages(a.pages),
                        workers=a.workers, max_bytes=int(a.max_mb * 1024 * 1024))
    bad = {n: s for n, s in status.items() if s != "ok"}
    m = book.manifest()
    total = m["pdf"]["pages"]
    have = book.raw_pages()
    from .vision import page_error

    errored = [n for n, p in have.items() if page_error(read_json(p))]
    missing = [n for n in range(1, total + 1) if n not in have]
    if bad:
        print(f"{len(bad)} page(s) not done: {_ranges(bad)}. Run the same command again to retry them.")
    if missing or errored:
        if errored:
            print(f"pages with an engine error: {_ranges(errored)} (run again to retry)")
        if missing:
            print(f"pages not yet OCR'd: {_ranges(missing)}")
    elif not a.no_freeze and not book.frozen:
        book.freeze()
        print("all pages done: raw output frozen (raw/SHA256SUMS)")
    _derive(book, lang=a.lang, vedic=a.vedic)
    _hint(a, book)


def cmd_read(a):
    from . import bodhan, kraken, vision

    pdf, model, second = Path(a.pdf), Path(a.model), Path(a.bodhan) if a.bodhan else None
    if not model.exists():
        sys.exit(f"no such model: {model}")
    if second and not (second / "model.safetensors").exists():
        sys.exit(f"no Bodhan model in {second} (a folder with model.safetensors)")
    book = Book(a.out or pdf.with_suffix(""))
    sha = sha256_file(model)
    if book.exists():
        m = book.manifest()
        if m.get("pdf") and m["pdf"]["sha256"] != sha256_file(pdf):
            sys.exit(f"{book.root} was made from a different PDF ({m['pdf']['name']}); use another --out")
        if (m.get("engine") or {}).get("name") != "kraken":
            sys.exit(f"{book.root} was not read with Kraken; use another --out")
        if m["engine"]["model_sha256"] != sha:
            sys.exit(f"{book.root} was read with another model ({m['engine']['model']}). Word ids, and so decisions, belong to "
                     "one reading: use another --out")
        if book.frozen and (not second or len(book.raw_pages()) == sum(book.bodhan_page_path(n).exists() for n in book.raw_pages())):
            sys.exit(f"{book.root} is frozen (raw/SHA256SUMS). Its raw reading is final; nothing to do.")
    else:
        engine = {"name": "kraken", "model": model.name, "model_sha256": sha, "dpi": a.dpi, "script": "Grantha", "lipi": __version__}
        m = new_manifest(a.id or slug(pdf.stem), pdf, pages=vision.pdf_page_count(pdf), engine=engine, title=a.title)
        book.save_manifest(m)
    if second:
        sha2 = bodhan.model_id(second)
        if m["engine"].get("bodhan_sha256", sha2) != sha2:
            sys.exit(f"{book.root} has a second reading by another Bodhan model ({m['engine']['bodhan']}): use another --out")
        if "bodhan" not in m["engine"] and book.decisions_path.exists() and read_json(book.decisions_path).get("items"):
            sys.exit(f"{book.root} has decisions already. A second reading changes the word ids they refer to: use another --out")
        if book.frozen and "bodhan" not in m["engine"] and book.verify():
            sys.exit(f"{book.root}: raw files changed since they were frozen: {'; '.join(book.verify()[:3])}")
    elif "bodhan" in m["engine"]:
        sys.exit(f"{book.root} is read with Bodhan as well: give --bodhan again")
    total = m["pdf"]["pages"]
    status = {}
    if not book.frozen:
        status = kraken.run(book, pdf, model, parse_pages(a.pages) or list(range(1, total + 1)), dpi=m["engine"]["dpi"])
    if second:
        m = book.manifest()
        m["engine"].update(bodhan=second.name, bodhan_sha256=sha2)
        book.save_manifest(m)
        status.update({n: s for n, s in bodhan.run(book, pdf, second).items() if s != "ok"})
    bad = [n for n, s in status.items() if s != "ok"]
    if bad:
        print(f"{len(bad)} page(s) not read: {_ranges(bad)}. Run the same command again to retry them.")
    if len(book.raw_pages()) == total and not bad and not a.no_freeze:
        book.freeze()
        print("all pages read: raw output frozen (raw/SHA256SUMS)")
    _derive(book, lang=a.lang, vedic=a.vedic)
    _hint(a, book)


def cmd_import(a):
    from . import importer

    book = Book(a.out)
    if book.exists():
        sys.exit(f"{book.root} already exists")
    pdf = Path(a.pdf) if a.pdf else None
    pages = None
    if pdf:
        from .vision import pdf_page_count

        pages = pdf_page_count(pdf)
    engine = {"name": "google-cloud-vision", "feature": "DOCUMENT_TEXT_DETECTION", "api": "files:asyncBatchAnnotate",
              "imported_from": [str(s) for s in a.sources], "lipi": __version__}
    m = new_manifest(a.id or slug(Path(a.out).name), pdf, pages=pages, engine=engine, title=a.title)
    n_pages = 0
    for n, resp, origin in importer.collect(a.sources):
        write_json(book.raw_page_path(n), {"responses": [resp]}, indent=None)
        m["pages"][str(n)] = {"via": "import", "from": origin}
        n_pages += 1
    if not pdf:
        m["pdf"] = {"name": None, "sha256": None, "bytes": None, "pages": n_pages}
    elif pages != n_pages:
        print(f"warning: the PDF has {pages} pages, the OCR output {n_pages}")
    book.save_manifest(m)
    book.freeze()
    print(f"imported {n_pages} pages into {book.root} (frozen)")
    _derive(book, lang=a.lang, vedic=a.vedic)
    _hint(a, book)


def cmd_normalize(a):
    _derive(Book(a.book), lang=a.lang, vedic=a.vedic, confusions=a.confusions)


def cmd_suspects(a):
    from . import suspects

    book = Book(a.book)
    ocr = read_json(book.ocr_path)
    s = suspects.find(ocr, lang=a.lang, vedic=a.vedic, confusions=a.confusions, min_score=a.min_score)
    write_json(book.suspects_path, s)
    _summary(book, ocr, s)


def cmd_pages(a):
    import time
    from concurrent.futures import ThreadPoolExecutor, as_completed

    book = Book(a.book)
    if not shutil.which("pdftoppm"):
        sys.exit("pdftoppm (poppler-utils) is needed")
    m = book.manifest()
    from .steps import find_pdf

    pdf = Path(a.pdf) if a.pdf else find_pdf(book, m)
    if not pdf or not pdf.is_file():
        sys.exit(f"no such file: {pdf}" if pdf else f"where is {(m.get('pdf') or {}).get('name') or 'the PDF'}? It is not in this folder or by the book: give --pdf FILE")
    print(f"checking {pdf.name} against the book's manifest ...", flush=True)
    if m.get("pdf", {}).get("sha256") and m["pdf"]["sha256"] != sha256_file(pdf):
        sys.exit("this PDF is not the one the book was OCR'd from (sha256 differs)")
    book.pages_dir.mkdir(exist_ok=True)
    gi = book.root / ".gitignore"
    if not gi.exists() or "pages/" not in gi.read_text():
        with open(gi, "a") as f:
            f.write("pages/\n*.pdf\n")
    pages = parse_pages(a.pages) or sorted(int(k) for k in m["pages"]) or list(range(1, m["pdf"]["pages"] + 1))
    out = lambda n: book.pages_dir / f"{n:04d}.jpg"
    todo = [n for n in pages if a.force or not out(n).exists()]
    skipped = len(pages) - len(todo)
    print(f"{len(todo)} page(s) to render at {a.dpi} dpi into {book.pages_dir}"
          + (f" ({skipped} already there; --force redoes them)" if skipped else ""), flush=True)
    if not todo:
        return _hint(a, book)

    def render(n):
        tmp = book.pages_dir / f"_tmp{n:04d}"
        subprocess.run(["pdftoppm", "-f", str(n), "-l", str(n), "-r", str(a.dpi), "-jpeg", "-jpegopt", "quality=85",
                        "-singlefile", str(pdf), str(tmp)], check=True, capture_output=True)
        Path(str(tmp) + ".jpg").replace(out(n))
        return n

    t0 = time.time()
    done, failed = 0, []
    width = len(str(len(todo)))
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(render, n): n for n in todo}
        for f in as_completed(futs):
            n = futs[f]
            done += 1
            try:
                f.result()
                status = f"{out(n).name} {out(n).stat().st_size // 1024} KB"
            except subprocess.CalledProcessError as e:
                failed.append(n)
                status = f"page {n} FAILED: {e.stderr.decode(errors='replace').strip()[:120]}"
            el = time.time() - t0
            eta = el / done * (len(todo) - done)
            line = f"[{done:>{width}}/{len(todo)}] {status}  ({el:.0f}s, ~{eta:.0f}s left)"
            if sys.stdout.isatty() and not failed:
                print("\r" + line.ljust(78), end="", flush=True)
            else:
                print(line, flush=True)
    if sys.stdout.isatty():
        print()
    total = sum(out(n).stat().st_size for n in pages if out(n).exists())
    print(f"done in {time.time() - t0:.0f}s: {len(pages) - len(failed)} page images, {total / 1e6:.1f} MB"
          + (f"; FAILED: {_ranges(failed)} (run again to retry)" if failed else ""))
    if failed:
        sys.exit(1)
    _hint(a, book)


def cmd_review(a):
    from .server import serve

    book = Book(a.book)
    if not book.ocr_path.exists():
        sys.exit(f"{book.ocr_path} missing: run `lipi normalize {a.book}`")
    serve(book, pdf=Path(a.pdf) if a.pdf else None, port=a.port, open_browser=not a.no_browser)


def cmd_apply(a):
    from . import apply

    book = Book(a.book)
    ocr = read_json(book.ocr_path)
    dpath = Path(a.decisions) if a.decisions else book.decisions_path
    decisions = read_json(dpath) if dpath.exists() else apply.empty_decisions(ocr)
    if a.section:
        return _apply_section(a, book, ocr, decisions)
    text, valid, problems = apply.clean_text(ocr, decisions, markers=not a.plain, doubt_mark=a.doubt_mark)
    out = Path(a.out) if a.out else book.root / "clean.txt"
    out.write_text(text, encoding="utf-8")
    (book.root / "corrections.tsv").write_text(apply.corrections_tsv(ocr, valid), encoding="utf-8")
    st = {}
    for d in valid.values():
        st[d["status"]] = st.get(d["status"], 0) + 1
    print(f"wrote {out}: {len(valid)} decisions applied ({', '.join(f'{k} {v}' for k, v in sorted(st.items())) or 'none'})")
    for key, msg in problems:
        print(f"  NOT applied {key}: {msg}")
    if problems:
        sys.exit(1)


def _item_docs(book):
    files = [book.suspects_path] + (sorted(book.suggestions_dir.glob("*.json")) if book.suggestions_dir.exists() else [])
    return [read_json(f) for f in files if f.exists()]


def _apply_section(a, book, ocr, decisions):
    from . import sections

    if not book.sections_path.exists():
        sys.exit(f"{book.sections_path}: no sections yet; run `lipi sections {a.book}`")
    doc = read_json(book.sections_path)
    try:
        text, problems = sections.section_text(ocr, decisions, doc, a.section, markers=not a.plain, doubt_mark=a.doubt_mark)
    except KeyError:
        sys.exit(f"no section {a.section}: `lipi sections {a.book}` lists them")
    s = next(s for s in doc["sections"] if str(s["id"]) == a.section)
    out = Path(a.out) if a.out else book.root / "sections" / f"{a.section}.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    total, left = sections.counts(ocr, doc, _item_docs(book), decisions)[a.section]
    print(f"wrote {out}: {s['id']} {s['title']}; {left} of {total} flagged places still to decide")
    if s.get("note"):
        print(f"  note: {s['note']}")
    for msg in problems:
        print(f"  problem: {msg}")


def cmd_sections(a):
    from . import apply, sections

    book = Book(a.book)
    ocr = read_json(book.ocr_path)
    if a.draft or not book.sections_path.exists():
        doc = sections.draft(ocr)
        if not doc["sections"]:
            if getattr(a, "quiet", False):
                return print("no numbered or chapter headings found: no sections.json written")
            sys.exit("no numbered headings or chapter headings (अथ … ऽध्यायः) found: write sections.json by hand (docs/FORMATS.md)")
        out = book.sections_path if not book.sections_path.exists() else book.root / "sections.draft.json"
        write_json(out, doc)
        print(f"drafted {len(doc['sections'])} sections from the printed headings: {out}. Check it by eye.")
    else:
        doc = read_json(book.sections_path)
    _, problems = sections.ranges(ocr, doc)
    dec = read_json(book.decisions_path) if book.decisions_path.exists() else apply.empty_decisions(ocr)
    n = sections.counts(ocr, doc, _item_docs(book), dec)
    for s in doc["sections"]:
        total, left = n.get(str(s["id"]), (0, 0))
        print(f"{s['id']:>6}  {left:4} left of {total:4}  {s['from']}-{s['to']}  {s['title']}" + (f"  ({s['note']})" if s.get("note") else ""))
    print(f"{len(doc['sections'])} sections; outside them: {n[None][1]} left of {n[None][0]}"
          + (f"; pages skipped: {', '.join(map(str, doc['skip']))}" if doc.get("skip") else ""))
    nums = sorted(int(s["id"]) for s in doc["sections"] if str(s["id"]).isdigit())
    gaps = [str(v) for v in range(nums[0], nums[-1]) if v not in set(nums)] if nums else []
    if gaps:
        print(f"numbers with no section: {', '.join(gaps)}")
    for msg in problems:
        print(f"problem: {msg}")
    _hint(a, book)


def cmd_auto(a):
    from . import apply, auto

    book = Book(a.book)
    ocr = read_json(book.ocr_path)
    dec = read_json(book.decisions_path) if book.decisions_path.exists() else apply.empty_decisions(ocr)
    if a.undo:
        gone = [k for k, d in dec["items"].items() if d.get("by") == "auto"]
        for k in gone:
            del dec["items"][k]
        write_json(book.decisions_path, dec)
        print(f"removed {len(gone)} auto decisions (your own decisions untouched)")
        return
    before = len(dec["items"])
    added, printed, off = auto.resolve(ocr, dec)
    write_json(book.decisions_path, dec)
    if printed:
        runs = auto.offset_runs(printed)
        write_json(book.root / "pages.json", {"schema": "lipi-drishti/pages@1", "offset": off, "offsets": runs,
                                               "printed": {str(k): v for k, v in sorted(printed.items())}})
    print(f"{sum(added.values())} auto decisions added to {book.decisions_path} ({before} decisions were there)")
    for rule, n in sorted(added.items(), key=lambda kv: -kv[1]):
        print(f"  {n:5}  {rule}")
    if printed:
        print(f"  printed page numbers: {len(printed)} pages, PDF page {'−' if off >= 0 else '+'} {abs(off)} (pages.json)")
        if len(runs) > 1:
            print("  the offset shifts (missing, repeated or unnumbered leaves?): "
                  + ", ".join(f"{a}-{b}: {o}" for a, b, o in runs))
    declined = len(dec.get("auto_declined", []))
    if declined:
        print(f"  {declined} auto decision(s) you undid were not re-applied")
    print("Undo one in the review page; all of them: lipi auto BOOK --undo")
    _hint(a, book)


def cmd_proof(a):
    from . import apply, proofbridge

    book = Book(a.book)
    ocr = read_json(book.ocr_path)
    dec = read_json(book.decisions_path) if book.decisions_path.exists() else apply.empty_decisions(ocr)
    res, session = proofbridge.run(ocr, dec, proofreader=a.proofreader, threshold=a.threshold, meter=not a.no_meter)
    out = book.suggestions_dir / "proofreader.json"
    write_json(out, res)
    st = res["settings"]
    print(f"wrote {out}: {len(res['items'])} items ({', '.join(f'{k} {v}' for k, v in res['counts'].items()) or 'none'}); "
          f"{st['verses']} verses found" + (f"; {st['unmapped']} findings could not be placed" if st["unmapped"] else ""))
    if book.suspects_path.exists():
        sus = read_json(book.suspects_path)
        if sus.get("settings", {}).get("gold_known_dropped") is None:
            n = proofbridge.prune_suspects(sus, proofbridge.known(session))
            write_json(book.suspects_path, sus)
            print(f"suspects.json: {n} rare/confidence-only suspects dropped (words gold knows); {len(sus['items'])} left")
    _hint(a, book)


def cmd_witness(a):
    from . import apply, proofbridge, witness

    book = Book(a.book)
    ocr = read_json(book.ocr_path)
    dec = read_json(book.decisions_path) if book.decisions_path.exists() else apply.empty_decisions(ocr)
    text = "".join(line for f in a.texts for line in open(f, encoding="utf-8") if not line.startswith("#"))
    try:
        known = proofbridge.known(proofbridge.load_session(a.proofreader, meter=False))
    except SystemExit as e:
        known = None
        print(f"without gold's word list: {e}")
    docs = {p: read_json(p) for p in (book.suspects_path, book.suggestions_dir / "proofreader.json") if p.exists()}
    flagged = {w for d in docs.values() for it in d["items"] if "metre" not in it["kinds"] for w in it["words"]}
    res, agree = witness.run(ocr, dec, text, a.name, known, flagged)
    st = res["settings"]
    if not st["aligned"]:
        sys.exit("nothing in that text matches this book")
    write_json(book.suggestions_dir / "witness.json", res)
    print(f"{100 * st['aligned'] // st['letters']}% of the book is in {a.name}: {st['agree']} words agree, "
          f"{res['counts'].get('witness', 0)} look misread (suggested), {st['variants']} differ otherwise (most likely its own readings)")
    for p, d in docs.items():
        n = witness.settle(d, agree)
        write_json(p, d)
        print(f"{p.name}: {n} flags dropped where {a.name} has the same word; {len(d['items'])} left")


def cmd_prepare(a):
    """Everything between the OCR and the review."""
    from . import steps

    book = Book(a.book)
    if not book.ocr_path.exists():
        sys.exit(f"{book.ocr_path} missing: run `lipi ocr` first (or `lipi normalize {a.book}`)")
    base = dict(book=a.book, quiet=True)
    N = argparse.Namespace
    jobs = [("page images", lambda: cmd_pages(N(**base, pdf=a.pdf, dpi=150, pages=None, workers=4, force=False)), bool(steps.missing_pages(book))),
            ("auto", lambda: cmd_auto(N(**base, undo=False)), steps.auto_left(book) > 0),
            ("proof", lambda: cmd_proof(N(**base, proofreader=None, threshold=None, no_meter=False)),
             not (book.suggestions_dir / "proofreader.json").exists()),
            ("sections", lambda: cmd_sections(N(**base, draft=False)), not book.sections_path.exists())]
    failed = []
    for name, job, needed in jobs:
        print(f"\n== {name}" + ("" if needed else ": already done"), flush=True)
        if needed:
            try:
                job()
            except SystemExit as e:             # one missing piece (the PDF, gold's index) does not stop the others
                failed.append(name)
                print(f"not done: {e}")
    steps.report(book)
    if failed:
        sys.exit(1)


def cmd_publish(a):
    from . import shared

    from . import steps

    book = Book(a.book)
    m = book.manifest()
    c = shared.Client()
    if m.get("kind") != "spelling" and not a.no_images:
        gone = steps.missing_pages(book)
        if gone:
            there = c.list_objects(f"{m['id']}/pages/")
            gone = [n for n in gone if f"{n:04d}.jpg" not in there]
        if gone:
            cmd = next((x for x, _ in steps.next_steps(book) if x.startswith("lipi pages")), f"lipi pages {a.book}")
            sys.exit(f"not published: {len(gone)} page(s) have no image, so reviewers would see no scan ({_ranges(gone)}).\n"
                     f"Make them first:  {cmd}\nor publish without them:  lipi publish {a.book} --no-images")
    for cmd, why in steps.next_steps(book):
        if not cmd.startswith("lipi pages"):
            print(f"note: {cmd} has not been run: {why}")
    bid = shared.publish(book, c, images=not a.no_images, decisions=not a.no_decisions, force_images=a.force_images)
    print(f"published {bid}: {steps.site_url(m)}")


def cmd_pull(a):
    from . import shared

    shared.pull(Book(a.book), shared.Client(need_service=False))


def cmd_reviewers(a):
    from . import shared

    rows = shared.reviewers(shared.Client(), a.action, a.names, "editor" if a.editor else "reviewer")
    for r in rows:
        print(f"@{r['github']:24} {r['role']}")


def cmd_suggest(a):
    from . import suggest

    book = Book(a.book)
    rows = suggest.load_tsv(a.tsv)
    path, doc, problems = suggest.add(book, a.name, rows, source=a.source, whole_pages=not a.spot)
    print(f"{path}: {len(doc['items'])} proposals ({', '.join(f'{k} {v}' for k, v in doc['counts'].items())}); "
          f"pages read: {len(doc['pages_read'])}")
    for msg in problems:
        print(f"  skipped {msg}")


def cmd_accept(a):
    from . import apply, suggest

    book = Book(a.book)
    doc = read_json(book.suggestions_dir / f"{a.name}.json")
    dec = read_json(book.decisions_path) if book.decisions_path.exists() else apply.empty_decisions(read_json(book.ocr_path))
    if a.undo:
        gone = [k for k, d in dec["items"].items() if d.get("by") == doc["source"]]
        for k in gone:
            del dec["items"][k]
        write_json(book.decisions_path, dec)
        return print(f"removed {len(gone)} decisions taken from {a.name}.json (the others untouched)")
    n = suggest.accept(doc, dec)
    write_json(book.decisions_path, dec)
    print(f"{n.get('fix', 0)} corrected and {n.get('keep', 0)} kept as read, from {a.name}.json; its doubts are left for you. "
          f"Take them all back: lipi accept {a.book} --name {a.name} --undo")


def cmd_info(a):
    book = Book(a.book)
    m = book.manifest()
    print(f"{m['id']}: {m.get('title')}")
    if m.get("pdf"):
        print(f"  pdf {m['pdf'].get('name')} sha256 {str(m['pdf'].get('sha256'))[:12]}… {m['pdf'].get('pages')} pages")
    print(f"  engine {m.get('engine', {}).get('name')} hints {m.get('engine', {}).get('language_hints')}")
    print(f"  frozen {m.get('frozen') or 'no'}")
    if book.ocr_path.exists():
        ocr = read_json(book.ocr_path)
        s = read_json(book.suspects_path) if book.suspects_path.exists() else None
        _summary(book, ocr, s)
    if book.decisions_path.exists():
        d = read_json(book.decisions_path)
        st = {}
        for it in d["items"].values():
            st[it["status"]] = st.get(it["status"], 0) + 1
        print(f"  decisions: {len(d['items'])} ({', '.join(f'{k} {v}' for k, v in sorted(st.items()))})")


def cmd_verify(a):
    probs = Book(a.book).verify()
    for p in probs:
        print(p)
    if probs:
        sys.exit(1)
    print("raw output intact")


def cmd_page(a):
    """Print one page: text with word ids (for a proofreading pass) or as plain text."""
    book = Book(a.book)
    ocr = read_json(book.ocr_path)
    page = next((p for p in ocr["pages"] if p["n"] == a.n), None)
    if page is None:
        sys.exit(f"no page {a.n}")
    if a.plain:
        from .normalize import words_text

        print(words_text(page), end="")
        return
    for li, line in enumerate(page["lines"], 1):
        x, y = line["w"]
        ws = page["words"][x:y + 1]
        print(f"L{li:<3} " + " ".join(f"{w['t']}<{w['id'].split('.')[1]}{'' if w['c'] is None or w['c'] >= 0.8 else ' %.2f' % w['c']}>" for w in ws))


def cmd_doctor(a):
    ok = True
    for tool in ("pdftoppm", "pdftocairo", "pdfimages", "pdfinfo"):
        print(f"{tool}: {'ok' if shutil.which(tool) else 'missing (poppler-utils)'}")
    for mod in ("pypdf", "requests", "google.auth"):
        try:
            __import__(mod)
            print(f"python {mod}: ok")
        except ImportError:
            ok = False
            print(f"python {mod}: missing (pip install -e .)")
    import os

    if os.environ.get("LIPI_VISION_API_KEY"):
        print("credentials: LIPI_VISION_API_KEY is set")
    else:
        try:
            import google.auth
            from google.auth.transport.requests import Request

            creds, proj = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
            creds.refresh(Request())
            print(f"credentials: Application Default Credentials ok (project {proj or 'not set'})")
        except Exception as e:
            ok = False
            print(f"credentials: none usable ({type(e).__name__}). Set LIPI_VISION_API_KEY, or run "
                  "`gcloud auth application-default login`, or set GOOGLE_APPLICATION_CREDENTIALS.")
    sys.exit(0 if ok else 1)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="lipi", description=__doc__)
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def lang_opts(p):
        p.add_argument("--lang", default="sa", help="main language for the script checks (default sa)")
        p.add_argument("--vedic", action="store_true", help="the text has Vedic svaras (don't flag ॑ ॒)")

    p = sub.add_parser("ocr", help="OCR a PDF with Google Cloud Vision (resumable)")
    p.add_argument("pdf")
    p.add_argument("--out", help="book directory (default: the PDF's name without .pdf)")
    p.add_argument("--id", help="book id (default: from the file name)")
    p.add_argument("--title")
    p.add_argument("--hints", dest="lang_hints", default="sa,hi",
                   type=lambda s: [x for x in s.split(",") if x], help="Vision language hints (default sa,hi; '' for none)")
    p.add_argument("--project", help="Google Cloud project for billing/quota")
    p.add_argument("--pages", help="only these pages, e.g. 1-10,15")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--max-mb", type=float, default=7.0, help="largest PDF chunk sent inline (MB)")
    p.add_argument("--no-freeze", action="store_true", help="don't freeze even when all pages are done")
    lang_opts(p)
    p.set_defaults(fn=cmd_ocr)

    p = sub.add_parser("read", help="read a PDF in Grantha print with a Kraken model, on this computer (resumable)")
    p.add_argument("pdf")
    p.add_argument("--model", required=True, help="Kraken model file (.safetensors)")
    p.add_argument("--bodhan", help="folder of a Bodhan model: read every line again with it, and flag where the two differ")
    p.add_argument("--out", help="book folder (default: the PDF's name)")
    p.add_argument("--id")
    p.add_argument("--title")
    p.add_argument("--pages", help="e.g. 4-27,29 (default: all)")
    p.add_argument("--dpi", type=int, default=300)
    p.add_argument("--no-freeze", action="store_true")
    p.add_argument("--lang", default="sa")
    p.add_argument("--vedic", action="store_true", help="the text carries svaras")
    p.set_defaults(fn=cmd_read)

    p = sub.add_parser("import", help="import Vision JSON from an earlier run (GCS output files)")
    p.add_argument("sources", nargs="+", help="directories/files of output JSON, in page order if the PDF was split")
    p.add_argument("--out", required=True)
    p.add_argument("--pdf")
    p.add_argument("--id")
    p.add_argument("--title")
    lang_opts(p)
    p.set_defaults(fn=cmd_import)

    p = sub.add_parser("normalize", help="rebuild ocr.json.gz, raw/ocr.txt and suspects.json from raw/")
    p.add_argument("book")
    p.add_argument("--confusions")
    lang_opts(p)
    p.set_defaults(fn=cmd_normalize)

    p = sub.add_parser("suspects", help="re-run the suspect checks")
    p.add_argument("book")
    p.add_argument("--confusions", help="a confusions.tsv to use instead of data/confusions.tsv")
    p.add_argument("--min-score", type=float, default=0.0)
    lang_opts(p)
    p.set_defaults(fn=cmd_suspects)

    p = sub.add_parser("pages", help="render page images into BOOK/pages/ (faster review than the PDF)")
    p.add_argument("book")
    p.add_argument("--pdf", help="the book's PDF (default: a file of its name in this folder, the book's, or the one above it)")
    p.add_argument("--dpi", type=int, default=150)
    p.add_argument("--pages", help="only these pages, e.g. 1-10,15")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--force", action="store_true", help="re-render pages that already have an image")
    p.set_defaults(fn=cmd_pages)

    p = sub.add_parser("review", help="open the review page for a book (decisions save to decisions.json)")
    p.add_argument("book")
    p.add_argument("--pdf")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true")
    p.set_defaults(fn=cmd_review)

    p = sub.add_parser("apply", help="write clean.txt (+ corrections.tsv) from the raw OCR and decisions")
    p.add_argument("book")
    p.add_argument("--decisions", help="a decisions JSON (default BOOK/decisions.json), e.g. one exported from the browser")
    p.add_argument("--out")
    p.add_argument("--plain", action="store_true", help="no ### page markers")
    p.add_argument("--doubt-mark", default=" [?]", help="appended to an unsure reading (default ' [?]')")
    p.add_argument("--section", help="only this section (id in sections.json): writes BOOK/sections/ID.txt")
    p.set_defaults(fn=cmd_apply)

    p = sub.add_parser("sections", help="list the book's sections (stotras, chapters) and what is left in each; the first run drafts them from the printed headings")
    p.add_argument("book")
    p.add_argument("--draft", action="store_true", help="draft again, into sections.draft.json if there is a sections.json")
    p.set_defaults(fn=cmd_sections)

    p = sub.add_parser("prepare", help="after the OCR, everything up to the review: page images, auto, proof, sections (what is done already is left)")
    p.add_argument("book")
    p.add_argument("--pdf", help="the book's PDF, for the page images (default: looked for by name)")
    p.set_defaults(fn=cmd_prepare)

    p = sub.add_parser("witness", help="compare with a second text of the same work: clears flags where they agree, suggests where the OCR looks misread")
    p.add_argument("book")
    p.add_argument("texts", nargs="+", help="plain text files (lines starting with # are left out)")
    p.add_argument("--name", default="the second text", help="what to call it on the review page, e.g. Wikisource")
    p.add_argument("--proofreader", help="path to a proofreader checkout (as for lipi proof)")
    p.set_defaults(fn=cmd_witness)

    p = sub.add_parser("auto", help="auto-resolve the mechanical suspects (ASCII dandas, page numbers, running heads)")
    p.add_argument("book")
    p.add_argument("--undo", action="store_true", help="remove every auto decision")
    p.set_defaults(fn=cmd_auto)

    p = sub.add_parser("proof", help="proofreader word + metre checks, mapped onto the page (suggestions/proofreader.json)")
    p.add_argument("book")
    p.add_argument("--proofreader", help="path to a proofreader checkout (default $LIPI_PROOFREADER or this repository's proofreader/)")
    p.add_argument("--threshold", type=float, help="the proofreader's word-score threshold (default its own)")
    p.add_argument("--no-meter", action="store_true")
    p.set_defaults(fn=cmd_proof)

    p = sub.add_parser("publish", help="put a book on the shared review site (files, page images, decisions)")
    p.add_argument("book")
    p.add_argument("--no-images", action="store_true")
    p.add_argument("--no-decisions", action="store_true", help="don't share local decisions (e.g. lipi auto's)")
    p.add_argument("--force-images", action="store_true", help="upload page images even if already there")
    p.set_defaults(fn=cmd_publish)

    p = sub.add_parser("pull", help="bring the shared decisions into decisions.json")
    p.add_argument("book")
    p.set_defaults(fn=cmd_pull)

    p = sub.add_parser("reviewers", help="who may decide on the shared site (GitHub usernames)")
    p.add_argument("action", choices=("list", "add", "remove"))
    p.add_argument("names", nargs="*")
    p.add_argument("--editor", action="store_true", help="add as editor (same rights today; shown on the page)")
    p.set_defaults(fn=cmd_reviewers)

    p = sub.add_parser("suggest", help="add a proofreading pass's proposals (TSV) to suggestions/NAME.json")
    p.add_argument("book")
    p.add_argument("tsv")
    p.add_argument("--name", default="claude")
    p.add_argument("--source", default="claude", help="the kind shown on the review page")
    p.add_argument("--spot", action="store_true", help="single words were checked, not whole pages: don't count the pages as read")
    p.set_defaults(fn=cmd_suggest)

    p = sub.add_parser("accept", help="make decisions of a proofreading pass's certain verdicts (fix and ok; its doubts stay open)")
    p.add_argument("book")
    p.add_argument("--name", default="claude", help="which suggestions/NAME.json")
    p.add_argument("--undo", action="store_true", help="remove them again")
    p.set_defaults(fn=cmd_accept)

    p = sub.add_parser("info", help="summary of a book")
    p.add_argument("book")
    p.set_defaults(fn=cmd_info)

    p = sub.add_parser("verify", help="check the frozen raw files against raw/SHA256SUMS")
    p.add_argument("book")
    p.set_defaults(fn=cmd_verify)

    p = sub.add_parser("page", help="print one page with word ids (for a proofreading pass)")
    p.add_argument("book")
    p.add_argument("n", type=int)
    p.add_argument("--plain", action="store_true")
    p.set_defaults(fn=cmd_page)

    p = sub.add_parser("doctor", help="check tools and credentials")
    p.set_defaults(fn=cmd_doctor)

    a = ap.parse_args(argv)
    from .shared import SharedError
    from .vision import VisionError

    try:
        a.fn(a)
    except (SharedError, VisionError) as e:
        sys.exit(f"lipi {a.cmd}: {e}")


if __name__ == "__main__":
    main()
