"""witness.py BOOK VOL COPY.txt OUT.tsv — a text book's volume against a second copy of the same text.

The second copy (a witness) is plain text, `### NNNN` page lines allowed (as helper-scripts/
glyphnames2unicode.py writes them). Both are split into words and aligned (difflib, no junk
heuristic). Most differences need no reader, and are dropped:
  - punctuation, quotes and spacing only, and ஶ/ஸ only (the edition's conventions decide those);
  - the witness has a word the book never uses elsewhere where the book's word is common: the book has
    already corrected the witness (பிரவஞ்சமும் → பிரபஞ்சமும்);
  - both words are ordinary words: without the print, neither copy outranks the other;
  - passages the witness lacks (its own losses), headings it repeats, and sentences it says twice
    running (its copyist's doubling, often with a variant: விதை / இடை).
What is left, for a reader:
  - word: the book's word occurs only here in the whole book while the witness word is common
    (சொல்ல்யிருக்கிறது / சொல்லியிருக்கிறது): the witness word is proposed;
  - gap: the witness has four or more words the book lacks, which do not occur anywhere in the book's
    volume (so not a repeated heading): a sentence the book may have lost by eye-skip. The witness words
    are proposed, inserted where the witness has them.

Two copies of the same transcription share their ancestor's errors; this finds only where they parted.
"""
import collections
import difflib
import re
import sys

import unicodedata

import textbook

ZW = re.compile('[​-‍﻿]')
FENCE = re.compile(r'^```')


def tokens(src):
    """(normalised word, start, end) for each word of a block, fences and footnote labels left out."""
    out = []
    for m in re.finditer(r'\S+', src):
        w = m.group(0)
        if FENCE.match(w) or re.fullmatch(r'\[\^\d+\]:?', w):
            continue
        n = unicodedata.normalize('NFC', ZW.sub('', w.replace('**', '')))
        if n:
            out.append((n, m.start(), m.end()))
    return out


def core(ws):
    return re.sub(r'[^஀-௿A-Za-z0-9]', '', ''.join(ws))


def ta_words(ws):
    return re.findall(r'[஀-௿]+', ' '.join(ws))


def run(book, vol, copy):
    freq = collections.Counter()
    for _, _, src in textbook.blocks(book):
        freq.update(textbook.TA_WORD.findall(src))
    W, where, srcs = [], [], {}                 # book words; (block key, token index); key -> (src, tokens)
    vol_text = []
    for key, c, src in textbook.blocks(book):
        if not key.startswith(f'{vol}.'):
            continue
        tk = tokens(src)
        srcs[key] = (src, tk)
        vol_text.append(core([t[0] for t in tk]))
        for i, t in enumerate(tk):
            W.append(t[0])
            where.append((key, i))
    vol_core = '|'.join(vol_text)
    titles = set()                              # running heads the witness prints: book, section, chapter titles
    for v in textbook.volumes(book):
        if v['vol'] == vol:
            titles |= {core([s['title']]) for s in v['sections']} | {core([c['title']]) for c in v['chapters']}
    try:
        import json, os
        titles.add(core([json.load(open(os.path.join(textbook.book_dir(book), 'manifest.json')))['title']]))
    except (OSError, ValueError, KeyError):
        pass
    titles = sorted((t for t in titles if len(t) >= 4), key=len, reverse=True)

    def headings_only(ws):
        rest = core(ws)
        for t in titles:
            rest = rest.replace(t, '')
        rest = re.sub(r'(முதல்)?பாகம்(ஒன்று)?|முற்றும்', '', rest)
        return len(rest) < 12 or any(difflib.SequenceMatcher(None, rest, t, autojunk=False).ratio() >= 0.7
                                     for t in titles)
    P = [unicodedata.normalize('NFC', ZW.sub('', w)) for ln in open(copy, encoding='utf-8') if not ln.startswith('### ') for w in ln.split()]
    flags = []
    sm = difflib.SequenceMatcher(None, P, W, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == 'equal':
            continue
        a, b = P[i1:i2], W[j1:j2]
        if core(a) == core(b) or core(a).replace('ஶ', 'ஸ') == core(b).replace('ஶ', 'ஸ'):
            continue
        if op == 'replace' and len(a) == len(b) <= 3:     # a word for a word; joins and splits are style
            ta, tb = ta_words(a), ta_words(b)
            fa = min([freq[w] for w in ta] or [0])
            fb = min([freq[w] for w in tb] or [0])
            if fb <= 1 and fa >= 3 and tb:
                key, ti = where[j1]
                src, tk = srcs[key]
                if where[j2 - 1][0] != key:
                    continue
                s, e = tk[ti][1], tk[where[j2 - 1][1]][2]
                old = src[s:e]
                new = ' '.join(a)
                if core([old]) == core([new]):
                    continue
                if old.startswith('**') and old.endswith('**'):
                    new = '**' + new + '**'
                flags.append(dict(key=key, kind='witness', old=old, new=new,
                                  why=f'“{" ".join(tb)}” occurs nowhere else in the book; the other copy reads “{new}”, '
                                      f'a word the book uses {fa} times'))
            continue
        extra = a if op in ('delete', 'replace') and j1 > 1 else []   # (not the witness's title page)        # words only the witness has (P is on the left)
        if len(ta_words(extra)) >= 4 and len(a) > len(b) + 3:
            if core(extra) in vol_core or headings_only(extra):
                continue                        # a heading, or text the book has elsewhere
            n = len(a)
            if any(difflib.SequenceMatcher(None, core(a), core(P[x:x + n]), autojunk=False).ratio() >= 0.7
                   for x in (i1 - n, i2)):
                continue                        # the witness says the same thing twice running
            # where the witness's extra words go: after book word j1-1 (or before j1)
            jj = j1 - 1 if j1 > 0 else 0
            key, ti = where[jj]
            src, tk = srcs[key]
            lo = max(ti - 2, 0)
            s, e = tk[lo][1], tk[ti][2]
            ins = ' '.join(a)
            if op == 'replace':
                # the book's words in the hunk are replaced by the witness's: cover them in old
                kj, tj = where[j2 - 1]
                if kj != key:
                    continue
                s, e = tk[lo][1], tk[tj][2]
                old = src[s:e]
                pre = src[s:tk[ti][2]] if j1 > 0 else ''
                new = (pre + ' ' + ins).strip()
            else:
                old = src[s:e]
                new = old + ' ' + ins
            flags.append(dict(key=key, kind='witness', old=old, new=new,
                              why=f'the other copy has {len(extra)} words more here, found nowhere in this volume: '
                                  'a line the book may have lost (the eye skipping between two like phrases)'))
    return flags


if __name__ == '__main__':
    fl = run(sys.argv[1], int(sys.argv[2]), sys.argv[3])
    textbook.write_tsv(sys.argv[4], fl)
    c = collections.Counter('gap' if 'words more' in x['why'] else 'word' for x in fl)
    print(len(fl), 'flags', dict(c), file=sys.stderr)
