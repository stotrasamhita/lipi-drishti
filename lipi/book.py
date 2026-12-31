"""A book directory: the frozen raw OCR and everything derived from it.

    BOOK/
      manifest.json          what was OCR'd, how, when (and the PDF's sha256)
      raw/vision/0001.json.gz  the engine's response for each PDF page, exactly as returned  (frozen)
      raw/kraken/0001.json.gz  the same for a book read with a Kraken model (`lipi read`), in place of raw/vision/
      raw/bodhan/0001.json.gz  a second reading of the same lines with a Bodhan model (`lipi read --bodhan`)  (frozen)
      raw/SHA256SUMS         checksums of the raw pages, written when the run is complete  (frozen)
      raw/ocr.txt            the engine's own page text, in the old `### 0001.json` format
      ocr.json.gz            normalised pages -> lines -> words with boxes and confidences
      suspects.json          flagged words (regenerable: `lipi suspects`)
      suggestions/*.json     proposed corrections from a proofreading pass (same item format)
      decisions.json         the editor's decisions (the work; never regenerated)
      clean.txt              raw + decisions (`lipi apply`)
      corrections.tsv        every applied change
      pages/                 rendered page images (not committed)

A spelling book (manifest "kind": "spelling") has no OCR: rounds/<ROUND>.json hold word-spelling
rows made elsewhere, reviewed on review/spelling.html; text/<vol>.json.gz is the text itself, read and
corrected block by block on review/text.html; decisions.json holds both kinds of decision.
"""

import datetime
import gzip
import hashlib
import json
import os
from pathlib import Path

from . import BOOK_SCHEMA


def sha256_file(path, bufsize=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(bufsize)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def read_json(path):
    path = Path(path)
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def write_json(path, obj, indent=1):
    """Write atomically (tmp + rename). .gz paths are gzipped with a fixed mtime (reproducible)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    data = json.dumps(obj, ensure_ascii=False, indent=indent).encode("utf-8") + b"\n"
    if path.suffix == ".gz":
        with open(tmp, "wb") as raw:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
                gz.write(data)
    else:
        tmp.write_bytes(data)
    os.replace(tmp, path)


class Book:
    def __init__(self, root):
        self.root = Path(root)

    # paths
    @property
    def manifest_path(self):
        return self.root / "manifest.json"

    @property
    def raw_dir(self):
        """Where the engine's own pages are: raw/kraken for a book read with Kraken, else raw/vision."""
        kraken = self.manifest_path.exists() and (self.manifest().get("engine") or {}).get("name") == "kraken"
        return self.root / "raw" / ("kraken" if kraken else "vision")

    @property
    def sums_path(self):
        return self.root / "raw" / "SHA256SUMS"

    @property
    def ocr_path(self):
        return self.root / "ocr.json.gz"

    @property
    def ocr_txt_path(self):
        return self.root / "raw" / "ocr.txt"

    @property
    def suspects_path(self):
        return self.root / "suspects.json"

    @property
    def decisions_path(self):
        return self.root / "decisions.json"

    @property
    def sections_path(self):
        return self.root / "sections.json"

    @property
    def suggestions_dir(self):
        return self.root / "suggestions"

    @property
    def rounds_dir(self):
        return self.root / "rounds"   # a spelling book's review rounds (no OCR)

    @property
    def text_dir(self):
        return self.root / "text"     # a spelling book's text, one <vol>.json.gz per volume

    @property
    def pages_dir(self):
        return self.root / "pages"

    def raw_page_path(self, n):
        return self.raw_dir / f"{n:04d}.json.gz"

    def bodhan_page_path(self, n):
        return self.root / "raw" / "bodhan" / f"{n:04d}.json.gz"

    # manifest
    def exists(self):
        return self.manifest_path.exists()

    def manifest(self):
        return read_json(self.manifest_path)

    def save_manifest(self, m):
        write_json(self.manifest_path, m)

    @property
    def frozen(self):
        return self.sums_path.exists()

    def raw_pages(self):
        """{page number: path} of the raw responses present."""
        out = {}
        d = self.raw_dir
        if d.exists():
            for p in d.glob("*.json.gz"):
                stem = p.name[: -len(".json.gz")]
                if stem.isdigit():
                    out[int(stem)] = p
        return dict(sorted(out.items()))

    def _all_raw(self):
        """Every raw file, a second reading's included."""
        second = self.root / "raw" / "bodhan"
        return list(self.raw_pages().values()) + (sorted(second.glob("*.json.gz")) if second.exists() else [])

    def freeze(self):
        lines = []
        for p in self._all_raw():
            lines.append(f"{sha256_file(p)}  {p.parent.name}/{p.name}")
        self.sums_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        m = self.manifest()
        m["frozen"] = now()
        self.save_manifest(m)

    def verify(self):
        """Return a list of problems with the frozen raw files ([] = all good)."""
        if not self.frozen:
            return ["not frozen yet (raw/SHA256SUMS missing)"]
        problems = []
        listed = set()
        for line in self.sums_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            digest, rel = line.split("  ", 1)
            listed.add(rel)
            p = self.root / "raw" / rel
            if not p.exists():
                problems.append(f"missing: raw/{rel}")
            elif sha256_file(p) != digest:
                problems.append(f"changed: raw/{rel}")
        for p in self._all_raw():
            if f"{p.parent.name}/{p.name}" not in listed:
                problems.append(f"not in SHA256SUMS: raw/{p.parent.name}/{p.name}")
        return problems


def new_manifest(book_id, pdf_path=None, pages=None, engine=None, title=None):
    m = {
        "schema": BOOK_SCHEMA,
        "id": book_id,
        "title": title or book_id,
        "created": now(),
        "pdf": None,
        "engine": engine or {},
        "pages": {},
        "frozen": None,
    }
    if pdf_path:
        pdf_path = Path(pdf_path)
        m["pdf"] = {
            "name": pdf_path.name,
            "sha256": sha256_file(pdf_path),
            "bytes": pdf_path.stat().st_size,
            "pages": pages,
        }
    return m
