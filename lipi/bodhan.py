"""Read the lines Kraken found a second time, with a Bodhan model (IndicBlockOCR, tuned on Grantha print; writes Devanagari).

    page image -> the same lines as lipi/kraken.py -> text with a probability for each letter -> raw/bodhan/NNNN.json.gz

Raw page (`lipi-drishti/bodhan@1`), one entry for each line of the page's raw/kraken file, in its order:
    {"schema", "page", "lines": [{"t": "रामः क्त॥", "p": [0.99, ...]}]}
`p`: the probability of each character of `t`. `t` is "" where the model wrote nothing.

Bodhan makes fewer mistakes than Kraken and reads svaras, but does not say where on the page a letter is, and now and then
leaves out part of a line. So Kraken gives the places, and `combine` sets the two readings side by side.
torch and transformers are only needed to read; the rest of lipi works without them.
"""

import difflib

from .kraken import DANDAS

RAW_SCHEMA = "lipi-drishti/bodhan@1"
PROMPT = ("Transcribe the text in this image. Write any mathematical expressions in LaTeX, "
          "using $...$ for inline math and $$...$$ for display equations.")  # the words the model was trained with
MIN_AREA, MAX_AREA = 256 ** 2, 1536 ** 2
SVARAS = "॒॑᳚"  # Kraken's models have not learned these
SHORT, LONG = 0.6, 1.6  # a reading outside these shares of Kraken's length has lost its place


def line_image(im, margin=12):
    """A line as the model expects it: a white margin, and an area within its limits."""
    from PIL import Image

    c = Image.new("L", (im.width + 2 * margin, im.height + 2 * margin), 255)
    c.paste(im, (margin, margin))
    area = c.width * c.height
    k = (MIN_AREA / area) ** 0.5 if area < MIN_AREA else (MAX_AREA / area) ** 0.5 if area > MAX_AREA else 1
    if k != 1:
        c = c.resize((max(1, round(c.width * k)), max(1, round(c.height * k))), Image.LANCZOS)
    return c.convert("RGB")


def tidy(text, probs):
    """NFC, single spaces, none at the ends; the probabilities kept in step."""
    import unicodedata

    out, p = [], []
    for c, q in zip(text.replace("\u2581", " "), probs):
        if c.isspace():
            if out and out[-1] != " ":
                out.append(" ")
                p.append(q)
            continue
        out.append(c)
        p.append(q)
    if out and out[-1] == " ":
        out.pop()
        p.pop()
    t = "".join(out)
    n = unicodedata.normalize("NFC", t)
    if n != t:
        q = []
        for tag, a, b, c, d in difflib.SequenceMatcher(None, t, n, autojunk=False).get_opcodes():
            q += p[a:b] if tag == "equal" else [min(p[a:b] or [1.0])] * (d - c)
        p = q
    return n, [round(float(x), 3) for x in p]


