"""Flag OCR suspects in ocr.json. Every check is catalogued in docs/SUSPECTS.md.

An item is a span of consecutive words on one page, with the reasons it was flagged,
a score (higher = look first) and suggested replacements (possibly none). Items from
different checks on the same span are merged. Nothing here changes the text.
"""

import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from . import SUSPECTS_SCHEMA

DATA = Path(__file__).resolve().parent.parent / "data"

DEVA = re.compile(r"[ऀ-ॿ꣠-ꣿ]")
LATIN = re.compile(r"[A-Za-z]")
DEVA_DIGIT = re.compile(r"[०-९]")
ASCII_DIGIT = re.compile(r"[0-9]")
OTHER_INDIC = re.compile(r"[ঀ-෿]")  # Bengali .. Sinhala

VIRAMA = "्"
NUKTA = "़"
VOWEL_SIGNS = set(chr(c) for c in range(0x093E, 0x094D)) | {"ॢ", "ॣ", "ॕ", "ॖ", "ॗ"}
MODIFIERS = {"ँ", "ं", "ः"}  # candrabindu, anusvara, visarga
NOT_SANSKRIT = {
    "ॅ": "candra e (ॅ)", "ॉ": "candra o (ॉ)", "ॆ": "short e (ॆ)", "ॊ": "short o (ॊ)",
    "ऑ": "candra O (ऑ)", "ऍ": "candra E (ऍ)", "ऎ": "short E (ऎ)", "ऒ": "short O (ऒ)",
    "ऱ": "ऱ", "ऴ": "ऴ", NUKTA: "nukta (़)",
}
VEDIC_ACCENTS = {"॑": "udātta (॑)", "॒": "anudātta (॒)", "᳚": "double svarita"}
INVISIBLE = {"​", "‌", "‍", "﻿", "­"}


def load_confusions(path=None):
    path = Path(path) if path else DATA / "confusions.tsv"
    rules = []
    for ln, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        cols = line.split("\t")
        if len(cols) < 3:
            raise ValueError(f"{path}:{ln}: need pattern, replacement, weight")
        pat, rep, weight = cols[0], cols[1], float(cols[2])
        note = cols[3] if len(cols) > 3 else ""
        src = cols[4] if len(cols) > 4 else ""
        kind = cols[5].strip() if len(cols) > 5 and cols[5].strip() else "confusion"
        rules.append({
            "re": re.compile(pat), "pattern": pat, "rep": rep, "weight": weight,
            "note": note, "source": src, "kind": kind, "deva": bool(DEVA.search(pat)),
        })
    return rules


class Collector:
    def __init__(self):
        self.items = {}

    def add(self, page, words, kind, score, reason, suggest=None, text=None):
        key = (page["n"], tuple(words))
        it = self.items.get(key)
        if it is None:
            it = self.items[key] = {
                "page": page["n"],
                "words": [page["words"][i]["id"] for i in words],
                "text": text if text is not None else span_text(page, words),
                "kinds": [],
                "score": 0.0,
                "reasons": [],
                "suggest": [],
            }
        if kind not in it["kinds"]:
            it["kinds"].append(kind)
        it["score"] = round(it["score"] + score, 2)
        it["reasons"].append(reason)
        for s in suggest or []:
            if s not in it["suggest"] and s != it["text"]:
                it["suggest"].append(s)

    def result(self):
        out = sorted(self.items.values(), key=lambda it: (it["page"], _wnum(it["words"][0])))
        for it in out:
            it["id"] = it["words"][0] if len(it["words"]) == 1 else f"{it['words'][0]}-{_wnum(it['words'][-1])}"
        return out


def _wnum(wid):
    return int(wid.rsplit(".w", 1)[1])


def span_text(page, idx):
    ws = [page["words"][i] for i in idx]
    return "".join(w["t"] + w["brk"] for w in ws[:-1]) + ws[-1]["t"]


LINE_HYPHEN = re.compile(r"(?<=[\u0900-\u0963\u0970-\u097F])[-–—]$")


def unhyphen(text, brk, last=False):
    """The first half of a word broken at a line end, without its hyphen; None if it is not one.

    Vision seldom marks the break (HYPHEN, brk "-\\n"); usually the hyphen is just the word's last
    character. `last`: the word ends its page, where the break after it is empty."""
    if brk == "-\n":
        return text
    if (brk.endswith("\n") or last) and LINE_HYPHEN.search(text):
        return text[:-1]
    return None


def whole_words(page):
    """[(text, [word indices])]: the page's words, those broken at a line end joined. A half whose
    other half is on the next page is left out."""
    ws, out, k = page["words"], [], 0
    while k < len(ws):
        text, idx, half = "", [], True
        while half and k < len(ws):
            head = unhyphen(ws[k]["t"], ws[k]["brk"], last=k == len(ws) - 1)
            half = head is not None
            text += head if half else ws[k]["t"]
            idx.append(k)
            k += 1
        if not half:
            out.append((text, idx))
    return out


