"""textflags.py BOOK [--witness VOL=COPY.txt ...] [--no-corpus] — every check's flags, for text.html.

Runs prose.py, verses.py, goldverse.py (unless --no-corpus: it needs the StotraSamhita text repos) and,
for each volume given a second copy, witness.py, and writes books/<id>/flags/<vol>.json and
flags/index.json. `lipi publish` uploads them with the text; the page shows each flag under its block.

A flag (lipi-drishti/flags@1): {id, key, kind, old, new, why}. key is the block's text-decision key;
old is the text in the block it is about (the page hides a flag whose old is no longer in the block,
so a re-export after corrections drops what was fixed); new is the proposal or null; id is a hash of
key, kind, old and new, so a flag keeps its id, and a reviewer's "not a mistake" (decision
'<key>.x<id>'), across re-runs.
"""
import argparse
import collections
import datetime
import hashlib
import json
import os
import re

import goldverse
import prose
import textbook
import verses
import witness

KINDS = {   # kind: (label on the page, what it means), in the order the page lists them
    'witness': ('other copy', 'the second copy of the text reads differently here'),
    'sanskrit': ('Sanskrit', 'the verse found in the Devanāgarī corpus'),
    'verse': ('quoted again', 'the same verse reads differently where it is quoted again'),
    'slip': ('slip?', 'a word found only here, one letter from a common word'),
    'quote': ('quotes', 'quotation marks that do not pair up'),
    'footnote': ('footnote', 'a footnote marker or note without its pair'),
    'link': ('old link', 'a link left over from the web pages'),
    'unicode': ('typing', 'a letter typed in a way that does not search'),
}


def fid(f):
    return hashlib.sha1('\x1f'.join(str(f.get(k) or '') for k in ('key', 'kind', 'old', 'new')).encode()).hexdigest()[:8]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('book')
    ap.add_argument('--witness', action='append', default=[], metavar='VOL=COPY.txt')
    ap.add_argument('--no-corpus', action='store_true')
    a = ap.parse_args()
    flags = prose.run(a.book) + verses.run(a.book)
    if not a.no_corpus:
        flags += goldverse.run(a.book)
    for w in a.witness:
        v, path = w.split('=', 1)
        flags += witness.run(a.book, int(v), path)
    order = {k: i for i, k in enumerate(KINDS)}
    seen, by_vol = set(), collections.defaultdict(list)
    for f in flags:
        f = dict(id=fid(f), key=f['key'], kind=f['kind'], old=f['old'], new=f.get('new'), why=f['why'])
        if f['id'] in seen:
            continue
        seen.add(f['id'])
        by_vol[int(f['key'].split('.')[0])].append(f)
    out = os.path.join(textbook.book_dir(a.book), 'flags')
    os.makedirs(out, exist_ok=True)
    nat = lambda k: [int(x) if x.isdigit() else x for x in re.split(r'(\d+)', k)]
    vols = []
    for v in sorted({x['vol'] for x in textbook.volumes(a.book)}):
        fl = sorted(by_vol.get(v, []), key=lambda f: (nat(f['key']), order.get(f['kind'], 99)))
        with open(os.path.join(out, f'{v}.json'), 'w', encoding='utf-8') as fh:
            json.dump(dict(schema='lipi-drishti/flags@1', vol=v, flags=fl), fh, ensure_ascii=False, separators=(',', ':'))
            fh.write('\n')
        vols.append(dict(vol=v, flags=len(fl), kinds=dict(collections.Counter(f['kind'] for f in fl))))
        print(f'volume {v}: {len(fl)} flags', dict(collections.Counter(f['kind'] for f in fl)))
    outline = [dict(vol=v['vol'], sections=[dict(n=s['n'], title=s['title'],
                                                 chapters=[c['id'] for c in v['chapters'] if c['sec'] == s['n']])
                                            for s in v['sections']])
               for v in textbook.volumes(a.book)]
    idx = dict(schema='lipi-drishti/flags@1', made=datetime.date.today().isoformat(),
               kinds=[dict(kind=k, label=l, about=d) for k, (l, d) in KINDS.items()],
               witness=sorted(int(w.split('=')[0]) for w in a.witness), volumes=vols,
               outline=outline)       # sections and their chapters, for the page's progress view
    with open(os.path.join(out, 'index.json'), 'w', encoding='utf-8') as fh:
        json.dump(idx, fh, ensure_ascii=False, indent=1)
        fh.write('\n')


if __name__ == '__main__':
    main()
