"""goldverse.py BOOK OUT.tsv — Sanskrit quoted in Tamil script, found in the Devanāgarī corpus.

A text book (textbook.py) quotes Sanskrit verses in Tamil script (```verse sa-taml). Each line of such a
block is folded to a spelling-blind key (Tamil letters only; ச/ஜ/ஶ/ஷ/ஸ one letter, every nasal one letter,
ெ/ே and ொ/ோ one letter, no virama, a doubled consonant single, and an independent vowel written as
its sign, since the Tamil splits words where the Devanāgarī joins them: யோகீந்த்ரம் அதாஸ்ய = योगीन्द्रमथास्य) and looked up among the half-lines of every StotraSamhita text
(gold and reference), folded the same way after a Devanāgarī → Tamil letter mapping. A line matches when
its key is found inside a corpus half-line (a book line is often one pāda); a whole line also matches a
corpus half-line that differs in at most a few letters (score 0.9 or more), which is how a slip in the
quotation shows.

The corpus text most of a block's lines are found in (a gold text first) is its source; a short line
is looked up there, within four lines of the rest. A block every line of which is found there gets the
Devanāgarī as a proposal: each line replaced by the corpus words it matched (the whole half-line for a
near match), the book's | and || as । and ॥; a near match says so, since the book may quote a variant on
purpose. A block with only some lines found gets a question naming the text. Word-split copies
(gita/words) are left out: they undo the sandhi. The edition generates the Tamil line under a Devanāgarī verse, so nothing is lost.

Corpus: corpus.gold() + corpus.reference(), so PROOF_ROOT (or the default StotraSamhita checkout) must
hold the text repos.
"""
import collections
import difflib
import os
import re
import sys

import textbook

DEVA_C = {d: t for ds, t in [('कखगघ', 'க'), ('ङ', 'ங'), ('चछ', 'ச'), ('जझ', 'ஜ'), ('ञ', 'ஞ'), ('टठडढ', 'ட'),
                             ('ण', 'ண'), ('तथदध', 'த'), ('न', 'ந'), ('पफबभ', 'ப'), ('म', 'ம'), ('य', 'ய'),
                             ('र', 'ர'), ('ल', 'ல'), ('व', 'வ'), ('श', 'ஶ'), ('ष', 'ஷ'), ('स', 'ஸ'), ('ह', 'ஹ'),
                             ('ळ', 'ள')] for d in ds}
DEVA_V = dict(zip('अआइईउऊएऐओऔ', 'அஆஇஈஉஊஏஐஓஔ'))
DEVA_S = {'ा': 'ா', 'ि': 'ி', 'ी': 'ீ', 'ु': 'ு', 'ू': 'ூ', 'े': 'ே', 'ै': 'ை', 'ो': 'ோ', 'ौ': 'ௌ',
          '्': '்', 'ं': 'ம்', 'ँ': 'ம்', 'ृ': '்ரு', 'ॄ': '்ரூ'}
FOLD = str.maketrans({'ஸ': 'ச', 'ஶ': 'ச', 'ஜ': 'ச', 'ஷ': 'ச', 'ங': 'ம', 'ஞ': 'ம', 'ண': 'ம', 'ந': 'ம', 'ன': 'ம',
                      'ெ': 'ே', 'ொ': 'ோ', '்': None, 'அ': None, 'ஆ': 'ா', 'இ': 'ி', 'ஈ': 'ீ', 'உ': 'ு', 'ஊ': 'ூ',
                      'எ': 'ே', 'ஏ': 'ே', 'ஐ': 'ை', 'ஒ': 'ோ', 'ஓ': 'ோ', 'ஔ': 'ௌ', 'ள': 'ல'})
# what sandhi changes at a word junction (ः → र/स/ओ, त् → च्, i+e → ye, a+a → ā): left out to tell a
# quotation that only spells the sandhi out (ஞானின: தத்வதர்சின: = ज्ञानिनस्तत्त्वदर्शिनः) from a real slip
SANDHI = str.maketrans('', '', 'ரசதமயவாிுோே')
CONS = set('கஙசஞடணதநபமயரலவழளறனஜஶஷஸஹ')
MIN = 10          # key letters for a line to be looked up at all
NEAR = 0.9


