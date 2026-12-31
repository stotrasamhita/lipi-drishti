"""Run the StotraSamhita proofreader (word + metre checks against gold) on a book's text and map
every hit back onto OCR word ids, as suggestions/proofreader.json.

The proofreader stays the only owner of gold, the n-gram model and the metre checker; this module
only builds its input and reads its findings. Its checkout is found at --proofreader, else
$LIPI_PROOFREADER, else the proofreader/ folder of this repository (it needs `proof.py setup` once).

The text is the OCR words with the current decisions applied (so auto-resolved dandas and deleted
running heads are already gone) and words broken at a line end joined, also across a page turn. Verses are found from the dandas:
text closed by ॥ that splits at one । into two halves of verse length becomes a \\twolineshloka,
so the metre checker sees it; everything else is prose, one OCR line per source line.
"""

import math
import os
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

from . import SUSPECTS_SCHEMA
from .apply import check as check_decisions
from .suspects import unhyphen

REPO = Path(__file__).resolve().parent.parent

_C = "[क-हक़-य़]"
_SYL = re.compile(f"{_C}(?!्)|[अ-औॠॡ]")


_LETTER = re.compile("[\u0904-\u0939\u0958-\u0961]")


def syllables(text):
    return len(_SYL.findall(text))


def find_proofreader(path=None):
    cands = [path, os.environ.get("LIPI_PROOFREADER"), REPO / "proofreader"]
    for c in cands:
        if c and (Path(c) / "proof.py").exists():
            return Path(c).resolve()
    raise SystemExit("proofreader not found: it is the proofreader/ folder of this repository "
                     "(or pass --proofreader PATH / set LIPI_PROOFREADER)")


def load_session(path=None, meter=True):
    root = find_proofreader(path)
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from proofreader.session import Session  # noqa: E402

    if not (root / "index").exists():
        raise SystemExit(f"{root}: no index yet; run `./proof.py setup` there once")
    return Session(meter=meter)


# ---------------------------------------------------------------- pieces of text with their word ids

def pieces(ocr, decisions):
    """Book-wide list of [text, ids, brk, page]: words with decisions applied, hyphen breaks joined."""
    valid, _ = check_decisions(ocr, decisions)
    out = []
    for p in ocr["pages"]:
        ws = p["words"]
        k = 0
        page_pieces = []
        while k < len(ws):
            d = valid.get(ws[k]["id"])
            if d and d["status"] == "fix" or (d and d["status"] == "doubt" and d.get("new") is not None):
                n = len(d["words"])
                ids = [w["id"] for w in ws[k:k + n]]
                if d["new"] != "":
                    page_pieces.append([d["new"], ids, ws[k + n - 1]["brk"], p["n"]])
                elif page_pieces and ws[k + n - 1]["brk"].endswith("\n") and not page_pieces[-1][2].endswith("\n"):
                    page_pieces[-1][2] = "\n"  # deleted the rest of a line
                k += n
                continue
            n = len(d["words"]) if d else 1
            for w in ws[k:k + n]:
                page_pieces.append([w["t"], [w["id"]], w["brk"], p["n"]])
            k += n
        if page_pieces and page_pieces[-1][2] != "-\n":
            page_pieces[-1][2] = "\n"
        out.extend(page_pieces)
    return _join_hyphens(out)


def _join_hyphens(ps):
    """Join words broken at a line end, on one page or from one page to the next."""
    out = []
    page = None  # the page the last piece ends on
    for pc in ps:
        prev = out[-1] if out else None
        # a hyphen Vision made a word of its own, right after a word: that word's hyphen
        if prev and pc[0] in ("-", "–", "—") and pc[2].endswith("\n") and prev[2] == "" and page == pc[3] \
                and unhyphen(prev[0] + pc[0], pc[2]) is not None:
            prev[0], prev[1], prev[2] = prev[0] + pc[0], prev[1] + pc[1], pc[2]
            continue
        head = unhyphen(prev[0], prev[2]) if prev else None
        if head is not None and pc[3] - page in (0, 1) and _LETTER.match(pc[0]):
            prev[0], prev[1], prev[2] = head + pc[0], prev[1] + pc[1], pc[2]
        else:
            if prev and prev[2] == "-\n":
                prev[2] = "\n"
            out.append(list(pc))
        page = pc[3]
    if out and out[-1][2] == "-\n":
        out[-1][2] = "\n"
    return out


