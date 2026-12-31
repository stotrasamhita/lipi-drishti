#!/usr/bin/env python3
"""Compare a page-by-page reading with a reference text, akshara by akshara.

    score.py READING_DIR REFERENCE.tex [REFERENCE.tex ...] [--diffs OUT.tsv]

READING_DIR holds NNNN.txt files (PDF page numbers) of `line<TAB>text`.
The reference is LaTeX with \\twolineshloka / \\threelineshloka verses.
Spellings that the two editions merely write differently are levelled first
(anusvara or class nasal, visarga or doubled sibilant, avagraha, spaces,
verse numbers). What is left is a difference, not yet an error: each one has
to be looked at against the print.
"""
import argparse, re, sys
from pathlib import Path

CLASS = {"ङ": "कखगघ", "ञ": "चछजझ", "ण": "टठडढ", "न": "तथदध", "म": "पफबभम"}
CONS = "क-हळ"
AK = re.compile(rf"(?:[{CONS}]्)*[{CONS}][ा-ौॢृॄ]?[ंः]*्?|[अ-औॠ][ंः]*|.")

def sub(pattern, repl, s, pos):
    """re.sub that carries each character's place along with it."""
    out, places, i = [], [], 0
    for m in re.finditer(pattern, s):
        new = m.expand(repl)
        out += [s[i:m.start()], new]
        places += pos[i:m.start()] + [pos[m.start()]] * len(new)
        i = m.end()
    return "".join(out) + s[i:], places + pos[i:]

def level(s, pos):
    steps = [(r"\[\?\]|[\s।॥०-९.\-\[\]!'‘’ऽ,–—]", "")]
    steps += [(f"{n}्(?=[{g}])", "ं") for n, g in CLASS.items()]
    steps += [("[नम]्(?=[नम])", "ं"), ("न्(?=[सपशकज])", "ं"), ("म्(?=[सशहकतदचजगप])", "ं")]
    steps += [(f"{x}्(?={x})", "ः") for x in "सशष"] + [("ः(?=[सशष]्[तथपक])", "")]
    steps += [("त्त्व", "त्व"), ("ळ", "ल")]
    for pattern, repl in steps: s, pos = sub(pattern, repl, s, pos)
    return s, pos

def reading(folder):
    text, where = "", []
    for f in sorted(Path(folder).glob("[0-9]*.txt")):
        page = int(f.stem)
        for row in f.read_text(encoding="utf-8").splitlines():
            n, _, t = row.partition("\t")
            t = t.strip()
            if int(n) == 1 and page > 4: continue          # running head
            if page == 4 and int(n) < 7: continue          # opening titles
            if page == 27 and int(n) > 19: continue        # closing titles
            if re.search(r"^इति ?श्री|^श्रीसीता|^श्रीरामचंद्र|^श्रीरामाय नमः|^श्रीजानकी|स्सर्गः", t): continue
            text += t; where += [(page, int(n))] * len(t)
    return text, where

def aksharas(s): return [(m.group(), m.start()) for m in AK.finditer(s)]

def reference(files):
    out = []
    for f in files:
        for ln in Path(f).read_text(encoding="utf-8").splitlines():
            m = re.match(r"\{(.*)\}\s*(?:%(.*))?$", ln.strip())
            if m: out.append((m.group(1), m.group(2)))
    ids, last = [], None
    for t, v in reversed(out):
        last = v.strip() if v else last
        ids.append((t, last))
    return ids[::-1]

def align(a, b):
    import numpy as np
    n, m = len(a), len(b)
    B = np.array([hash(x) for x in b]); D = np.zeros((n+1, m+1), np.int32)
    D[0] = np.arange(m+1); idx = np.arange(m+1)
    for i in range(1, n+1):
        row = np.empty(m+1, np.int32); row[0] = i
        row[1:] = np.minimum(D[i-1][1:]+1, D[i-1][:-1]+(B != hash(a[i-1])))
        D[i] = np.minimum.accumulate(row-idx)+idx
    ops, i, j = [], n, m
    while i or j:
        if i and j and D[i, j] == D[i-1, j-1]+(a[i-1] != b[j-1]):
            i -= 1; j -= 1; ops.append(("=" if a[i] == b[j] else "x", i, j))
        elif i and D[i, j] == D[i-1, j]+1: i -= 1; ops.append(("+", i, j))
        else: j -= 1; ops.append(("-", i, j))
    return ops[::-1], int(D[n, m])

if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("reading"); p.add_argument("reference", nargs="+")
    p.add_argument("--diffs"); a = p.parse_args()
    text, where = reading(a.reading); r, pos = level(text, where)
    A = aksharas(r)
    raw, ids = "", []
    for t, v in reference(a.reference):
        raw += t + " "; ids += [v]*(len(t)+1)
    g, gpos = level(raw, ids)
    B = aksharas(g)
    ops, dist = align([x for x, _ in A], [x for x, _ in B])
    print(f"reading {len(A)} aksharas, reference {len(B)}, edit distance {dist}")
    groups, cur = [], []
    for k, op in enumerate(ops):
        if op[0] == "=":
            if cur: cur.append(k)
            if len(cur) and k - max(c for c in cur if ops[c][0] != "=") >= 2:
                groups.append(cur); cur = []
        else: cur.append(k)
    if cur: groups.append(cur)
    rows = []
    for g_ in groups:
        bad = [k for k in g_ if ops[k][0] != "="]; lo, hi = bad[0], bad[-1]
        L, H = max(0, lo-3), min(len(ops), hi+4)
        ri = "".join(("«" if k == lo else "") + (A[ops[k][1]][0] if ops[k][0] in "=x+" else "") + ("»" if k == hi else "") for k in range(L, H))
        gi = "".join(("«" if k == lo else "") + (B[ops[k][2]][0] if ops[k][0] in "=x-" else "") + ("»" if k == hi else "") for k in range(L, H))
        pg = pos[A[min(ops[lo][1], len(A)-1)][1]]; v = gpos[B[min(ops[lo][2], len(B)-1)][1]]
        rows.append((pg[0], pg[1], v, len(bad), ri, gi))
    out = "\n".join("\t".join(map(str, x)) for x in rows)
    if a.diffs: Path(a.diffs).write_text("page\tline\tverse\taksharas\treading\treference\n"+out+"\n", encoding="utf-8")
    print(len(rows), "places differ")
