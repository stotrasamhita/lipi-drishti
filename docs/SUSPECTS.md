# Suspect checks

Every check in `lipi/suspects.py`: what it asks, what it suggests, its known false hits. **A new check gets
an entry here in the same change.** Scores add up when several checks flag the same span; the review page
goes through suspects in page order, and the score only colours the boxes.

| kind | check | score | suggests | false hits |
|---|---|---|---|---|
| `conf` | word confidence < 0.60 (`word_min`) | (0.60 − c)·25 + 1 | – | many: see the measurement below |
| `conf` | some (not all) characters < 0.40 (`sym_min`) | 1 + number of weak characters | – | broken type, faint ink |
| `second` | Kraken only: another letter had probability ≥ 0.10 in some place, or a letter ≥ 0.15 was left out | 1 + 5p | – (see `lipi proof`) | about half: see "Grantha print" below |
| `differ` | read with Bodhan too: Kraken's letters for the word are not Bodhan's (on a page with svaras, only where Bodhan is also unsure, < 0.90); or Bodhan lost its place on the line | 2–6 | Kraken's reading (none if it would lose svaras) | see "Two readers" below |
| `confusion` | a row of `data/confusions.tsv` matches the word | weight × 1.5 | the regex replacement | real words that look like the misreading (राशी, ताने): those rows have low weights |
| `punct` | rows of confusions.tsv with kind `punct`: ASCII `\|`, `1`, `l` for । and `\|\|`, `11` for ॥ | weight × 1.5 | । / ॥ | a real number 1 or 11 (in Latin digits) |
| `script` | Devanagari mixed with Latin or another Indic script; ASCII digits in a Devanagari word | 4–6 | – | transliterated names in Latin |
| `script` | characters not used in Sanskrit (`--lang sa`): ॅ ॉ ॆ ॊ ऑ ऍ ऎ ऒ ऱ ऴ nukta | 5 | – | Marathi or Hindi passages: set `--lang hi` |
| `script` | Vedic accents ॑ ॒ in a text without svaras | 4 | – | none: pass `--vedic` for Vedic texts |
| `script` | a word starting with a vowel sign or mark; two vowel signs in a row; virama followed by a sign; anusvara/visarga before a vowel sign; one character three times | 3–5 | – | rare |
| `script` | an invisible character (ZWJ, ZWNJ, soft hyphen, BOM) | 3 | – | ZWJ/ZWNJ meant to control a conjunct's shape |
| `hyphen` | a word hyphenated at a line end (Vision's HYPHEN break) | 1.5 | the two halves joined | a dash that opens a quotation |
| `layout` | a line at the top or bottom of the page with only digits and punctuation, unless the page's printed number is known and is another | 2 | delete the line | a verse number alone on the last line |
| `layout` | a top/bottom line that recurs (digits ignored) on ≥ 3 pages: running head or foot | 2 | delete the line | refrains at a page's end |
| `rare` | a word seen once in the book that differs by one character from a word seen ≥ 5 times (only for books of 2,000+ words) | 1.5 | the frequent words | real rare forms (vibhakti variants): low score on purpose |

`data/confusions.tsv`: one known misreading per row (regex over one word, replacement, weight 1–5, note,
source, optional kind). Rows whose pattern has no Devanagari (ASCII strokes for dandas) only apply to pages that are
mostly Devanagari. Seeded from `smriti-kaustubha/docs/ocr-errors.md`. Add a row whenever a book shows a
recurring misreading, then `lipi suspects BOOK` again.

## Proofreader checks (`lipi proof`, suggestions/proofreader.json)

| kind | check | suggests | notes |
|---|---|---|---|
| `word` | the proofreader's word score against gold (unknown word, unseen character trigram, a likelier near-spelling, one edit from a gold word) | the proofreader's suggestion | same threshold as `proof.py check` |
| `metre` | a verse that does not scan (`\twolineshloka` built from the OCR: text closed by ॥ that splits at one । into two halves of 13–48 syllables, ratio ≤ 4:3) | – | the reasons mark the offending syllables («») and give the pattern; the span is the whole verse |

| `second` | Kraken only: the reader's second choices, combined over the whole word and weighed with gold's letter model (`second_readings`), give a likelier word | up to 3 readings | nearly always a wrong word, but the suggestion is often only part of the correction |
| `dva-cha` | Grantha only: द्व and च look alike in the print; gold's letter model prefers the other one by more than 4 (natural log) | the word with the other one | words cut at a line end |

The input is the OCR with the current decisions applied (run `lipi auto` first, so ASCII dandas and running
heads are gone) and words broken at a line end joined, also across a page
turn (Vision seldom marks the break: the hyphen is usually just the last character of the line). The `rare`
check joins them the same way. `lipi proof` also drops `rare` and confidence-only suspects
on words gold knows (the proofreader's key), e.g. स्थानं, which the `rare` check alone took for a misreading
of स्नानं. Not run here: the consonant-split checks (`freeword.py`, `tjoin.py`) and the corpus checks; they
read the .tex texts.

## A second text (`lipi witness`, suggestions/witness.json)

Compares the book with a typed copy or another edition of the same work, letter by letter, spelling conventions aside
(`lipi/witness.py`). The text is kept in `books/<id>/witness/`, with its source and licence on `#` lines.

| kind | check | suggests | false hits |
|---|---|---|---|
| `witness` | the two differ only as look-alike letters do (`LOOKALIKE`: व/ब, प/ष, श्च/श्व, a lost र or anusvara …), and gold does not know the OCR's word or the OCR was unsure | the second text's word in the book's spelling | about 4 in 10: the other edition's variants (दृष्टा / दृष्ट्वा) |
| `witness-variant` | they differ otherwise, on a word flagged already | the second text's word | most: real variants |

Where the two agree, items resting on doubt alone (`conf`, `rare`, `word`, `metre`, `confusion`) are dropped. Run it again after
`lipi suspects` or `lipi proof`, which write those lists anew.

Measured on the Padmapurāṇa, Māghamāhātmya (2027-01-01; 10 of 33 chapters are on Wikisource, 7,601 words that agree or look
misread, those differing otherwise left out): 3% of words misread; of `conf` flags 13% (19% on words gold does not know), of
`rare` 13% (33%), of all words gold does not know 6%. The systematic misreadings of this type: श्च read as श्व, च or थ;
क्व as क; न्त्र as त्र; स्न as स्त्र; द्यु as यु; द्द, ग्न and घ्न as द, न and न्न.

## Auto-resolved (`lipi auto`)

Mechanical suspects decided without asking, as decisions with `"by": "auto"` and the `rule`; each can be
un-resolved on the review page (one, or a whole rule in the decisions drawer), and an un-resolved one is never
re-applied (`auto_declined`). `lipi auto BOOK --undo` removes them all. Never touches a span the editor decided.

| rule | when | becomes |
|---|---|---|
| `punct: \| → ।`, `punct: \|\| → ॥`, `punct: ।। → ॥` | the whole word, on a mostly-Devanagari page | । / ॥ |
| `punct: 1 → ।`, `punct: 11 → ॥` (also l, I) | between Devanagari words or at a line end, not alone on its line, no Latin letter or digit next to it, box at least 1.2× as tall as wide | । / ॥ |
| `layout: page number` | a digits-only line (spaces and stray . : * " allowed) in the top band (see below) or bottom band (starts below 93%), whose value = PDF page − an offset that ≥ 3 such lines within 8 pages agree on (so it may shift inside a book); with no such agreement nearby, the offset most lines of the book agree on (≥ 3, and ≥ 1 page in 20: three verse numbers at the foot of the page once agreed by chance) | deleted; the number goes to pages.json |
| `layout: running head` / `running foot / signature mark` | a line in the top (bottom) band whose text, digits and punctuation removed, recurs in that band on ≥ 3 pages, or is within 2 character edits of such a line (an OCR-garbled head); or, in the top band, a section name set off by a square bracket (`[ सौंदर्यलहरी`, `देवीसूक्तम् ]`), no danda in the line, when ≥ 3 pages have one | deleted |

The top band is a line ending above 7.5% of the page height, or deeper if the book's own page numbers sit lower:
just below the 98th percentile of the page-number lines that nearby pages confirm (at least 10 of them; never
below 15%). A scan with a margin so wide that the print begins below 15% is measured from where the print usually begins
instead: the numbers are looked for in the next 5% (Padmapurāṇa, heads at 18–21%). Below 7.5%, a line with a danda is never taken for a head: it is verse, or a section title (गायत्रीस्तोत्राणि ।), unless the line has the form
`number chapter ] book ।` (`२२१ एकविंशत्यधिकद्विशततमोऽध्यायः ] पद्मपुराणम् ।`). A shift of the offset inside a book (`offsets` in pages.json) points to missing or repeated leaves.

Position matters: ॥ श्रीरस्तु ॥ at the head of a chapter recurs on 15 pages of the Vrataratnakara but sits
below the head band, so it stays. Left for review: page numbers that do not fit the offset (a misread
number), heads seen on fewer than 3 pages, stamps.

## Reading the print (`lipi suggest`, suggestions/claude.json)

A proofreading pass reads each page image against the OCR and records what it finds in a TSV
(`books/<id>/passes/*.tsv`), added with `lipi suggest BOOK FILE.tsv`. Kinds: `claude` (the print clearly
differs: suggests the print's reading), `claude-doubt` (the print is unclear or itself faulty),
`claude-ok` (a flagged word checked and found right: helps clear false alarms). `pages_read` lists the
pages done. Pilot, Vrataratnakara p.150: 9 differences, 7 of them flagged by no other check.

Not here, by design:
- **The consonant-split and corpus checks**: run on the texts made from `clean.txt`, as for any text.
- **A proofreading pass** reading the page images: it writes `suggestions/*.json`.

## Grantha print, read with Kraken (measured 2026-12-30)

Eight pages kept out of training (Gaṅgāvataraṇam PDF 8, 16, 24, 33, 40; Vratacūḍāmaṇi 80, 360, 364): 981 words, 220 with an
error, 531 letters wrong. Judged against a reading not yet checked by the editor, so the numbers are approximate; the weight and margins
were chosen on the same pages.

| kind | words flagged | really wrong | share of wrong words | first suggestion exactly right |
|---|---|---|---|---|
| `conf` | 65 | 58 | 26% | – |
| `second` | 287 | 161 | 73% | 22 |
| `word` | 212 | 140 | 64% | 23 |
| `dva-cha` | 8 | 7 | 3% | 3 |
| all together | 363 | 190 | 86% | 31 |

So the flags find most errors, but the reading must usually be typed: most wrong words have two or more wrong letters.
`dva-cha` on gold left out of the index (862 letters): 5 false flags; it catches 88% of च swapped to द्व and 82% of the reverse.

## Two readers: Kraken and Bodhan (measured 2026-12-31)

Lines kept out of the training of both models. The text is Bodhan's; a word counts as wrong when a letter is (svaras and spaces are
left out). The labels of the first two books are readings not yet checked by the editor, so those numbers are approximate.

| lines from | words | wrong, Kraken | wrong, Bodhan | `differ` flags | share of Bodhan's wrong words flagged | Kraken's reading right |
|---|---|---|---|---|---|---|
| Gaṅgāvataraṇam, 120 lines | 685 | 7% | 2.6% | 54 | 89% | 10 |
| Vratacūḍāmaṇi, 80 lines | 282 | 31% | 31% | 96 | 78% | 25 |
| Taittirīya, 377 lines | 1,738 | 49% | 2.4% | 837 | 98% | 4 |

On Vedic text Kraken is wrong too often to argue, hence the rule that Bodhan must be unsure as well: with it, `differ` and
`conf` together mark 96 of those words and hold 55% of the wrong ones. When both readers make the same mistake nothing is flagged.
Covers and tables of contents confuse both readers; leave them out with `--pages`.

## Measured on the Vrataratnakara (2026-11-28)

The Phase G rows (proofreader findings in the texts made from this OCR; 258 of 363 located in the OCR)
against Vision's confidences. Word confidence hardly separates them: < 0.80 flags 17% of all words and
catches 14% of the rows; < 0.60 flags 2% and catches 2%. The lowest character confidence does somewhat
better: < 0.5 flags 4% of words and catches 11% of the rows. Hence the low thresholds and low scores:
confidence is a weak signal for this kind of print. The known confusions, the proofreader checks and a
reading against the page image matter more. Caveat: the rows are mostly word-check flags, not all
confirmed errors.

## Text books: notes on text.html (`proofreader/corpus-checks/textflags.py`, books/<id>/flags/)

A text book (existing typed text, `kind: "spelling"`, deivattin-kural) has no OCR and so no suspects. Its
checks are flags, shown under each block on `text.html`: one-letter slips and leftovers (`prose.py`),
Sanskrit found in the Devanāgarī corpus (`goldverse.py`), a verse quoted differently elsewhere
(`verses.py`), and a second copy of the text (`witness.py`). They are described, with what they found,
in `proofreader/corpus-checks/METHODS.md` (27–31); tests in `tests/test_textchecks.py`. A flag never
changes the text: "Use this" opens the reviewer's edit with the proposal in place, and the edit is a text
decision like any other.