def deva_tamil(s):
    """Devanāgarī -> Tamil letters, with for each output char the index of the source char."""
    out, pos = [], []
    i = 0
    while i < len(s):
        ch = s[i]
        if s.startswith('ज्ञ', i):
            t, n = 'ஞ', 3
        elif ch == 'ऋ':
            t, n = 'ரு', 1
        elif ch in DEVA_C:
            t, n = DEVA_C[ch], 1
        elif ch in DEVA_V:
            t, n = DEVA_V[ch], 1
        elif ch in DEVA_S:
            t, n = DEVA_S[ch], 1
        else:
            t, n = '', 1
        out.append(t)
        pos.extend([i] * len(t))
        i += n
    return ''.join(out), pos


def key_pos(tamil, pos=None):
    """Folded key and, for each key char, its index in the source (pos maps Tamil index -> source)."""
    k, kp = [], []
    for i, ch in enumerate(tamil.replace('ஜ்ஞ', 'ஞ\u200c\u200c')):
        if not ('\u0B80' <= ch <= '\u0BFF'):
            continue
        f = ch.translate(FOLD)
        if f and not (k and f == k[-1] and f in CONS):     # த்த்வ / த்வ: gemination is spelt either way
            k.append(f)
            kp.append(pos[i] if pos else i)
    return ''.join(k), kp


def tkey(tamil):
    return key_pos(tamil.replace('ெள', 'ௌ'))[0]          # ஸெள typed as two signs


def corpus_halves(files, root):
    """(file, line no, Devanāgarī half-line, key, key positions) for every half-line of verse."""
    for f in files:
        try:
            lines = open(os.path.join(root, f), encoding='utf-8').read().splitlines()
        except OSError:
            continue
        for n, l in enumerate(lines, 1):
            if l.lstrip().startswith('%'):
                continue
            t = re.sub(r'(?<!\\)%.*', '', l)
            t = re.sub(r'\\[a-zA-Z]+\*?', ' ', t)
            t = re.sub(r'[{}\[\]०-९0-9|]', ' ', t)
            for half in re.split(r'[।॥]+', t):
                dv = re.sub(r'\s+', ' ', re.sub(r'[^ऀ-ॿ\s]', ' ', half)).strip()
                if len(dv) < MIN:
                    continue
                tm, pos = deva_tamil(dv)
                k, kp = key_pos(tm, pos)
                if len(k) >= MIN:
                    yield f, n, dv, k, kp


def deva_span(dv, kp, a, b):
    """The words of dv covering key chars a..b-1, extended to whole words."""
    s, e = kp[a], kp[b - 1] + 1
    while s > 0 and dv[s - 1] != ' ':
        s -= 1
    while e < len(dv) and dv[e] != ' ':
        e += 1
    return dv[s:e].strip()


def words_at(text, idx):
    """The words of text containing any of the char indices idx."""
    spans = [(m.start(), m.end()) for m in re.finditer(r'\S+', text)]
    return ' '.join(text[a:b] for a, b in spans if any(a <= i < b for i in idx))


def differs(line, dv):
    """(book words, corpus words) where a book line and a corpus half-line differ, by their keys."""
    bk, bp = key_pos(line)
    tm, pos = deva_tamil(dv)
    ck, cp = key_pos(tm, pos)
    bi, ci = set(), set()
    for op, a1, a2, b1, b2 in difflib.SequenceMatcher(None, bk, ck, autojunk=False).get_opcodes():
        if op != 'equal':
            bi.update(bp[max(a1 - 1, 0):max(a2, a1 + 1)][:max(a2 - a1, 1)] if bp else ())
            ci.update(cp[b1:b2] if b2 > b1 else cp[max(b1 - 1, 0):b1 + 1])
    return words_at(line, bi), words_at(dv, ci)


def book_lines(body):
    """(text, end mark) per line of a sa-taml block; the mark is '', '।' or '॥'."""
    out = []
    for ln in body.splitlines():
        m = re.search(r'\s*(\|\||॥|\||।)\s*[\d.]*\s*$', ln)
        mark = '' if not m else ('॥' if m.group(1) in ('||', '॥') else '।')
        out.append((ln[:m.start()] if m else ln, mark))
    return out


