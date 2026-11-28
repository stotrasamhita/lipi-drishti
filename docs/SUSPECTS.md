# Suspect checks

Every check in `lipi/suspects.py`: what it asks, what it suggests, its known false hits. **A new check gets
an entry here in the same change.** Scores add up when several checks flag the same span; the review page
goes through suspects in page order, and the score only colours the boxes.

| kind | check | score | suggests | false hits |
|---|---|---|---|---|
| `conf` | word confidence < 0.60 (`word_min`) | (0.60 − c)·25 + 1 | – | many: see the measurement below |
| `conf` | some (not all) characters < 0.40 (`sym_min`) | 1 + number of weak characters | – | broken type, faint ink |
| `confusion` | a row of `data/confusions.tsv` matches the word | weight × 1.5 | the regex replacement | real words that look like the misreading (राशी, ताने): those rows have low weights |
| `punct` | rows of confusions.tsv with kind `punct`: ASCII `\|`, `1`, `l` for । and `\|\|`, `11` for ॥ | weight × 1.5 | । / ॥ | a real number 1 or 11 (in Latin digits) |
| `script` | Devanagari mixed with Latin or another Indic script; ASCII digits in a Devanagari word | 4–6 | – | transliterated names in Latin |
| `script` | characters not used in Sanskrit (`--lang sa`): ॅ ॉ ॆ ॊ ऑ ऍ ऎ ऒ ऱ ऴ nukta | 5 | – | Marathi or Hindi passages: set `--lang hi` |
| `script` | Vedic accents ॑ ॒ in a text without svaras | 4 | – | none: pass `--vedic` for Vedic texts |
| `script` | a word starting with a vowel sign or mark; two vowel signs in a row; virama followed by a sign; anusvara/visarga before a vowel sign; one character three times | 3–5 | – | rare |
| `script` | an invisible character (ZWJ, ZWNJ, soft hyphen, BOM) | 3 | – | ZWJ/ZWNJ meant to control a conjunct's shape |
| `hyphen` | a word hyphenated at a line end (Vision's HYPHEN break) | 1.5 | the two halves joined | a dash that opens a quotation |
| `layout` | a line at the top or bottom of the page with only digits and punctuation | 2 | delete the line | a verse number alone on the last line |
| `layout` | a top/bottom line that recurs (digits ignored) on ≥ 3 pages: running head or foot | 2 | delete the line | refrains at a page's end |
| `rare` | a word seen once in the book that differs by one character from a word seen ≥ 5 times (only for books of 2,000+ words) | 1.5 | the frequent words | real rare forms (vibhakti variants): low score on purpose |

`data/confusions.tsv`: one known misreading per row (regex over one word, replacement, weight 1–5, note,
source, optional kind). Rows whose pattern has no Devanagari (ASCII strokes for dandas) only apply to pages that are
mostly Devanagari. Seeded from `smriti-kaustubha/docs/ocr-errors.md`. Add a row whenever a book shows a
recurring misreading, then `lipi suspects BOOK` again.

Not here, by design:
- **Proofreader checks** (gold words, n-grams, metre, consonant splits): run `proof.py` on `clean.txt`.
  Mapping its hits back to word boxes is planned (docs/PLAN.md, step 3).
- **A proofreading pass** reading the page images: it writes `suggestions/*.json`.

## Measured on the Vrataratnakara (2026-11-28)

The Phase G rows (proofreader findings in the texts made from this OCR; 258 of 363 located in the OCR)
against Vision's confidences. Word confidence hardly separates them: < 0.80 flags 17% of all words and
catches 14% of the rows; < 0.60 flags 2% and catches 2%. The lowest character confidence does somewhat
better: < 0.5 flags 4% of words and catches 11% of the rows. Hence the low thresholds and low scores:
confidence is a weak signal for this kind of print. The known confusions, the proofreader checks and a
reading against the page image matter more. Caveat: the rows are mostly word-check flags, not all
confirmed errors.
