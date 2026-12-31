"""verses.py BOOK OUT.tsv — one verse quoted in several places of a text book, read differently.

The talks quote the same verse many times, in different volumes. Every line of a ```verse block (Tamil
or Sanskrit in Tamil script) is folded as goldverse.py folds it (spelling-blind: ச/ஸ/ஶ, nasals, virama,
gemination), and lines whose keys are close (similarity 0.88 or more) but not the same are compared.
Where one reading is in the majority, each minority copy gets it as a proposal; where it is one against
one, both copies get a question with the other reading. Differences the folding hides (ச/ஸ, a doubled
consonant) are spelling, left to the spelling page; Sanskrit blocks that goldverse.py can put into
Devanāgarī from the corpus are checked better there.
"""
import collections
import difflib
import re
import sys

import textbook
from goldverse import book_lines, tkey

MIN = 12


def run(book):
    lines = []                                  # (key, chapter, line text, fold)
    for key, c, src in textbook.blocks(book):
        v = textbook.verse(src)
        if not v or v[0] not in ('ta', 'sa-taml'):
            continue
        for t, _ in book_lines(v[1]):
            t = t.strip().strip('*_').strip()
            k = tkey(t)
            if len(k) >= MIN:
                lines.append((key, c['id'], t, k))
    by_key = collections.defaultdict(list)
    for x in lines:
        by_key[x[3]].append(x)
    keys = list(by_key)
    grams = collections.defaultdict(set)
    for i, k in enumerate(keys):
        for j in range(0, len(k) - 5, 3):
            grams[k[j:j + 6]].add(i)
    flags, seen = [], set()
    for i, k in enumerate(keys):
        cand = collections.Counter(j for g in range(len(k) - 5) for j in grams.get(k[g:g + 6], ()) if j != i)
        for j, n in cand.items():
            if n < 3 or (min(i, j), max(i, j)) in seen:
                continue
            o = keys[j]
            if abs(len(o) - len(k)) > 0.15 * len(k):
                continue
            r = difflib.SequenceMatcher(None, k, o, autojunk=False).ratio()
            if r < 0.88:
                continue
            seen.add((min(i, j), max(i, j)))
            a, b = by_key[k], by_key[o]
            if {x[1] for x in a} == {x[1] for x in b}:
                continue                        # one chapter, two lines alike (a refrain): not a misquote
            if len(a) == len(b):
                for mine, other in ((a, b), (b, a)):
                    for x in mine:
                        flags.append(dict(key=x[0], kind='verse', old=x[2], new=None,
                                          why=f'quoted again in {other[0][1]} as “{other[0][2]}”: one of the two may be wrong'))
            else:
                few, many = (a, b) if len(a) < len(b) else (b, a)
                for x in few:
                    flags.append(dict(key=x[0], kind='verse', old=x[2], new=many[0][2],
                                      why=f'quoted {len(many)} times elsewhere ({", ".join(sorted({m[1] for m in many})[:3])}) as “{many[0][2]}”'))
    return flags


if __name__ == '__main__':
    fl = run(sys.argv[1])
    textbook.write_tsv(sys.argv[2], fl)
    print(len(fl), 'flags', dict(collections.Counter('proposal' if x['new'] else 'question' for x in fl)), file=sys.stderr)