def run(book, root=None, files=None):
    import corpus
    root = root or corpus.ROOT
    files = files if files is not None else sorted(set(corpus.gold()) | set(corpus.reference()))
    files = [f for f in files if '/words/' not in f]      # word-split copies (gita-words) undo the sandhi
    gold = set(corpus.gold())
    todo = []                                   # (key, src, [(line, mark, key)])
    for key, c, src in textbook.blocks(book):
        v = textbook.verse(src)
        if v and v[0] == 'sa-taml':
            todo.append((key, src, [(t, m, tkey(t)) for t, m in book_lines(v[1])]))
    want = collections.defaultdict(set)         # 8-gram -> book line keys
    for _, _, ls in todo:
        for _, _, k in ls:
            if len(k) >= MIN:
                for j in range(0, len(k) - 7, 4):
                    want[k[j:j + 8]].add(k)
    hits = collections.defaultdict(list)        # book line key -> [(score, gold?, file, n, deva)]
    for f, n, dv, k, kp in corpus_halves(files, root):
        seen = set()
        for j in range(len(k) - 7):
            for bk in want.get(k[j:j + 8], ()):
                if bk in seen:
                    continue
                seen.add(bk)
                i = k.find(bk)
                if i >= 0:
                    hits[bk].append((1.0, f in gold, f, n, deva_span(dv, kp, i, i + len(bk))))
                elif len(bk) >= 0.8 * len(k):
                    r = difflib.SequenceMatcher(None, bk, k, autojunk=False).ratio()
                    if r >= NEAR:
                        hits[bk].append((r, f in gold, f, n, dv))
    halves = {}

    def near_line(f, n, k):
        """A short line looked up close to where the rest of its verse was found."""
        if f not in halves:
            halves[f] = list(corpus_halves([f], root))
        for g, m, dv, hk, kp in halves[f]:
            if abs(m - n) <= 4 and k:
                i = hk.find(k)
                if i >= 0:
                    return (1.0, True, f, m, deva_span(dv, kp, i, i + len(k)))
        return None

    flags = []
    for key, src, ls in todo:
        long_ = [k for _, _, k in ls if len(k) >= MIN]
        if not long_ or not any(hits.get(k) for k in long_):
            continue
        # the source most lines agree on, gold first
        votes = collections.Counter()
        for k in set(long_):
            for f in {h[2] for h in hits.get(k, ())}:
                votes[f] += 1
        top = max(votes, key=lambda f: (votes[f], f in gold))
        got = []
        for t, m, k in ls:
            mine = [h for h in hits.get(k, ()) if h[2] == top]
            h = max(mine, key=lambda h: h[0]) if mine else None
            if h is None and len(k) < MIN:
                n0 = next((h[3] for kk in long_ for h in hits.get(kk, ()) if h[2] == top), None)
                h = near_line(top, n0, k) if n0 else None
            got.append((t, m, k, h))
        miss = [x for x in got if x[3] is None]
        line_no = next(x[3][3] for x in got if x[3])
        if miss:
            flags.append(dict(key=key, kind='sanskrit', old=src, new=None,
                              why=f'{len(got) - len(miss)} of {len(got)} lines found in {top} (line {line_no}); '
                                  f'not “{miss[0][0].strip()}”: it may differ, or come from elsewhere'))
            continue
        body = '\n'.join(x[3][4] + (' ' + x[1] if x[1] else '') for x in got)
        nears = [differs(x[0], x[3][4]) for x in got
                 if x[3][0] < 1 and tkey(x[0]).translate(SANDHI) != key_pos(*deva_tamil(x[3][4]))[0].translate(SANDHI)]
        why = f'found in {top} (line {line_no}): the Devanāgarī from there'
        if nears:
            why += '. The book differs: ' + '; '.join(f'“{a}” there “{b}”' for a, b in nears[:3]) + \
                   ' (a slip, or the reading the Paramacharya used: keep the book\'s then)'
        flags.append(dict(key=key, kind='sanskrit', old=src, new='```verse sa\n' + body + '\n```', why=why))
    return flags


if __name__ == '__main__':
    fl = run(sys.argv[1])
    textbook.write_tsv(sys.argv[2], fl)
    c = collections.Counter('partial' if not x['new'] else 'differs' if 'book differs' in x['why'] else 'same' for x in fl)
    print(len(fl), 'flags', dict(c), file=sys.stderr)