def _is_double(t):
    return t.strip() in ("॥",)


def _is_single(t):
    return t.strip() == "।"


def segment(ps, min_half=13, max_half=48):
    """Split pieces into units: ('verse', [half1 pieces, half2 pieces]) or ('prose', [line pieces...])."""
    units = []
    buf = []

    def flush_prose(items):
        line = []
        for pc in items:
            line.append(pc)
            if pc[2].endswith("\n"):
                units.append(("prose", [line]))
                line = []
        if line:
            units.append(("prose", [line]))

    i = 0
    while i < len(ps):
        buf.append(ps[i])
        if _is_double(ps[i][0]):
            # a verse ends with ॥ (and maybe a number and a closing ॥)
            j = i + 1
            if j < len(ps) and re.fullmatch(r"[\d०-९]+", ps[j][0]):
                buf.append(ps[j])
                j += 1
                if j < len(ps) and _is_double(ps[j][0]):
                    buf.append(ps[j])
                    j += 1
            # the verse is the text since the previous verse end (or a sentence end)
            body = buf
            singles = [k for k, pc in enumerate(body) if _is_single(pc[0])]
            words_only = lambda seg: " ".join(pc[0] for pc in seg)
            unit = None
            if singles:
                cut = singles[-1]
                # the first half starts after the last sentence end before the cut
                start = 0
                for k in range(cut - 1, -1, -1):
                    if _is_double(body[k][0]) or (_is_single(body[k][0]) and k != cut):
                        start = k + 1
                        break
                h1, h2 = body[start:cut + 1], body[cut + 1:]
                s1, s2 = syllables(words_only(h1)), syllables(words_only([pc for pc in h2 if not re.fullmatch(r"[\d०-९॥]+", pc[0])]))
                if min_half <= s1 <= max_half and min_half <= s2 <= max_half and 0.75 <= s1 / s2 <= 1.34:
                    if start:
                        flush_prose(body[:start])
                    unit = ("verse", [h1, h2])
            if unit:
                units.append(unit)
            else:
                flush_prose(body)
            buf = []
            i = j
            continue
        i += 1
    flush_prose(buf)
    return units


def _tex_safe(s):
    return re.sub(r"[\\{}%#&$^_~]", " ", s)


def build_tex(units):
    """Return (tex text, {tex line number: [(token, ids, text of the piece), ...]}, {tex line number: all ids})."""
    from proofreader.text import WORD_RE  # noqa: E402  (proofreader is on sys.path by now)

    lines, tokmap, allids = [], {}, {}
    for kind, parts in units:
        n = len(lines) + 1
        toks, ids = [], []
        for seg in parts:
            for text, pids, _, _ in seg:
                for t in WORD_RE.findall(text):
                    toks.append((t, pids, text))
                ids.extend(pids)
        if kind == "verse":
            halves = [_tex_safe(" ".join(pc[0] for pc in seg)) for seg in parts]
            lines.append("\\twolineshloka{" + halves[0] + "}{" + halves[1] + "}")
        else:
            lines.append(_tex_safe(" ".join(pc[0] for pc in parts[0])))
        tokmap[n] = toks
        allids[n] = ids
    return "\n".join(lines) + "\n", tokmap, allids


def second_readings(word, logprob, weight=0.5, keep=300):
    """Other readings of one word built from the reader's own second choices (Kraken only), best first:
    [(gain, reading)], gain = log-odds against the word as read, the reader's probabilities and gold's
    letter model together. Only readings better than the word as read are returned."""
    from .suspects import _script_issues

    sy = word.get("sy") or []
    alts, missed = {}, {}
    for k, a, p in word.get("alt") or []:
        if not a.isspace():
            alts.setdefault(k, []).append((a, math.log(p / max(sy[k][1], 1e-3))))
    for k, a, p in word.get("miss") or []:
        if a.strip():
            missed.setdefault(k, []).append((a, math.log(p / max(1 - p, 1e-3))))
    if not alts and not missed:
        return []
    beam = [(0.0, "")]
    for k in range(len(sy) + 1):
        for options in ([("", 0.0)] + missed.get(k, []), [(sy[k][0], 0.0)] + alts.get(k, []) if k < len(sy) else [("", 0.0)]):
            if len(options) > 1:
                best = {}
                for s, t in beam:
                    for a, d in options:
                        best[t + a] = max(best.get(t + a, -1e9), s + d)
                beam = sorted(((s, t) for t, s in best.items()), reverse=True)[:keep]
            else:
                beam = [(s, t + options[0][0]) for s, t in beam]
    base = weight * logprob(word["t"])
    out = [(round(s + weight * logprob(t) - base, 2), t) for s, t in beam
           if t and t != word["t"] and not _script_issues(t, "sa", True)]
    return sorted((x for x in out if x[0] > 0), reverse=True)


