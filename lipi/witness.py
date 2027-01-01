"""Compare a book with a second text of the same work (`lipi witness BOOK TEXT...`): a typed copy, another edition.

Both are folded so that spelling conventions do not count (spaces, avagraha, dandas and numbers; anusvara for a
class nasal, or for a final m; a consonant doubled after r), and aligned letter by letter: first on stretches that
occur once in each, then between them. Parts only one of them has (footnotes, chapters) simply do not align.

For each word of the OCR that aligns:
  agree    the second text has the same letters. Two independent copies seldom share a mistake, so suspects resting on
           doubt alone (low confidence, rare word, unknown word) are dropped there.
  misread  they differ only as look-alike letters do in print (श्च/श्व, व/ब, a lost र or anusvara: LOOKALIKE): the
           second text's letters, put in the book's own spelling, are suggested (suggestions/witness.json).
  variant  they differ otherwise (वर्णितो / वर्ण्यते), or gold knows the OCR's word and the OCR was sure of it: most
           likely the other edition's reading. Shown only where another check flags the word already, never as a new flag.
A suggestion only: the second text may be another recension, and nothing here touches decisions.json.
"""

import re
from bisect import bisect_left
from collections import Counter
from difflib import SequenceMatcher

from . import SUSPECTS_SCHEMA
from .proofbridge import pieces

NASAL = {"ङ": "कखगघ", "ञ": "चछजझ", "ण": "टठडढ", "न": "तथदध", "म": "पफबभ"}
CLASS = {c: n for n, cs in NASAL.items() for c in cs}
LETTER = re.compile("[\u0900-\u093c\u093e-\u094d\u0960-\u0963]")
CONS = re.compile("[क-ह]")
# letters Vision takes for one another in letterpress Devanagari, without their viramas; each row works both ways
LOOKALIKE = {frozenset(x.split("/")) for x in (
    "व/ब च/व थ/य प/ष प/य म/स म/भ घ/ध न/त न/म त/ल ट/ठ ट/ढ ड/ङ ड/ड़ द/ह द/ढ ह/ङ र/स व/न ख/स ि/ी ु/ू े/ै े/ं ै/ं ो/ौ ो/ा ौ/ा "
    "ृ/ु ृ/ू ं/ः त/व त/म म/न ज/ञ र/व र/न र/ट द/र य/म भ/ध श/स प/म च/श क/फ इ/ई उ/ऊ ए/ऐ अ/आ ी/ो ं/ि ं/र े/र ै/र त्र/न त्र/त द्य/घ "
    "ज्ज/ज ग्न/न स्व/ख घ/य ध/द्य झ/ज्ञ य/ग्र न/घ").split()}
LOST = set("रंः") | set("यवनतदशकगहपमसज")          # one letter of a conjunct, or a mark above or beside, that the scan loses
DOUBT = {"conf", "rare", "word", "metre", "confusion"}      # kinds a second text's agreement settles


def fold(text):
    """[(letter, start, end)]: the letters that count, each with its place in text."""
    out, i, n = [], 0, len(text)
    while i < n:
        c, nxt, nx2 = text[i], text[i + 1:i + 2], text[i + 2:i + 3]
        if c in NASAL and nxt == "्" and nx2 and nx2 in NASAL[c]:
            out.append(("ं", i, i + 2))
            i += 2
        elif c == "म" and nxt == "्" and not LETTER.match(nx2 or " "):
            out.append(("ं", i, i + 2))
            i += 2
        elif (CONS.match(c) and nxt == "्" and nx2 == c and len(out) > 1 and out[-1][0] == "्" and out[-2][0] == "र"
              and i and text[i - 1] == "्"):
            i += 2                                            # र्ज्ज = र्ज
        else:
            if LETTER.match(c):
                out.append(("ं" if c == "ँ" else c, i, i + 1))
            i += 1
    return out


def _once(s, k):
    seen = {}
    for i in range(len(s) - k + 1):
        g = s[i:i + k]
        seen[g] = -1 if g in seen else i
    return {g: i for g, i in seen.items() if i >= 0}


