"""prose.py BOOK OUT.tsv — slips and leftovers in the running Tamil text of a text book (textbook.py).

Checks, each a flag kind:
  slip      a word that occurs once in the whole book, one edit (a letter changed, added or dropped) from a
            word at least 20 times as common, the edit inside the word rather than in its last three
            letters (the case endings and sandhi consonants: ஆசைச்/ஆசைப் are both right), not in its first
            letter unless only the vowel length differs (அரம்பித்து/ஆரம்பித்து), not a ச/ஸ/ஶ/ஷ/ஜ or ்/ி
            difference (the spelling page decides those), and the common word seen elsewhere beside the
            same neighbour (context support, as neardup.py). கீண்டு → கொண்டு, எபப்டி → எப்படி.
  unicode   a word not in NFC: a vowel sign typed as two (ே + ா for ோ). Looks right, searches wrong.
  link      a Markdown link left from the source web pages: [text](http…). The text is proposed.
  footnote  a marker [^n] with no note [^n]: in its chapter, or a note no marker points to.
  quote     a paragraph whose “ and ” do not pair up, leaving out a quotation running over several
            paragraphs (each opens with “, only the last closes). ‘ ’ are not counted: ’ is also the apostrophe.
(A word typed twice is not checked: Tamil doubles words on purpose, பார்க்க பார்க்க, and on this book
588 of 588 hits were meant.)
Verse blocks are left to goldverse.py and verses.py.
"""
import collections
import re
import sys
import unicodedata

import textbook

SPELL = set('சஸஶஷஜ்ி')
VLEN = [set('அஆ'), set('இஈ'), set('உஊ'), set('எஏ'), set('ஒஓ')]
LINK = re.compile(r'\[([^\]\[]+)\]\((https?://[^)\s]+)\)')


def first_diff(a, b):
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return i


def slips(book):
    cnt, bi, ctx, where = collections.Counter(), collections.Counter(), {}, {}
    for key, c, src in textbook.blocks(book):
        ws = textbook.TA_WORD.findall(textbook.prose(src))
        cnt.update(ws)
        for i, w in enumerate(ws):
            if i + 1 < len(ws):
                bi[(w, ws[i + 1])] += 1
            if w not in where:
                where[w] = key
                ctx[w] = (ws[i - 1] if i else '', ws[i + 1] if i + 1 < len(ws) else '')
    dele = collections.defaultdict(set)         # symmetric-delete index of the common words
    for w, n in cnt.items():
        if n >= 20:
            dele[w].add(w)
            for i in range(len(w)):
                dele[w[:i] + w[i + 1:]].add(w)
    out = []
    for w, n in cnt.items():
        if n > 1 or len(w) < 5:
            continue
        cands = set(dele.get(w, ()))
        for i in range(len(w)):
            cands |= dele.get(w[:i] + w[i + 1:], set())
        cands.discard(w)
        best = None
        for c in cands:
            if cnt[c] < 20 * n:
                continue
            d = set(w) ^ set(c)
            if d and d <= SPELL:
                continue
            i = first_diff(w, c)
            if i >= min(len(w), len(c)) - 3:
                continue
            if i == 0 and not any({w[0], c[0]} == v for v in VLEN):
                continue
            pr, nx = ctx[w]
            if not (bi[(pr, c)] or bi[(c, nx)]):
                continue
            if best is None or cnt[c] > cnt[best]:
                best = c
        if best:
            out.append(dict(key=where[w], kind='slip', old=w, new=best,
                            why=f'“{w}” occurs only here; “{best}” is one letter away and occurs {cnt[best]} times'))
    return out


def chapter_marks(book):
    """Footnote markers and notes per chapter: chapter id -> (markers {n: key}, notes {n: key})."""
    marks = collections.defaultdict(lambda: ({}, {}))
    for key, c, src in textbook.blocks(book):
        m, n = marks[c['id']]
        d = re.match(r'\[\^(\d+)\]:', src)
        if d:
            n.setdefault(d.group(1), key)
            body = src[d.end():]
        else:
            body = src
        for x in re.findall(r'\[\^(\d+)\](?!:)', body):
            m.setdefault(x, key)
    return marks


def mechanical(book):
    out = []
    prev_open = False                           # the paragraph before left a quotation open
    for key, c, src in textbook.blocks(book):
        for w in sorted({w for w in re.findall(r'\S+', src) if unicodedata.normalize('NFC', w) != w}):
            out.append(dict(key=key, kind='unicode', old=w, new=unicodedata.normalize('NFC', w),
                            why='a vowel sign typed as two signs: it looks the same but does not search the same'))
        for m in LINK.finditer(src):
            out.append(dict(key=key, kind='link', old=m.group(0), new=m.group(1),
                            why='a link to the old web page, left over from the import'))
        if textbook.verse(src) or key.endswith('.t'):
            continue
        body = re.sub(r'\[\^\d+\]:?', '', src).replace('**', '').strip()
        na, nb = body.count('“'), body.count('”')
        running = body.startswith('“') and na == nb + 1            # a quotation going on to the next paragraph
        continued = prev_open and na + 1 == nb                      # ... and its last paragraph
        if na != nb and not running and not (continued or (prev_open and na == nb)):
            out.append(dict(key=key, kind='quote', old=src, new=None,
                            why=f'{na} “ but {nb} ”: a quotation mark is missing or turned the wrong way'))
        prev_open = (running or (prev_open and na == nb)) and not continued
    for cid, (m, n) in chapter_marks(book).items():
        for x in sorted(set(m) - set(n), key=int):
            out.append(dict(key=m[x], kind='footnote', old=f'[^{x}]', new=None,
                            why=f'footnote marker {x} has no note in this chapter: the note may be in the text as a paragraph'))
        for x in sorted(set(n) - set(m), key=int):
            out.append(dict(key=n[x], kind='footnote', old=f'[^{x}]:', new=None,
                            why=f'note {x} has no marker in the text: put [^{x}] where it belongs'))
    return out


def run(book):
    return slips(book) + mechanical(book)


if __name__ == '__main__':
    fl = run(sys.argv[1])
    textbook.write_tsv(sys.argv[2], fl)
    print(len(fl), 'flags', dict(collections.Counter(x['kind'] for x in fl)), file=sys.stderr)