def letter_model(session):
    """ln P of a text's words under gold's letter model."""
    from proofreader.text import WORD_RE, key  # noqa: E402

    return lambda t: math.log(2) * sum(session.idx.logprob(key(x)) for x in WORD_RE.findall(t))


DVA_CHA = re.compile("(?<!्)(द्व|च)(?!्)")


def dva_cha(text, logprob, margin=4.0):
    """द्व and च look almost alike in Grantha print. [(gain, letter as read, text with the other one)] where
    gold's letter model prefers the other by more than `margin`."""
    out, base = [], logprob(text)
    for m in DVA_CHA.finditer(text):
        t = text[:m.start()] + ("द्व" if m[1] == "च" else "च") + text[m.end():]
        gain = logprob(t) - base
        if gain > margin:
            out.append((round(gain, 1), m[1], t))
    return sorted(out, reverse=True)


def run(ocr, decisions, proofreader=None, threshold=None, meter=True, log=print):
    session = load_session(proofreader, meter=meter)
    from proofreader.checks import REPORT_THRESHOLD, check_file  # noqa: E402

    ps = pieces(ocr, decisions)
    units = segment(ps)
    nverse = sum(1 for k, _ in units if k == "verse")
    tex, tokmap, allids = build_tex(units)
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / f"{ocr.get('book', 'book')}.tex"
        path.write_text(tex, encoding="utf-8")
        log(f"checking {len(units)} units ({nverse} verses) against gold ({len(session.idx.files)} files) ...")
        findings = check_file(str(path), session.idx, session.meter, session.accepted, path.name,
                              threshold if threshold is not None else REPORT_THRESHOLD)
    if session.meter:
        session.meter.save_cache()

    page_of, words_by_id = {}, {}
    for p in ocr["pages"]:
        for w in p["words"]:
            page_of[w["id"]] = p
            words_by_id[w["id"]] = w

    items = {}
    used = Counter()

    def add(ids, kind, score, reasons, suggest):
        ids = sorted(set(ids), key=lambda i: (page_of[i]["n"], int(i.rsplit(".w", 1)[1])))
        # keep spans on one page (a verse across a page turn is attached to its first page's words)
        first_page = page_of[ids[0]]["n"]
        ids = [i for i in ids if page_of[i]["n"] == first_page]
        p = page_of[ids[0]]
        ks = [int(i.rsplit(".w", 1)[1]) - 1 for i in ids]
        ks = list(range(ks[0], ks[-1] + 1))
        ids = [p["words"][k]["id"] for k in ks]
        key = tuple(ids)
        it = items.get(key)
        if not it:
            text = "".join(p["words"][k]["t"] + p["words"][k]["brk"] for k in ks[:-1]) + p["words"][ks[-1]]["t"]
            it = items[key] = {"page": p["n"], "words": ids, "text": text, "kinds": [], "score": 0.0,
                               "reasons": [], "suggest": []}
        if kind not in it["kinds"]:
            it["kinds"].append(kind)
        it["score"] = round(it["score"] + score, 2)
        it["reasons"].extend(r for r in reasons if r not in it["reasons"])
        for s in suggest:
            if s and s not in it["suggest"] and s != it["text"]:
                it["suggest"].append(s)

    if (ocr.get("engine") or {}).get("name") == "kraken":
        lm = letter_model(session)
        decided = {i for d in decisions["items"].values() for i in d["words"]}
        for w in words_by_id.values():
            if w["id"] in decided:
                continue
            better = [r for r in second_readings(w, lm) if r[0] > 1][:3]
            if better:
                add([w["id"]], "second", min(6.0, 2 + better[0][0] / 2),
                    ["the reader's second choices give a likelier word (often only part of the correction)"], [t for _, t in better])
            if ocr["engine"].get("script") == "Grantha":
                for gain, c, t in dva_cha(w["t"], lm)[:1]:
                    add([w["id"]], "dva-cha", min(6.0, gain / 2), [f"{c} read, but gold favours {'च' if c == 'द्व' else 'द्व'} here (the two look alike)"], [t])

    unmapped = 0
    for f in findings:
        if f.kind == "word":
            toks = tokmap.get(f.line, [])
            matches = [(ids, text) for t, ids, text in toks if t == f.text]
            k = used[(f.line, f.text)]
            used[(f.line, f.text)] += 1
            if not matches:
                unmapped += 1
                continue
            ids, whole = matches[min(k, len(matches) - 1)]
            sugg = []
            reasons = [f"proofreader: {r}" for r in f.reasons] or ["proofreader: unusual word"]
            two_pages = page_of[ids[0]] is not page_of[ids[-1]]
            if len(ids) > 1 and "\n" in "".join(words_by_id[i]["brk"] for i in ids[:-1]) or two_pages:
                reasons.append(f"read as one word across the {'page' if two_pages else 'line'} break: {whole}")
            if two_pages and f.suggestion:
                # the span can only cover this page's half, so the whole word must not replace it
                reasons.append(f"likely reading of the whole word: {whole.replace(f.text, f.suggestion, 1)}")
            elif f.suggestion and len(ids) == 1 and words_by_id[ids[0]]["t"] != f.text:
                # the OCR word carries punctuation around the token: keep it
                sugg = [words_by_id[ids[0]]["t"].replace(f.text, f.suggestion, 1)]
            elif f.suggestion:
                sugg = [whole.replace(f.text, f.suggestion, 1)]
            add(ids, "word", f.score, reasons, sugg)
        elif f.kind == "meter":
            ids = allids.get(f.line)
            if not ids:
                unmapped += 1
                continue
            add(ids, "metre", f.score, [f"metre: {r}" for r in f.reasons], [])
    out = sorted(items.values(), key=lambda it: (it["page"], int(it["words"][0].rsplit(".w", 1)[1])))
    for it in out:
        it["id"] = it["words"][0] if len(it["words"]) == 1 else f"{it['words'][0]}-{it['words'][-1].rsplit('.w', 1)[1]}"
    return {
        "schema": SUSPECTS_SCHEMA,
        "book": ocr.get("book"),
        "source": "proofreader",
        "settings": {"gold_files": len(session.idx.files), "verses": nverse, "units": len(units),
                     "threshold": threshold, "unmapped": unmapped},
        "counts": dict(Counter(k for it in out for k in it["kinds"])),
        "items": out,
    }, session


