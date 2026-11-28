"""Turn raw Vision responses into the normalised layer (ocr.json.gz).

Page -> words (in Vision's reading order), each with its text, confidence, box, the
break that follows it and per-character confidences; lines and blocks group them.
Boxes are [x0, y0, x1, y1] as fractions of the page width/height, so they apply to a
page image at any resolution. Word ids are `p<page>.w<k>` (k from 1, reading order);
they are stable for a given raw file, and decisions refer to them.
"""

from . import OCR_SCHEMA

# Vision's TextAnnotation.DetectedBreak.BreakType -> the text that follows the word
BREAKS = {
    "SPACE": " ",
    "SURE_SPACE": " ",
    "EOL_SURE_SPACE": "\n",
    "LINE_BREAK": "\n",
    "HYPHEN": "-\n",
}


def _box(bp, width, height):
    if not bp:
        return None
    verts = bp.get("normalizedVertices")
    scale_x = scale_y = 1.0
    if not verts:
        verts = bp.get("vertices")
        if not verts or not width or not height:
            return None
        scale_x, scale_y = 1.0 / width, 1.0 / height
    # proto3 JSON leaves out zero coordinates
    xs = [v.get("x", 0) * scale_x for v in verts]
    ys = [v.get("y", 0) * scale_y for v in verts]

    def c(v):
        return round(min(1.0, max(0.0, v)), 5)

    return [c(min(xs)), c(min(ys)), c(max(xs)), c(max(ys))]


def _union(boxes):
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def _r(x, nd=3):
    return None if x is None else round(float(x), nd)


def page_text(resp):
    """Vision's own text for the page ('' if none)."""
    return (resp.get("fullTextAnnotation") or {}).get("text", "")


def normalise_page(n, resp):
    fta = resp.get("fullTextAnnotation") or {}
    vpages = fta.get("pages") or []
    out = {"n": n, "words": [], "lines": [], "blocks": []}
    if resp.get("error"):
        out["error"] = resp["error"].get("message") or str(resp["error"])
    if not vpages:
        return out
    vp = vpages[0]
    if len(vpages) > 1:
        out["warning"] = f"{len(vpages)} pages in one response; only the first is used"
    width, height = vp.get("width"), vp.get("height")
    out["width"], out["height"] = width, height
    langs = [l.get("languageCode") for l in (vp.get("property") or {}).get("detectedLanguages", []) if l.get("languageCode")]
    if langs:
        out["lang"] = langs
    if "confidence" in vp:
        out["c"] = _r(vp["confidence"])

    words, lines = out["words"], out["lines"]
    para_no = 0
    cur_line = []

    def close_line(block_no, p_no):
        if not cur_line:
            return
        lid = f"p{n}.l{len(lines) + 1}"
        for wi in cur_line:
            words[wi]["line"] = len(lines)
        lines.append({
            "id": lid,
            "box": _union(words[wi]["box"] for wi in cur_line),
            "w": [cur_line[0], cur_line[-1]],
            "block": block_no,
            "para": p_no,
        })
        cur_line.clear()

    for bi, block in enumerate(vp.get("blocks") or []):
        out["blocks"].append({
            "box": _box(block.get("boundingBox"), width, height),
            "type": block.get("blockType", "TEXT"),
            "c": _r(block.get("confidence")),
        })
        for para in block.get("paragraphs") or []:
            pw = para.get("words") or []
            for k, word in enumerate(pw):
                syms = word.get("symbols") or []
                t = "".join(s.get("text", "") for s in syms)
                bt = None
                if syms:
                    bt = ((syms[-1].get("property") or {}).get("detectedBreak") or {}).get("type")
                brk = BREAKS.get(bt, "")
                if k == len(pw) - 1 and not brk.endswith("\n"):
                    brk = "\n"  # a paragraph always ends its line
                w = {
                    "id": f"p{n}.w{len(words) + 1}",
                    "t": t,
                    "c": _r(word.get("confidence")),
                    "box": _box(word.get("boundingBox"), width, height),
                    "brk": brk,
                    "sy": [[s.get("text", ""), _r(s.get("confidence"))] for s in syms],
                }
                wl = [l.get("languageCode") for l in (word.get("property") or {}).get("detectedLanguages", [])]
                if wl and wl[0] and wl[0] not in (langs[:1] if langs else []):
                    w["l"] = wl[0]
                words.append(w)
                cur_line.append(len(words) - 1)
                if brk.endswith("\n"):
                    close_line(bi, para_no)
            close_line(bi, para_no)
            para_no += 1
    if words and words[-1]["brk"] == "\n":
        words[-1]["brk"] = ""  # Vision's page text has no line break after its last word
    return out


def words_text(page):
    return "".join(w["t"] + w["brk"] for w in page["words"])


def normalise_book(book):
    from .book import now, read_json

    m = book.manifest()
    pages = []
    for n, path in book.raw_pages().items():
        raw = read_json(path)
        resp = (raw.get("responses") or [{}])[0]
        p = normalise_page(n, resp)
        text = page_text(resp)
        if text and words_text(p) != text:
            p["text_differs"] = True
        pages.append(p)
    return {
        "schema": OCR_SCHEMA,
        "book": m["id"],
        "title": m.get("title"),
        "pdf": m.get("pdf"),
        "engine": m.get("engine"),
        "normalised": now(),
        "pages": pages,
    }


def old_format_page(n, text, digits=4):
    """One page exactly as concat_OCR_json_output.py printed it."""
    body = (text + "\n") if text else ""
    return f"\n\n### {n:0{digits}d}.json\n{body}\n###\n\n\n"


def write_ocr_txt(book, path=None, digits=4):
    from .book import read_json

    parts = []
    for n, p in book.raw_pages().items():
        resp = (read_json(p).get("responses") or [{}])[0]
        parts.append(old_format_page(n, page_text(resp), digits))
    path = path or book.ocr_txt_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(parts), encoding="utf-8")
    return path
