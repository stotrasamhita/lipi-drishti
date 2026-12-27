# Gita Press text, decoded from the legacy Chanakya font layer

Machine output of `helper-scripts/chanakya2unicode.py` and `helper-scripts/mulam.py`
over the Gita Press PDFs (PageMaker 6.5 / Distiller 5). **No proof-reading pass, and
none of the house conventions** (avagraha, consonant-final splitting, ṇatva) applied:
the text follows the print, including its own spellings and its line breaks.

* `mulam/` — the Devanāgarī root text alone: no translation, no commentary, no running
  heads, no page numbers (`mulam.py`). Read column by column, so the Rāmāyaṇa's
  two-column verse pages come out in verse order, and filtered by type size, so the
  Bhāgavata keeps its Sanskrit speaker tags (सूत उवाच) and not the Hindi ones, and
  Stotraratnāvalī keeps the colophon that closes each stotra. The
  front matter goes with its parenthesised folios, and a plate goes with its caption
  (a page carrying a full-page image whose every line is set larger than the verse).
  One printed line per output line: runs shown at one height in one column are joined
  (never across the second column's left edge), and a line holding nothing but a number
  is folded into the line above it. A sarga's colophon, printed under both columns at
  the foot of the page, is read after them, not at the end of the left column. Verse
  numbers are as the book prints them — the Rāmāyaṇa closes them (॥२४॥), the Bhāgavata
  opens them only (॥९), and nothing is added. What still leaks: the Bhāgavata's Hindi
  ārati (19 lines, printed twice) and Stotraratnāvalī's title page and contents heading.
* `full/` — everything the text layer holds, Devanāgarī, Hindi and English together,
  with a `=== page N ===` marker per PDF page.

Decoded 2026-12-15 with chanakya2unicode at commit 9c53a6b; the mulam files
regenerated 2026-12-16 with mulam.py at commit 86648e4. **Decoded again on
2026-12-27** from the same PDFs (sha256 below all match) after a bug found while
writing the Vedic Literature Collection decoder: a TJ array whose strings contain
`]` was skipped whole, so its text was dropped. The ten PDFs were re-fetched and
re-decoded, and the whole output compared with the old:

* **all ten `mulam/` files are byte-identical** — the dropped runs were all in the
  Hindi and running-head layer, which the mulam filter leaves out anyway;
* the seven Rāmāyaṇa `full/` files are byte-identical too;
* three `full/` files gained text and lost none: `stotraratnavali.txt` +1,371
  characters (Hindi translation lines carrying bracketed glosses), Bhāgavata 1–8
  +3,432 and 9–12 +2,070 (the `[अ० N` chapter markers in the running head, and the
  verse lines they were written with). Audit over all ten books
(12.5 M glyphs): ~100 unresolved glyphs, all but one in the English/footnote layer, and
three structural flags (one `ं्`, two mātrā-initial lines, all in Bhāgavata 1–8).
Known unresolved Devanāgarī glyph: `⟨ccedilla⟩` on Ayodhyā p263 (one occurrence), left
as a marker rather than guessed.

This branch is text only; it is kept off `main` on purpose. The PDFs are not in the
repo. sha256 of the sources:

```
    165e2e9dec55d2f2ec7b05efcb66cab8efc43aa86e82423537d24d8232e586ae  1-BalaKandam.pdf
    81d3ab6f6cdf9f3255e198c6d12d379c3a40e1256208abbc104ed39a55397615  2-AyodhyaKandam.pdf
    050a70243367e6ec3d6dce7d11f34cf865c1bb725bb95af59cd19bbf6007bf9f  3-AranyaKandam.pdf
    1357555bed5f7471254f06c615d62060a51d4a83474027c868168d5a6510a8ac  4-KishkindhaKandam.pdf
    2f2750d086786f6a05493ecde035975bf38333aab0fdd6967df4435ea4650ba6  5-SundaraKandam.pdf
    a6eabe9beb1e20a753fc3f6016c949b18d33f1060f036bcc10c12590987b82f7  6-YuddhaKandam.pdf
    d4ab7bd34637be82afca63b41e1ac41ec0073ed52718b6b78b95de12dd8803b1  7-UttaraKandam.pdf
    b71e7b3ac44147485efff88b699ace797dd3fedff56be6b5c63e1685f8b66339  श्रीमद्भागवतम्-१-८.pdf
    b59005a2bab326fa94a1d5c50df581a05236d4046eb666ef02bf96a038ac8ba6  श्रीमद्भागवतम्-९-१२.pdf
    ec700a5c558745be73b324c8995c38c47c96c5d3ea2f7d27016463b50ae6163f  0052 Stotraratnawali.pdf
```