def _rising(pairs):
    """Longest subsequence of (i, j), sorted by i, whose j rises."""
    tails, at, prev = [], [], [None] * len(pairs)
    for x, (_, j) in enumerate(pairs):
        k = bisect_left(tails, j)
        prev[x] = at[k - 1] if k else None
        tails[k:k + 1], at[k:k + 1] = [j], [x]
    out, x = [], at[-1] if at else None
    while x is not None:
        out.append(pairs[x])
        x = prev[x]
    return out[::-1]


def align(a, b, k=12, gap=300):
    """For each letter of a, the index of its letter in b, or -1."""
    to = [-1] * len(a)
    ua, ub = _once(a, k), _once(b, k)
    anchors = _rising(sorted((i, ub[g]) for g, i in ua.items() if g in ub))
    pi = pj = None
    for i, j in anchors + [(None, None)]:
        if i is not None and pi is not None and i >= pi and j >= pj and 0 < max(i - pi, j - pj) <= gap:
            for x, y, n in SequenceMatcher(None, a[pi:i], b[pj:j], autojunk=False).get_matching_blocks():
                for d in range(n):
                    to[pi + x + d] = pj + y + d
        if i is None:
            break
        for d in range(k):
            to[i + d] = j + d
        pi, pj = i + k, j + k
        if pi < len(a) and pj < len(b) and a[pi] != b[pj]:
            continue
    return to


def lookalike(old, new):
    """Do two words differ only as misread letters do (at most two places)?"""
    a, b = ("".join(c for c, _, _ in fold(t)) for t in (old, new))
    ops = [x for x in SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if x[0] != "equal"]
    if not ops or len(ops) > 2:
        return False
    for _, i0, i1, j0, j1 in ops:
        x, y = a[i0:i1].strip("्"), b[j0:j1].strip("्")
        if x == y or frozenset((x, y)) in LOOKALIKE:
            continue
        one, text, at, end = (x, a, i0, i1) if not y else (y, b, j0, j1) if not x else ("", "", 0, 0)
        # a letter lost or added counts only inside a conjunct
        if one in LOST and (one in "ंः" or "्" in text[max(0, at - 1):end + 1]):
            continue
        return False
    return True


def _same(old, new):
    """Equal but for spellings fold() leaves apart: किंनर / किन्नर, प्रभावेन / प्रभावेण (the editor's convention)."""
    f = lambda t: re.sub("ं(?=म)", "म्", re.sub("ं(?=न)", "न्", "".join(c for c, _, _ in fold(t)))).replace("ण", "न").replace("ॄ", "ृ")
    return f(old) == f(new)


def _nasal(t):
    """Anusvara before a stop, as the print has it: the class nasal, except after सं- and किं."""
    return re.sub("(?<![स])(?<!कि)ं(?=([क-घच-झट-ढत-धप-भ]))", lambda m: CLASS[m[1]] + "्", t)


def _respell(word, wf, text, tf, to, a, w0, w1):
    """The OCR word with the letters that differ taken from the second text (letters w0..w1 of it)."""
    sa, sb = "".join(c for c, _, _ in wf), "".join(c for c, _, _ in tf[w0:w1])
    out, end = [], 0
    for op, i0, i1, j0, j1 in SequenceMatcher(None, sa, sb, autojunk=False).get_opcodes():
        if op == "equal":
            stop = wf[i1 - 1][2]
            while stop < len(word) and word[stop] == "ऽ":
                stop += 1
            out.append(word[max(end, wf[i0][1]):stop])
            end = stop
        else:
            if j1 > j0:
                raw = text[tf[w0 + j0][1]:tf[w0 + j1 - 1][2]]
                out.append(_nasal(re.sub("[^\u0900-\u0963]", "", raw) + sb[j1:j1 + 1])[:-1] if j1 < len(sb) else re.sub("[^\u0900-\u0963]", "", raw))
            if i1 > i0:
                end = wf[i1 - 1][2]
    return word[:wf[0][1]] + "".join(out) + word[wf[-1][2]:].lstrip("ऽ" if out else "")