class Reader:
    def __init__(self, model, device=None):
        try:
            import torch
            from transformers import AutoModelForImageTextToText, AutoProcessor, PreTrainedTokenizerFast
        except ImportError as e:
            raise SystemExit("the second reading needs torch, torchvision, transformers and pillow") from e
        self.torch = torch
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        gpu = self.device.startswith("cuda")
        self.batch = 16 if gpu else 4
        self.proc = AutoProcessor.from_pretrained(str(model))
        # transformers 5 puts Qwen's tokenizer rules on Bodhan's vocabulary, which breaks Indic letters: read its own file
        tok = PreTrainedTokenizerFast(tokenizer_file=f"{model}/tokenizer.json", eos_token="<|im_end|>", pad_token="<|endoftext|>",
                                      unk_token="<unk>", clean_up_tokenization_spaces=False)
        tok.chat_template = self.proc.chat_template or self.proc.tokenizer.chat_template
        tok.padding_side = "left"
        self.proc.tokenizer = self.tok = tok
        self.prompt = self.proc.apply_chat_template(
            [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": PROMPT}]}], add_generation_prompt=True, tokenize=False)
        self.model = AutoModelForImageTextToText.from_pretrained(
            str(model), dtype=torch.bfloat16 if gpu else torch.float32, attn_implementation="sdpa").to(self.device).eval()

    def lines(self, images):
        """[(text, [probability of each character])] for line images (dark on white)."""
        out = [None] * len(images)
        order = sorted(range(len(images)), key=lambda i: images[i].width * images[i].height)  # like sizes together
        for i in range(0, len(order), self.batch):
            part = order[i:i + self.batch]
            for k, r in zip(part, self._batch([line_image(images[k]) for k in part])):
                out[k] = r
        return out

    def _batch(self, images):
        torch, tok, seen = self.torch, self.tok, []

        def note(ids, scores):  # greedy reading: the best letter's probability at each step
            seen.append(torch.softmax(scores.float(), -1).max(-1).values.cpu())
            return scores

        x = self.proc(text=[self.prompt] * len(images), images=images, padding=True, return_tensors="pt").to(self.device)
        with torch.inference_mode(), torch.autocast(self.device.split(":")[0], dtype=torch.bfloat16, enabled=self.device != "cpu"):
            o = self.model.generate(**x, max_new_tokens=256, do_sample=False, use_cache=True, logits_processor=[note],
                                    eos_token_id=tok.eos_token_id, pad_token_id=tok.pad_token_id)
        out = []
        for row, ids in enumerate(o[:, x["input_ids"].shape[1]:].tolist()):
            ids = ids[:ids.index(tok.eos_token_id)] if tok.eos_token_id in ids else ids
            text, probs = "", []
            for k in range(len(ids)):  # which characters each step added
                t = tok.decode(ids[:k + 1], skip_special_tokens=True).rstrip("\ufffd")
                probs += [float(seen[k][row])] * (len(t) - len(probs))
                text = t
            out.append(tidy(text, probs[:len(text)]))
        return out


def plain(s):
    """Without svaras and spaces: what the two readings are compared on."""
    return "".join(c for c in s if c not in SVARAS and not c.isspace())


def combine(line, read):
    """One line of a raw/kraken page and Bodhan's reading of it -> words in Bodhan's text at Kraken's places:
    [{"t", "ch": [[letter, probability]], "box", "sp", "k": [Kraken's reading, its weakest probability]}], `k` only where the
    letters differ. None if Bodhan's reading is empty, or far shorter or longer than Kraken's: it cannot be trusted then."""
    from .kraken import to_words
    from .normalize import to_devanagari

    text, probs = read["t"], read["p"]
    K = [(d, c[1], w["box"][0] + (w["box"][2] - w["box"][0]) * i / len(w["ch"]),
          w["box"][0] + (w["box"][2] - w["box"][0]) * (i + 1) / len(w["ch"]), w["box"][1], w["box"][3])
         for w in line["words"] for i, c in enumerate(w["ch"]) for d in to_devanagari(c[0]) if d not in SVARAS]
    spans = to_words([(c,) for c in text])
    B = [(c, s) for s, (a, b, _) in enumerate(spans) for c in text[a:b] if c not in SVARAS]
    if not B or not SHORT * len(K) <= len(B) <= max(LONG * len(K), len(K) + 3):
        return None
    mine = [[] for _ in spans]  # Kraken's letters for each word
    for tag, a, b, c, d in difflib.SequenceMatcher(None, [k[0] for k in K], [x[0] for x in B], autojunk=False).get_opcodes():
        for i in range(a, b):
            j = c + (i - a) * (d - c) // (b - a) if d > c else max(c - 1, 0)  # a letter only Kraken has goes with the word before
            mine[B[j][1]].append(K[i])
    out = []
    for (a, b, sp), ks in zip(spans, mine):
        w = {"t": text[a:b], "ch": [[c, p] for c, p in zip(text[a:b], probs[a:b])], "sp": sp, "box": None}
        if ks:
            w["box"] = [round(min(k[2] for k in ks)), min(k[4] for k in ks), round(max(k[3] for k in ks)), max(k[5] for k in ks)]
        k = "".join(k[0] for k in ks)
        if k != plain(w["t"]):
            w["k"] = [k, min((k[1] for k in ks), default=0.0)]
        out.append(w)
    for i, w in enumerate(out):  # a word Kraken did not see at all lies between its neighbours
        if w["box"] is None:
            x0 = out[i - 1]["box"][2] if i else line["box"][0]
            x1 = next((v["box"][0] for v in out[i + 1:] if v["box"]), line["box"][2])
            w["box"] = [min(x0, x1), line["box"][1], max(x0, x1), line["box"][3]]
    return out


def lines_of(gray, page, dpi=300):
    """The images of the lines in a raw/kraken page, found again on the page image."""
    import numpy as np
    from PIL import Image

    from .kraken import line_box, page_lines

    _, _, back, lines = page_lines(gray, dpi)
    found = [(line_box(back, *x), x[0]) for x in lines]
    out = []
    for line in page["lines"]:
        off, img = min(((max(abs(a - b) for a, b in zip(box, line["box"])), i) for i, (box, _) in enumerate(found)), default=(99, None))
        if off > 3:
            raise RuntimeError("the lines on this page are not the ones Kraken read (another PDF, or another resolution?)")
        out.append(Image.fromarray(np.where(found[img][1][6:-6, 6:-6], 0, 255).astype("uint8")))
    return out


def model_id(model):
    """sha256 of the model's weights."""
    from pathlib import Path

    from .book import sha256_file

    return sha256_file(Path(model) / "model.safetensors")


def run(book, pdf, model, log=print):
    """Read again every page Kraken has read and Bodhan has not. Returns {page: "ok" or the error}."""
    from .book import read_json, write_json
    from .kraken import render

    todo = [n for n in book.raw_pages() if not book.bodhan_page_path(n).exists()]
    if not todo:
        return {}
    dpi, reader, status = book.manifest()["engine"]["dpi"], Reader(model), {}
    log(f"second reading on {reader.device}")
    for n in todo:
        try:
            images = lines_of(render(pdf, n, dpi), read_json(book.raw_page_path(n)), dpi)
            lines = [{"t": t, "p": p} for t, p in reader.lines(images)]
        except Exception as e:  # one bad page must not stop a book
            status[n] = f"{type(e).__name__}: {e}"
            log(f"page {n}: {status[n]}")
            continue
        write_json(book.bodhan_page_path(n), {"schema": RAW_SCHEMA, "page": n, "lines": lines}, indent=None)
        status[n] = "ok"
        log(f"page {n}: {len(lines)} lines read again")
    return status
