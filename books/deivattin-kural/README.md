# தெய்வத்தின் குரல்: text and spelling

Not an OCR book. The text of the edition lives in
[StotraSamhita/deivattin-kural](https://github.com/StotraSamhita/deivattin-kural); this folder holds the
text as exported from there, and the decisions made on it together, so collaborators can review them on the
shared site with a GitHub sign-in:

- the text, read and corrected block by block: https://stotrasamhita.github.io/lipi-drishti/text.html?book=deivattin-kural
- spelling normalisation, one word family at a time: https://stotrasamhita.github.io/lipi-drishti/spelling.html?book=deivattin-kural

| file | made by | |
|---|---|---|
| `manifest.json` | by hand | `"kind": "spelling"` |
| `rounds/<ROUND>.json` | `tools/spelling_rows.py` in deivattin-kural | one review round, about 100 word families |
| `rounds/index.json` | by hand (`lipi publish` rewrites the shared copy) | the rounds, in order |
| `text/<vol>.json.gz`, `text/index.json` | `tools/export_lipi.py` in deivattin-kural | the text: chapters split into blocks (paragraphs, verses, footnotes) as the edition's build splits them |
| `flags/<vol>.json`, `flags/index.json` | `proofreader/corpus-checks/textflags.py` | the machine's notes, shown under each block on text.html; `index.json` also has the sections and their chapters, for the progress view |
| `decisions.json` | `lipi pull` | every kind of decision below: **the work** |

## Spelling

Each row is one word as the book spells it, in all its forms (ஈச்வரன், ஈச்வரனுக்கு…), and the spelling
proposed under the edition's rules: ஶ for श, ஸ only in Sanskrit words, Sanskrit clusters (ப்ர, not பிர),
Tamil words in Tamil spelling. A row's key is its spelling family (stable across rebuilds of a round).

A decision (`lipi-drishti/decisions@1`, keyed by the row's key):

```json
{"kind": "spelling", "round": "N1", "from": ["சக்தி"], "old": "சக்தி", "new": "ஶக்தி",
 "suggested": "ஶக்தி", "status": "fix", "note": "", "at": "ISO"}
```

`fix` = change every listed spelling to `new` (the reviewer may have edited it); `keep` = the book's
spelling stays, for that word only, and nothing else changes (`new` is then the proposal declined); `doubt` = needs discussion (`note`).
deivattin-kural's apply step reads `decisions.json` and logs every change in its `changelog/`.

## Text

A text decision is keyed `<v>.<ss>.<ccc>.b<N>` (block N of the chapter, from 1) or `<v>.<ss>.<ccc>.t` (its title):

```json
{"kind": "text", "chapter": "7.02.002", "block": 3, "old": "…", "new": "…", "status": "fix", "note": "", "at": "ISO"}
```

`fix` = the block becomes `new`; `doubt` = flagged for discussion (`note` says why; `new`, if given, is a tentative
reading). `old` is the block as exported: when the text has changed since (a re-export after spelling changes),
the page says so, and the apply step carries the edit over word by word or lists it for a hand check.

## Notes and reading

The notes (flags) are questions the checks ask of a block: a word found only here one letter from a common
word, Sanskrit found in the Devanāgarī corpus (the Devanāgarī proposed), a verse quoted differently
elsewhere, the second copy of volume 1 reading differently, quotation marks, footnotes, leftover links.
`proofreader/corpus-checks/METHODS.md` (27–31) has how each is made and what it found. A flag is
`{id, key, kind, old, new, why}`; it is hidden once `old` is no longer in the block (fixed, or re-exported).

Two more kinds of decision, which the edition's apply step ignores (it applies only `text`):

```json
{"kind": "flag", "flag": "3fa2c1d0", "flagkind": "slip", "chapter": "1.04.001", "status": "ok", "at": "ISO"}
{"kind": "read", "chapter": "1.04.001", "at": "ISO"}
```

A flag decision is keyed `<block key>.x<flag id>`: `ok` = not a mistake, `used` = its proposal went into the
block's text decision (saved together). A read mark is keyed `<chapter>.read.<github name>`, one per reader;
the page's sections, sub-sections (runs of 12 chapters in sections of more than 24) and the progress view
count them.

To remake the notes after re-exporting the text (needs the StotraSamhita text repos for `goldverse.py`; the
second copy is the decoded calibre PDF of volume 1, not in the repo):

```bash
python3 helper-scripts/glyphnames2unicode.py DK-1.pdf > dk1.txt
python3 proofreader/corpus-checks/textflags.py deivattin-kural --witness 1=dk1.txt
```

## Commands

```bash
lipi publish books/deivattin-kural     # after adding a round, re-exporting the text or remaking the notes (needs the service key)
```

```bash
lipi pull books/deivattin-kural        # the decisions, into decisions.json
```
