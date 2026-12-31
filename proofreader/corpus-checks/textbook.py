"""A lipi-drishti text book (books/<id>/text/<vol>.json.gz) as blocks, for the checks that read prose.

A text book is a book whose source is existing text rather than OCR (deivattin-kural): each volume is a
list of chapters, each chapter a title and blocks (paragraphs, ```verse LANG blocks, [^n]: footnotes),
split as the edition's build splits them. A block's key is the key of a text decision on text.html:
'<chapter>.t' for the title, '<chapter>.b<N>' for block N (from 1).

Every check reports flags in one shape, which textflags.py collects for the page:
  {key, kind, old, new, why}   old = the exact text in the block the flag is about (a word, a phrase, the
                               whole block); new = the proposed replacement, or None when there is only a
                               question; why = one line for the reviewer.
"""
import glob
import gzip
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
TA_WORD = re.compile(r'[஀-௿]+')
VERSE = re.compile(r'^```verse ?(\S*)\n([\s\S]*?)\n?```$')


def book_dir(arg):
    """BOOK (an id under books/) or a path to the book's folder."""
    if os.path.isdir(arg):
        return arg
    return os.path.join(REPO, 'books', arg)


def volumes(book):
    for p in sorted(glob.glob(os.path.join(book_dir(book), 'text', '*.json.gz')),
                    key=lambda p: int(os.path.basename(p).split('.')[0])):
        with gzip.open(p, 'rt', encoding='utf-8') as f:
            yield json.load(f)


def blocks(book):
    """(key, chapter, src) for every title and block, in book order."""
    for v in volumes(book):
        for c in v['chapters']:
            yield c['id'] + '.t', c, c['title']
            for i, b in enumerate(c['blocks'], 1):
                yield f"{c['id']}.b{i}", c, b


def verse(src):
    """(lang, body) for a ```verse block, else None."""
    m = VERSE.match(src)
    return (m.group(1), m.group(2)) if m else None


def prose(src):
    """The running text of a block for word checks: verse blocks and footnote markers left out."""
    if verse(src):
        return ''
    return re.sub(r'\[\^\d+\]:?', ' ', src)


def write_tsv(path, flags):
    with open(path, 'w', encoding='utf-8') as f:
        f.write('key\tkind\told\tnew\twhy\n')
        for x in flags:
            f.write('\t'.join(str(x.get(k) if x.get(k) is not None else '').replace('\t', ' ').replace('\n', ' / ')
                              for k in ('key', 'kind', 'old', 'new', 'why')) + '\n')