def page_is_deva(page):
    letters = "".join(w["t"] for w in page["words"])
    d = len(DEVA.findall(letters))
    l = len(LATIN.findall(letters))
    return d > 0 and d >= l


# ---------------------------------------------------------------- checks

def check_confidence(page, col, word_min=0.60, sym_min=0.40):
    for i, w in enumerate(page["words"]):
        c = w.get("c")
        weak = [(k, s) for k, s in enumerate(w.get("sy") or []) if s[1] is not None and s[1] < sym_min]
        if c is not None and c < word_min:
            col.add(page, [i], "conf", round((word_min - c) * 25 + 1, 2), f"word confidence {c:.2f}")
        if weak and len(weak) < len(w.get("sy") or []):  # all weak = just the word confidence again
            chars = ", ".join(f"{s[0]!r} {s[1]:.2f}" for _, s in weak[:4])
            col.add(page, [i], "conf", 1 + len(weak), f"weak character(s): {chars}")


def check_second_choice(page, col, alt_min=0.10, miss_min=0.15):
    """The reader's own other choices (Kraken only): a letter it nearly read instead, or half saw and left out.
    No suggestion here: `lipi proof` weighs the choices together against gold."""
    for i, w in enumerate(page["words"]):
        sy, found = [s[0] for s in w.get("sy") or []], []
        found += [(p, k, k + 1, a) for k, a, p in w.get("alt") or [] if p >= alt_min]
        found += [(p, k, k, a) for k, a, p in w.get("miss") or [] if p >= miss_min and a.strip()]
        for p, a, b, new in sorted(found, reverse=True)[:3]:
            t = "".join(sy[:a]) + new + "".join(sy[b:])
            if not t.strip():
                continue
            what = f"{''.join(sy[a:b])} or {new or 'nothing'}" if b > a else f"perhaps a {new} was missed"
            col.add(page, [i], "second", round(1 + 5 * p, 2), f"the reader hesitated: {what} ({p:.2f})")


def check_differ(page, col, sure=0.9):
    """Two readers (Kraken and Bodhan) disagree on a word's letters: the text is Bodhan's, Kraken's reading is the suggestion.
    Where the page has svaras Kraken is too weak to argue, so there Bodhan must be unsure as well."""
    words = page["words"]
    vedic = sum(any(c in VEDIC_ACCENTS for c in w["t"]) for w in words) > 0.3 * len(words)
    for i, w in enumerate(words):
        if not w.get("k") or (vedic and w["c"] >= sure):
            continue
        k, p = w["k"]
        svara = any(c in VEDIC_ACCENTS for c in w["t"])  # Kraken's reading would lose them
        col.add(page, [i], "differ", round(2 + 2 * p + 2 * (1 - w["c"]), 2), f"the other reader has {k or 'nothing here'}",
                [k] if k and not svara else [])
    for line in page["lines"]:
        if "b" in line:
            a, b = line["w"]
            t = line["b"] if len(line["b"]) <= 60 else line["b"][:60] + "…"
            col.add(page, list(range(a, b + 1)), "differ", 6,
                    f"the main reader lost its place on this line ({t or 'nothing read'}); this is the other reader's text")


def check_confusions(page, col, rules, deva_page):
    for i, w in enumerate(page["words"]):
        t = w["t"]
        for r in rules:
            if not r["deva"] and not deva_page:
                continue
            if r["re"].search(t):
                new = r["re"].sub(r["rep"], t)
                col.add(page, [i], r["kind"], r["weight"] * 1.5,
                        f"{'known confusion' if r['kind'] == 'confusion' else r['kind']}: {r['note'] or r['pattern']}" + (f" ({r['source']})" if r["source"] else ""),
                        [new])


def _script_issues(t, lang, vedic):
    issues = []
    if DEVA.search(t) and LATIN.search(t):
        issues.append(("mixed Devanagari and Latin letters", 6))
    if DEVA.search(t) and OTHER_INDIC.search(t):
        issues.append(("mixed Devanagari and another Indic script", 6))
    if DEVA.search(t) and ASCII_DIGIT.search(t):
        issues.append(("ASCII digit inside a Devanagari word", 4))
    if DEVA_DIGIT.search(t) and re.search(r"[अ-ह]", t):
        issues.append(("Devanagari digit inside a word", 4))
    if any(ch in INVISIBLE for ch in t):
        issues.append(("invisible character (ZWJ/ZWNJ/soft hyphen)", 3))
    if lang in ("sa", "san", None):
        for ch, name in NOT_SANSKRIT.items():
            if ch in t:
                issues.append((f"{name}: not used in Sanskrit", 5))
    if not vedic:
        for ch, name in VEDIC_ACCENTS.items():
            if ch in t:
                issues.append((f"stray Vedic accent {name}", 4))
    chars = list(t)
    if chars and (chars[0] in VOWEL_SIGNS or chars[0] in MODIFIERS or chars[0] == VIRAMA):
        issues.append(("word starts with a vowel sign / mark", 5))
    for a, b in zip(chars, chars[1:]):
        if a in VOWEL_SIGNS and b in VOWEL_SIGNS:
            issues.append(("two vowel signs in a row", 5))
            break
        if a == VIRAMA and (b in VOWEL_SIGNS or b in MODIFIERS or b == VIRAMA):
            issues.append(("virama followed by a vowel sign or mark", 5))
            break
        if a in MODIFIERS and (b in VOWEL_SIGNS or b == VIRAMA):
            issues.append(("anusvara/visarga before a vowel sign", 4))
            break
    if re.search(r"(.)\1\1", t) and DEVA.search(t):
        issues.append(("same character three times", 3))
    return issues


