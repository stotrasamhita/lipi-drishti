"""Read page images with a Kraken model (Grantha print): the counterpart of vision.py, on this computer.

    page image -> black on white, straightened -> lines -> text with a place and a confidence for each letter
    -> raw/kraken/NNNN.json.gz

Raw page (`lipi-drishti/kraken@1`; boxes are pixels of the page image as given):
    {"schema", "page", "width", "height", "angle", "pitch",
     "lines": [{"box": [x0, y0, x1, y1],
                "words": [{"t": "𑌕𑍍𑌤", "box": [...], "sp": true,
                           "ch": [["𑌕", 0.99], ["𑍍", 0.61, [["", 0.3]]], ...],
                           "miss": [[1, "𑍍", 0.2], ...]}]}]}
`sp`: a space follows. A letter's third item holds the model's other choices for it, "" meaning no letter there.
`miss`: letters the model half saw and left out, [place in the word, letter, probability].
Dandas are words of their own, as in Vision's output. Nothing here corrects anything.

Kraken is only needed to read; the rest of lipi works without it.
"""

RAW_SCHEMA = "lipi-drishti/kraken@1"
DANDAS = "।॥"
ALT_MIN = 0.01  # other choices below this are not kept


def binarise(gray):
    """True where there is ink: darker than the paper around it."""
    import numpy as np
    from PIL import Image

    im = Image.fromarray(gray)
    small = im.resize((max(1, im.width // 48), max(1, im.height // 48)), Image.BOX)
    paper = np.asarray(small.resize(im.size, Image.BICUBIC), float)
    paper = np.maximum(paper, np.percentile(gray, 60) * 0.8)
    return gray < paper * 0.74


def skew(ink):
    """The angle (degrees) at which rows of text are sharpest."""
    import numpy as np
    from scipy import ndimage as nd

    small = nd.zoom(ink.astype(float), 0.25, order=1)
    best = (-1.0, 0.0)
    for d in np.arange(-3, 3.01, 0.25):
        rows = nd.rotate(small, d, reshape=False, order=1).sum(1)
        best = max(best, (float(np.var(np.diff(rows))), float(d)), key=lambda t: t[0])
    return best[1]


def line_pitch(rows, lo, hi):
    """Distance between lines: the first strong repeat of the row profile."""
    import numpy as np

    r = rows - rows.mean()
    ac = np.correlate(r, r, "full")[len(r) - 1:]
    hi = min(hi, len(ac) - 2)
    peaks = [(ac[k], k) for k in range(lo, hi) if ac[k] >= ac[k - 1] and ac[k] >= ac[k + 1]]
    if not peaks:
        return None
    top = max(peaks)[0]
    return min(k for v, k in peaks if v > 0.6 * top)


def find_lines(ink, dpi=300):
    """[(y of the line's middle, [component slices and labels])], and the pitch."""
    import numpy as np
    from scipy import ndimage as nd

    H, W = ink.shape
    lab, n = nd.label(ink, np.ones((3, 3)))
    comps = []
    for i, s in enumerate(nd.find_objects(lab), 1):
        h, w = s[0].stop - s[0].start, s[1].stop - s[1].start
        if h * w < 20 * (dpi / 300) ** 2 or h > 0.6 * dpi or w > 1.8 * dpi or (w > 12 * h and w > 0.4 * dpi):
            continue  # specks, pictures, rules
        if s[1].stop < W * 0.03 or s[1].start > W * 0.985:
            continue  # the scan's edge
        comps.append((i, s))
    rows = np.zeros(H)
    for i, s in comps:
        rows[s[0]] += (lab[s] == i).sum(1)
    if not rows.any():
        return [], lab, None
    pitch = line_pitch(nd.gaussian_filter1d(rows, 3), int(0.12 * dpi), int(0.6 * dpi)) or 0.28 * dpi
    prof = nd.gaussian_filter1d(rows, pitch * 0.11)
    strong = np.percentile(prof, 95)
    ys = []
    for y in np.argsort(-prof):
        if prof[y] < 0.10 * strong:
            break
        if all(abs(y - z) > 0.62 * pitch for z in ys):
            ys.append(int(y))
    ys.sort()
    # a row of hanging letters sits close under a much stronger line
    ys = np.array([y for y in ys if not any(0 < y - z < 0.85 * pitch and prof[y] < 0.5 * prof[z] for z in ys)])
    own = {}
    for i, s in comps:
        mid = (s[0].start + s[0].stop) / 2
        k = int(np.argmin(abs(ys - (mid - pitch * 0.06))))
        if abs(ys[k] - mid) < 0.95 * pitch:
            own.setdefault(k, []).append((i, s))
    return [(int(ys[k]), own[k]) for k in sorted(own)], lab, float(pitch)


def cut(lab, parts, pad=6):
    """(line image as ink, x0, y0): only this line's own pieces, so neighbours do not intrude."""
    import numpy as np

    y0, y1 = min(s[0].start for _, s in parts), max(s[0].stop for _, s in parts)
    x0, x1 = min(s[1].start for _, s in parts), max(s[1].stop for _, s in parts)
    out = np.zeros((y1 - y0, x1 - x0), bool)
    for i, s in parts:
        out[s[0].start - y0:s[0].stop - y0, s[1].start - x0:s[1].stop - x0] |= lab[s] == i
    return np.pad(out, pad), x0 - pad, y0 - pad


def decode(probs, letters):
    """Greedy CTC reading of a (classes, steps) table, blank first:
    [(letter, probability, step, [(other letter or "", probability)])], [(after letter k, letter, probability, step)]"""
    import numpy as np

    best = probs.argmax(0)
    out, missed, t, T = [], [], 0, probs.shape[1]
    while t < T:
        u = t
        while u < T and best[u] == best[t]:
            u += 1
        seg = probs[:, t:u]
        if best[t]:
            top = seg.max(1)
            k = int(seg[best[t]].argmax())
            alts = [(letters.get(int(c), ""), round(float(top[c] if c else seg[0, k]), 3))
                    for c in np.argsort(-top)[:6] if c != best[t]]
            out.append((letters.get(int(best[t]), ""), round(float(top[best[t]]), 3), t + k,
                        [a for a in alts if a[1] >= ALT_MIN]))
        else:
            top = seg[1:].max(1)
            c = int(top.argmax()) + 1
            near = {x for x in (int(best[t - 1]) if t else 0, int(best[u]) if u < T else 0) if x}
            if top[c - 1] >= ALT_MIN and c not in near:  # a letter beside itself is only its blurred edge
                missed.append((len(out), letters.get(c, ""), round(float(top[c - 1]), 3), t + int(seg[c].argmax())))
        t = u
    return out, missed


def to_words(chars):
    """Split at spaces, and dandas off: [(first, last + 1, space follows)] over chars, never empty."""
    spans, k = [], 0
    while k < len(chars):
        if chars[k][0].isspace():
            k += 1
            continue
        a, d = k, chars[k][0] in DANDAS
        while k < len(chars) and not chars[k][0].isspace() and (chars[k][0] in DANDAS) == d:
            k += 1
        spans.append((a, k, k < len(chars) and chars[k][0].isspace()))
    return spans


def _gap(blank, lo, hi):
    """Middle of the widest blank run between two places, else the place half way."""
    lo, hi = int(max(0, lo)), int(min(len(blank), hi))
    best, start = (0, (lo + hi) // 2), None
    for x in range(lo, hi + 1):
        if x < hi and blank[x]:
            start = x if start is None else start
        elif start is not None:
            best, start = max(best, (x - start, (x + start) // 2)), None
    return best[1]


def page_lines(gray, dpi=300):
    """The page straightened and its lines cut out: (angle, pitch, back, [(line as ink, x0, y0)]).
    `back` turns a box on the straightened page into one on the page as given."""
    import numpy as np
    from scipy import ndimage as nd

    H, W = gray.shape
    ink = binarise(gray)
    angle = skew(ink)
    if angle:
        ink = nd.rotate(ink.astype(np.uint8) * 255, angle, reshape=False, order=1) > 128
    c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
    cy, cx = (H - 1) / 2, (W - 1) / 2

    def back(x0, y0, x1, y1):
        pts = [(c * (y - cy) + s * (x - cx) + cy, -s * (y - cy) + c * (x - cx) + cx) for x in (x0, x1) for y in (y0, y1)]
        # the mean of the slanted corners keeps a long line's box from growing tall
        ys, xs = sorted(p[0] for p in pts), sorted(p[1] for p in pts)
        box = (sum(xs[:2]) / 2, sum(ys[:2]) / 2, sum(xs[2:]) / 2, sum(ys[2:]) / 2)
        return [int(round(min(max(v, 0), m))) for v, m in zip(box, (W, H, W, H))]

    lines, lab, pitch = find_lines(ink, dpi)
    cuts = [cut(lab, parts) for _, parts in lines]
    return angle, pitch, back, [x for x in cuts if x[0].shape[1] >= 0.06 * dpi and x[0].shape[0] >= 0.04 * dpi]


def line_box(back, img, x0, y0):
    return back(x0 + 6, y0 + 6, x0 + img.shape[1] - 6, y0 + img.shape[0] - 6)


class Reader:
    def __init__(self, model):
        try:
            from kraken.configs import RecognitionInferenceConfig
            from kraken.tasks import RecognitionTaskModel
        except ImportError as e:
            raise SystemExit("reading needs Kraken: pip install 'kraken>=7.3' (its own environment is safest)") from e
        self.model = RecognitionTaskModel.load_model(str(model))
        self.config = RecognitionInferenceConfig(return_logits=True)
        self.letters = {v[0]: k for k, v in self.model.net.codec.c2l.items() if len(v) == 1}

    def line(self, ink):
        """The table of probabilities for one line, and the width in pixels of one of its steps."""
        import numpy as np
        from kraken.containers import BBoxLine, Segmentation
        from PIL import Image

        im = Image.fromarray(np.where(ink, 0, 255).astype("uint8"))
        seg = Segmentation(type="bbox", imagename="line", text_direction="horizontal-lr", script_detection=False,
                           lines=[BBoxLine(id="l", bbox=(0, 0, im.width, im.height))])
        rec = next(iter(self.model.predict(im, seg, self.config)))
        if rec.logits is None:
            return None, []
        p = np.asarray(rec.logits.cpu() if hasattr(rec.logits, "cpu") else rec.logits, float)  # on a GPU machine it is on the card
        p = p.reshape(p.shape[-2], p.shape[-1])
        if not (p.min() >= 0 and abs(p.sum(0).mean() - 1) < 0.01):
            p = np.exp(p - p.max(0))
            p /= p.sum(0)
        return p, [(c, (min(q[0] for q in x) + max(q[0] for q in x)) / 2) for c, x in zip(rec.prediction, rec.cuts)]

    def page(self, n, gray, dpi=300):
        import numpy as np

        H, W = gray.shape
        angle, pitch, back, lines = page_lines(gray, dpi)
        out = {"schema": RAW_SCHEMA, "page": n, "width": W, "height": H, "angle": round(angle, 2),
               "pitch": pitch and round(pitch, 1), "lines": []}
        for img, x0, y0 in lines:
            probs, places = self.line(img)
            if probs is None:
                continue
            chars, missed = decode(probs, self.letters)
            if [ch[0] for ch in chars] != [p[0] for p in places]:
                raise RuntimeError(f"page {n}: this decoding and Kraken's own differ")
            spans = to_words(chars)
            if not spans:
                continue
            blank = ~img.any(0)
            xs = [p[1] for p in places]
            edges = [0] + [_gap(blank, xs[a[1] - 1], xs[b[0]]) for a, b in zip(spans, spans[1:])] + [img.shape[1]]
            words = []
            for (a, b, sp), l, r in zip(spans, edges, edges[1:]):
                sub = img[:, l:r]
                cols, rows = np.where(sub.any(0))[0], np.where(sub.any(1))[0]
                if len(cols):
                    box = back(x0 + l + cols[0], y0 + rows[0], x0 + l + cols[-1] + 1, y0 + rows[-1] + 1)
                else:
                    box = back(x0 + l, y0, x0 + r, y0 + img.shape[0])
                w = {"t": "".join(ch[0] for ch in chars[a:b]), "box": box, "sp": sp,
                     "ch": [[ch[0], ch[1]] + ([[list(x) for x in ch[3]]] if ch[3] else []) for ch in chars[a:b]]}
                miss = [[m[0] - a, m[1], m[2]] for m in missed if a <= m[0] <= b and m[1] and (m[0] > a or a == 0) and
                        (m[0] < b or b == len(chars) or chars[b][0].isspace())]
                if miss:
                    w["miss"] = miss
                words.append(w)
            out["lines"].append({"box": line_box(back, img, x0, y0), "words": words})
        return out


def render(pdf, n, dpi=300):
    """One PDF page as a gray image."""
    import io
    import subprocess

    import numpy as np
    from PIL import Image

    r = subprocess.run(["pdftoppm", "-f", str(n), "-l", str(n), "-r", str(dpi), "-gray", str(pdf)], check=True, capture_output=True)
    return np.array(Image.open(io.BytesIO(r.stdout)).convert("L"))


def run(book, pdf, model, pages, dpi=300, log=print):
    """Read the pages not yet read. Returns {page: "ok" or the error}."""
    from .book import sha256_file, write_json

    m = book.manifest()
    status = {}
    todo = [n for n in pages if not book.raw_page_path(n).exists()]
    if not todo:
        return status
    reader = Reader(model)
    for n in todo:
        try:
            page = reader.page(n, render(pdf, n, dpi), dpi)
        except Exception as e:  # one bad page must not stop a book
            status[n] = f"{type(e).__name__}: {e}"
            log(f"page {n}: {status[n]}")
            continue
        write_json(book.raw_page_path(n), page, indent=None)
        m["pages"][str(n)] = {"via": f"image:{dpi}dpi", "model": sha256_file(model)[:16]}
        book.save_manifest(m)
        status[n] = "ok"
        log(f"page {n}: {len(page['lines'])} lines")
    return status
