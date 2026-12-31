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

Decoded again 2026-12-27, `full/` and `mulam/` both, with `chanakya2unicode.py` and `mulam.py` at commit
4743d15. Against the first decoding (2026-12-15): the anusvāra of महर्षिं and चतुर्विंश, long ॄ, vowel signs in
Unicode order (च्छ्रि, ऐ), rare glyphs, single and double quotes, words torn by a footnote number, letters typed in
the wrong weight, and the word spaces the print makes by moving the pen (most of the Hindi words that ran together).

This includes the TJ-array fix of the same day (8ea58e9: a TJ array whose strings contain `]` had been skipped whole).
It gave back Hindi and running-head text in three `full/` files: Stotraratnāvalī, Bhāgavata 1–8 and 9–12. The `mulam/`
files had lost nothing by it.

The two Bhāgavata files again 2026-12-30, with the decoder at commit 5b0e158: an anusvāra typed under a short i whose
syllable has its nasal already is dropped, since the page does not show it (किञ्चित्, not किञ्चिंत्): 40 lines of `mulam/`, 46 of
`full/`. The `mulam/` files of the other books come out the same with it.

Their `mulam/` files once more 2026-12-31, with `mulam.py` at commit 35473a2: a word space set at the height of a footnote
mark was lost (मुख्यैःपरिसेवितं); 382 lines have it back, and nothing else changes. The other books come out the same.

No unresolved glyph is left in `mulam/`; 24 are left in `full/`, in ornaments and the English layer, as markers rather than
guesses. What still looks wrong in `mulam/` is typed so in the print (भु्ङ्क्ते, Yuddha 92.43): `mulam.py --report`
and `chanakya2unicode.py --report` list such places.

This folder is text only, merged into `main` on 2026-12-31 (it was the `gitapress-text`
branch until then). The PDFs are not in the repo. sha256 of the sources:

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