def check_script(page, col, lang="sa", vedic=False):
    for i, w in enumerate(page["words"]):
        t = unicodedata.normalize("NFC", w["t"])
        for reason, score in _script_issues(t, lang, vedic):
            col.add(page, [i], "script", score, reason)


def check_hyphen(page, col):
    ws = page["words"]
    for i, w in enumerate(ws[:-1]):
        if w["brk"] == "-\n":
            joined = w["t"] + ws[i + 1]["t"]
            col.add(page, [i, i + 1], "hyphen", 1.5, "word broken across lines with a hyphen", [joined])


def _norm_line(page, line):
    a, b = line["w"]
    t = " ".join(page["words"][k]["t"] for k in range(a, b + 1))
    return re.sub(r"[\d०-९]+", "#", t).strip()


def check_layout(pages, col, min_repeat=3, edge_lines=2):
    """Running heads/feet (a line that recurs at the top or bottom of several pages) and
    bare page numbers. Suggests deleting the line; the editor decides."""
    from .auto import _number, layout_rules

    printed = layout_rules(pages)[1]
    seen = defaultdict(set)
    edge = []
    for p in pages:
        ls = p["lines"]
        cand = list(range(min(edge_lines, len(ls)))) + list(range(max(edge_lines, len(ls) - edge_lines), len(ls)))
        for li in sorted(set(cand)):
            key = _norm_line(p, ls[li])
            edge.append((p, li, key))
            if key:
                seen[key].add(p["n"])
    for p, li, key in edge:
        line = p["lines"][li]
        a, b = line["w"]
        idx = list(range(a, b + 1))
        text = span_text(p, idx)
        if re.fullmatch(r"[\s\d०-९()\[\]\-–—.|।॥]*", text) and re.search(r"[\d०-९]", text):
            if p["n"] in printed and _number(text) != printed[p["n"]]:
                continue  # this page's number is known, and this is not it: a verse number
            col.add(p, idx, "layout", 2, "page number line", [""])
        elif len(seen.get(key, ())) >= min_repeat and len(key) <= 80:
            col.add(p, idx, "layout", 2, f"running head/foot (on {len(seen[key])} pages)", [""])


def check_rare_repeat(pages, col, top=None):
    """Words that occur once in the book but differ from a frequent word by one character."""
    # Kept cheap: only for books with enough text to make frequency meaningful.
    # A word broken at a line end counts as the whole word, never as its halves.
    whole = [(p, whole_words(p)) for p in pages]
    counts = Counter(t for _, ws in whole for t, _ in ws if DEVA.search(t))
    if sum(counts.values()) < 2000:
        return
    frequent = {t for t, c in counts.items() if c >= 5 and len(t) >= 4}
    by_len = defaultdict(list)
    for t in frequent:
        by_len[len(t)].append(t)
    for p, ws in whole:
        for t, idx in ws:
            if counts.get(t) != 1 or len(t) < 4:
                continue
            near = [f for f in by_len.get(len(t), ()) if sum(a != b for a, b in zip(f, t)) == 1]
            if near:
                near.sort(key=lambda f: -counts[f])
                col.add(p, idx, "rare", 1.5,
                        f"occurs once; {near[0]} occurs {counts[near[0]]}x", near[:3])


def find(ocr, lang="sa", vedic=False, confusions=None, min_score=0.0, word_min=0.60, sym_min=0.40):
    rules = load_confusions(confusions)
    col = Collector()
    pages = ocr["pages"]
    for p in pages:
        if not p["words"]:
            continue
        deva = page_is_deva(p)
        check_confidence(p, col, word_min, sym_min)
        check_second_choice(p, col)
        check_differ(p, col)
        check_confusions(p, col, rules, deva)
        if deva:
            check_script(p, col, lang, vedic)
        check_hyphen(p, col)
    check_layout([p for p in pages if p["words"]], col)
    check_rare_repeat(pages, col)
    items = [it for it in col.result() if it["score"] >= min_score]
    return {
        "schema": SUSPECTS_SCHEMA,
        "book": ocr.get("book"),
        "settings": {"lang": lang, "vedic": vedic, "word_min": word_min, "sym_min": sym_min},
        "counts": dict(Counter(k for it in items for k in it["kinds"])),
        "items": items,
    }