def known(session):
    """A predicate: is this OCR word a word gold knows (by the proofreader's key)?"""
    from proofreader.text import WORD_RE, key  # noqa: E402

    words = session.idx.words

    def f(t):
        toks = WORD_RE.findall(t)
        return bool(toks) and all(words.get(key(x), 0) > 0 for x in toks)

    return f


def prune_suspects(sus, is_known):
    """Drop `rare` and confidence-only reasons on words gold knows. Returns how many items went."""
    keep, dropped = [], 0
    for it in sus["items"]:
        kinds = set(it["kinds"])
        text, broken = re.subn(r"[-–—]\n", "", it["text"])  # a word broken at a line end: judge it whole
        if len(it["words"]) == 1 + broken and kinds & {"rare", "conf"} and is_known(text):
            rest = kinds - {"rare", "conf"}
            if not rest:
                dropped += 1
                continue
            it["kinds"] = [k for k in it["kinds"] if k in rest]
            it["reasons"] = [r for r in it["reasons"] if not (r.startswith("occurs once") or "confidence" in r or r.startswith("weak character"))]
            if "rare" in kinds and not rest & {"confusion", "punct", "hyphen"}:
                it["suggest"] = []  # the rare check's suggestions were the frequent look-alikes
        keep.append(it)
    sus["items"] = keep
    sus["counts"] = dict(Counter(k for it in keep for k in it["kinds"]))
    sus.setdefault("settings", {})["gold_known_dropped"] = dropped
    return dropped