def compare(ocr, decisions, text):
    """([(ids, page, OCR text, second text's reading)], {word ids that agree}, letters aligned, letters)."""
    ps = [p for p in pieces(ocr, decisions)]
    folded = [fold(p[0]) for p in ps]
    a = "".join(c for f in folded for c, _, _ in f)
    tf = fold(text)
    b = "".join(c for c, _, _ in tf)
    to = align(a, b)
    differ, agree, at = [], set(), 0
    for p, f in zip(ps, folded):
        s, e = at, at + len(f)
        at = e
        if not f:
            continue
        hit = to[s:e]
        if hit[0] >= 0 and all(hit[k] == hit[0] + k for k in range(len(hit))):
            near = [to[x] for x in (*range(max(0, s - 2), s), *range(e, min(len(a), e + 2)))]
            if len(f) >= 6 or sum(x >= 0 for x in near) >= 2:
                agree.update(p[1])
            continue
        # where the word lies in the second text: fixed by a letter that matches, just outside or just inside
        left = to[s - 1] + 1 if s > 1 and to[s - 1] >= 0 and to[s - 2] >= 0 else hit[0] if min(hit[:2]) >= 0 else None
        right = to[e] if e + 1 < len(a) and to[e] >= 0 and to[e + 1] >= 0 else hit[-1] + 1 if min(hit[-2:]) >= 0 else None
        if left is None or right is None or right <= left or abs((right - left) - len(f)) > 4:
            continue
        if SequenceMatcher(None, a[s:e], b[left:right], autojunk=False).ratio() < 0.6:
            continue
        new = re.sub("(?<=[ंः])[क-ह]्?$", "", _respell(p[0], f, text, tf, to, s, left, right))     # a letter of the next word
        if _same(p[0], new):
            agree.update(p[1])
        else:
            differ.append((p[1], p[3], p[0], new))
    return differ, agree, sum(x >= 0 for x in to), len(a)


def run(ocr, decisions, text, name="witness", known=None, flagged=(), sure=0.8):
    """The suggestions document, and the ids that agree. `flagged`: word ids another check has flagged."""
    flagged = set(flagged)
    differ, agree, aligned, total = compare(ocr, decisions, text)
    words = {w["id"]: (p, k) for p in ocr["pages"] for k, w in enumerate(p["words"])}
    decided = {i for d in decisions["items"].values() for i in d["words"]}
    items, variants = [], 0
    for ids, _n, old, new in differ:
        if any(i in decided for i in ids):
            continue
        ws = [words[i][0]["words"][words[i][1]] for i in ids]
        conf = min((w["c"] for w in ws if w.get("c") is not None), default=1)
        k_old, k_new = (known(old), known(new)) if known else (False, False)
        misread = lookalike(old, new) and not (k_old and (conf >= sure or not k_new))
        if not misread:
            variants += 1
            if not any(i in flagged for i in ids):
                continue
        if words[ids[0]][0] is not words[ids[-1]][0]:         # a word broken over a page turn: nothing to put in one place
            continue
        p, a, b = words[ids[0]][0], words[ids[0]][1], words[ids[-1]][1]
        span = p["words"][a:b + 1]
        items.append({
            "id": ids[0] if a == b else f"{ids[0]}-{ids[-1].rsplit('.w', 1)[1]}", "page": p["n"], "words": [w["id"] for w in span],
            "text": "".join(w["t"] + w["brk"] for w in span[:-1]) + span[-1]["t"], "kinds": ["witness" if misread else "witness-variant"],
            "score": (6.0 if k_new and not k_old else 4.0 if not k_old else 2.0) if misread else 1.0,
            "reasons": [f"{name} reads {new}" + ("" if misread else ": perhaps its own variant") + ("; gold knows that word, not the OCR's" if k_new and not k_old else "")], "suggest": [new]})
    return {"schema": SUSPECTS_SCHEMA, "book": ocr.get("book"), "source": name, "counts": dict(Counter(k for it in items for k in it["kinds"])),
            "settings": {"letters": total, "aligned": aligned, "variants": variants, "agree": len(agree)}, "items": items}, agree


def settle(doc, agree):
    """Drop, in place, the items that rest on doubt alone and whose every word the second text has too."""
    keep = [it for it in doc["items"] if not (set(it["kinds"]) <= DOUBT and all(w in agree for w in it["words"]))]
    gone = len(doc["items"]) - len(keep)
    doc["items"], doc["counts"] = keep, dict(Counter(k for it in keep for k in it["kinds"]))
    return gone
