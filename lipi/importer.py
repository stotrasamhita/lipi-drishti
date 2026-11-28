"""Import Vision output from earlier runs (the asyncBatchAnnotate files written to GCS by
batch_OCR.sh / retrieve_and_process_OCR.sh), so old books need not be OCR'd again.

Accepts directories or files of `output-1-to-1.json`, `0001.json`, ...: each holds
{"inputConfig": ..., "responses": [page responses with context.pageNumber]}. Several
directories (a PDF that was split into parts) are numbered on continuously, in the
order given, as merge_ocr_outputs.py did.
"""

import json
import re
from pathlib import Path


def _files(src):
    src = Path(src)
    if src.is_file():
        return [src]
    fs = [p for p in src.iterdir() if p.suffix == ".json"]

    def key(p):
        nums = [int(x) for x in re.findall(r"\d+", p.stem)]
        return nums or [0]

    return sorted(fs, key=key)


def collect(sources):
    """Yield (absolute page number, response, origin) over all sources in order."""
    offset = 0
    for src in sources:
        pages = []
        for f in _files(src):
            obj = json.loads(Path(f).read_text(encoding="utf-8"))
            resps = obj.get("responses")
            if resps is None:
                raise ValueError(f"{f}: no 'responses' (not a Vision output file)")
            for k, r in enumerate(resps):
                rel = (r.get("context") or {}).get("pageNumber")
                if rel is None:
                    m = re.findall(r"\d+", Path(f).stem)
                    rel = int(m[0]) + k if m else len(pages) + 1
                pages.append((int(rel), r, f"{Path(f).name}"))
        pages.sort(key=lambda x: x[0])
        seen = set()
        for rel, r, origin in pages:
            if rel in seen:
                raise ValueError(f"{src}: page {rel} appears twice")
            seen.add(rel)
            n = offset + rel
            r = dict(r)
            ctx = dict(r.get("context") or {})
            if offset:
                ctx["partPageNumber"] = rel
            ctx["pageNumber"] = n
            r["context"] = ctx
            yield n, r, f"{Path(src).name}/{origin}"
        offset += max(seen) if seen else 0
