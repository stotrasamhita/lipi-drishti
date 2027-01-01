"""What to do next with a book. After OCR the order is: auto, proof, sections, pages, then review or publish.

`lipi prepare` runs them all; every command of the chain ends by naming what is still to do (next_steps)."""

import shlex
from pathlib import Path

from .book import read_json

SITE = "https://stotrasamhita.github.io/lipi-drishti/"


def site_url(manifest):
    """The whole address of a published book."""
    page = {"spelling": "spelling.html"}.get(manifest.get("kind"), "")
    return f"{SITE}{page}?book={manifest['id']}"


def find_pdf(book, manifest=None):
    """The book's PDF, if a file of its name lies in the book folder, beside it, or in the current folder; else None.
    (`lipi pages` checks that it is the same file.)"""
    name = ((manifest or book.manifest()).get("pdf") or {}).get("name")
    return next((d / name for d in (book.root, book.root.parent, Path(".")) if name and (d / name).is_file()), None)


def missing_pages(book):
    """PDF pages with no image in pages/."""
    return [n for n in sorted(int(k) for k in book.manifest().get("pages") or {}) if not (book.pages_dir / f"{n:04d}.jpg").exists()]


def auto_left(book, ocr=None):
    """How many decisions `lipi auto` would add now."""
    from . import apply, auto

    ocr = ocr or read_json(book.ocr_path)
    dec = read_json(book.decisions_path) if book.decisions_path.exists() else apply.empty_decisions(ocr)
    return sum(auto.resolve(ocr, dec)[0].values())       # on the copy just read: nothing is written


def next_steps(book):
    """[(command, why)] still to do before reviewing, in order."""
    m = book.manifest()
    if m.get("kind") == "spelling" or not book.ocr_path.exists():
        return []
    b = shlex.quote(str(book.root))
    out = []
    n = auto_left(book)
    if n:
        out.append((f"lipi auto {b}", f"{n} mechanical flags (dandas, page numbers, running heads) can be settled"))
    if not (book.suggestions_dir / "proofreader.json").exists():
        out.append((f"lipi proof {b}", "checks words and metre against gold, and clears flags on words gold knows (a few minutes)"))
    if not book.sections_path.exists():
        out.append((f"lipi sections {b}", "finds the chapters or stotras (only if the book has them)"))
    gone = missing_pages(book)
    if gone:
        pdf = find_pdf(book, m)
        name = (m.get("pdf") or {}).get("name") or "BOOK.pdf"
        out.append((f"lipi pages {b}" + ("" if pdf else f" --pdf {shlex.quote(name)}"),
                    f"{len(gone)} page(s) have no image: reviewers would see no scan"))
    return out


def report(book):
    """Print what is still to do, or that the book is ready."""
    todo = next_steps(book)
    b = shlex.quote(str(book.root))
    if book.manifest().get("kind") == "spelling" or not book.ocr_path.exists():
        return
    if not todo:
        print(f"\nReady. Review here: lipi review {b}   or share it: lipi publish {b}")
        return
    print(f"\nNext (all at once: lipi prepare {b}):")
    for cmd, why in todo:
        print(f"  {cmd}\n      {why}")
