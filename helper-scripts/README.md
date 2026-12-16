# helper-scripts

Standalone utilities that are *not* part of the OCR pipeline. They take an input
file and print a result; they never touch `books/<id>/`, `decisions.json` or the
shared store, and nothing in `lipi/` imports them.

## chanakya2unicode.py

```
python3 helper-scripts/chanakya2unicode.py BOOK.pdf --report > book.txt
python3 helper-scripts/chanakya2unicode.py BOOK.pdf --pages 45,104
```

Recovers Unicode text from the legacy 8-bit font layer of Gita Press PDFs, so
such a book needs no OCR at all — the text is already in the file, just not in
Unicode. Needs only `pypdf`.

Two font families are decoded, and **which table is used is decided per glyph,
not per file or per line**:

| Family | What it is | Output |
|---|---|---|
| Chanakya, Balram | legacy 8-bit Devanāgarī | Unicode Devanāgarī |
| Nalandatim, Nalandahel | Roman transliteration faces (Times / Helvetica clones) | Latin with IAST diacritics |
| DingbitsThree, ZapfDingbats | ornaments | dropped |

This split is the one mistake the tool cannot make loudly. A Nalanda run decoded
with the Chanakya table yields confident nonsense rather than an unresolved
marker — `OE` is *da* in Chanakya and *ḍ* in Nalanda — and in the Vālmīki
Rāmāyaṇa 76% of the glyphs are Nalanda, with 76 of its 105 glyph names colliding
with Chanakya's. A single line switches families mid-way (Sanskrit verse, then
its English translation), so runs are split per glyph before decoding. Unknown
font families are therefore listed explicitly and never guessed.

**Book tested:** `0052 Stotraratnawali.pdf` (Stotraratnāvalī), 287 pages, PDF 1.4,
PageMaker 6.5 → Acrobat Distiller 5.0.5, sha256 `ec700a5c…0ae6163f`.

**Result:** 345,534 glyphs decoded, **0 unresolved**, 280,679 Devanāgarī characters.
No `[?]`, no guesses left in the output.

## Why the text layer looks like garbage

The book was typeset before Unicode, in **Chanakya**, a legacy 8-bit Devanāgarī
Type 1 font (plus ChanakyaBold / Italic / BoldItalic, Balram, DingbitsThree). The
PDF stores the *keystrokes*, not the characters. Three apparent shortcuts all fail:

| Shortcut | Why it fails |
|---|---|
| A global byte→character table | Each subset carries its **own** `/Differences`; one byte means different glyphs in different subsets (350 cross-subset conflicts). |
| The `/ToUnicode` CMaps | They map back to the Latin/symbol code points (`0x01→◊`, `0x05→∆`, `0x08→π`) — i.e. they *produce* the garbage. |
| The glyph names | They are stock Latin/symbol names (`/apple`, `/lozenge`, `/summation`, `/Delta`, `/pi`): the font parks Devanāgarī shapes in Latin slots, so the names carry no meaning. |

So the content stream must be walked **font by font**, each byte resolved through
the `/Differences` of the font active at that point, and glyph *names* mapped to
Devanāgarī. That is what `chanakya2unicode.py` does.

## The font model (the part worth keeping)

Chanakya is **glyph-level, not syllable-level**. Reconstructing Unicode needs five rules:

1. **Stemless consonants + a shared vertical bar.** A `STEM` glyph is drawn without
   its vertical stroke. *Bare* it is the **half form** (consonant + `U+094D`);
   followed by the bar glyph (`Ecircumflex`) it is the **full consonant**; a further
   bar is `ा`. This single rule separates e.g. `श्` from `श` from `शा`.
   Self-stemmed glyphs (`CONS`) instead read a following bar as `ा`.
   *Diagnostic:* the bar-following rate is sharply bimodal — true stems 79–100%,
   self-stemmed 0–41%.
2. **Bar+hook composites.** `Ugrave` and `dotlessi` are a bar *with* a vowel hook.
   After a bare stem the bar completes the letter and only the hook remains
   (`े` / `ै`); otherwise they read `ो` / `ौ`. This is why `daggerdbl+Ecircumflex+Ugrave`
   is शो (शोभा) but `daggerdbl+Ugrave` is शे (शेखर).
3. **Pre-posed signs.** `ि` (and `िं`) are written *before* their cluster and must be
   emitted *after* it — after the whole conjunct, not after a half form
   (मल्लिका, not मलिलका), and after a rakār (तुषाराद्रि, not तुषारादि्र).
4. **Detached reph.** The reph glyph is drawn *after* the cluster it precedes, so it
   is inserted before the **start of that cluster**, not before its last consonant
   (ऊर्ध्वम्, not ऊध्र्वम्; चातुर्वर्ण्यं, not चातुर्वण्र्यं).
   `Idieresis` and `Igrave` are reph **+ pre-posed i in one glyph**, and the two parts
   go opposite ways: the reph onto the cluster just closed, the `ि` onto the one that
   follows (कीर्ति, महर्षि, पूर्ति, चतुर्विंशति). 2,164 of them in two books.
   The same hook after इ spells ई (कोई, ईश्वर), not a reph.
5. **The anusvāra is pre-posed too.** `ं` / `ँ` are drawn ahead of the cluster they are
   read after: after a bare stem (तस्मिंस्त्वां, not तसिंमस्त्वां), with a pre-posed `ि`
   (मुक्तिं, not मुंक्ति), and before a rakār or a post-base consonant (शीघ्रं, अग्निं).
   A bar may reach *past* one to complete its stem (सं). PageMaker also draws it twice
   for fake bold, which is one sign, not two.
6. **Zero-width spacers and CR line wraps** (`U`, `section`, `Ocircumflex`, byte `0x0D`)
   occupy a slot but contribute nothing — and the bar look-ahead must see *past* them,
   or `शरण` comes out as `शरण्ा`.

A justified line can break **between a pre-posed mātrā and its consonant**, which lands
them in two different runs; such runs are joined before decoding (`merge_dangling`).

`ो` is also composed as `ा`+`े` in places, so the output is normalised
(`ाे→ो`, `ाै→ौ`, `अा→आ`, `इी→ई`, runs of `्` collapsed).

Two traps worth recording: codes absent from `/Differences` are plain ASCII (page
numbers, the book code `1629`), and the `Tf` resource-name pattern **must allow
underscores** — `/T1_0`-style names cost 12 pages (4.3% of the book) before that was fixed.

## mulam.py

```
python3 helper-scripts/mulam.py BOOK.pdf > mulam.txt
python3 helper-scripts/mulam.py BOOK.pdf --pages 45-60 --page-marks
python3 helper-scripts/mulam.py BOOK.pdf --commentary     # the Hindi instead
python3 helper-scripts/mulam.py BOOK.pdf --weight any     # all Devanagari
```

The root text alone: no translation, no commentary, no running heads, no page
numbers. It decides from the typesetting rather than from the words:

* **family** separates scripts — keeping Devanagari drops an English
  translation. Per glyph, since one line carries a verse *and* its translation.
* **style and size** separate the text from the apparatus. The mulam is bold at
  one size per book (14pt in the Rāmāyaṇa kāṇḍas, 16 in the Bhāgavata, 17 in
  Stotraratnāvalī), learnt from the book: the bold size carrying the most
  characters. Weight alone is not enough — the Bhāgavata sets its Hindi speaker
  headings (`सूतजी कहते हैं—`) in bold too, one point smaller, which is why they
  were landing in the mulam while the Sanskrit `सूत उवाच` was not: that is set in
  **italic** Chanakya, which in every book checked is Sanskrit and never Hindi,
  so italic is kept whatever its size. A heading *larger* than the verse size is
  kept (`एकादशः सर्गः` is 20pt against a 14pt verse); a bold line smaller than it
  is apparatus. `--weight any` turns the whole filter off, `--commentary` takes
  the Hindi instead.
* **position** gives the reading order and drops the furniture.
  * Two columns are read one after the other. The Rāmāyaṇa sets its verses in
    two columns, so sorting a page by height alone interleaves them — p101 of
    the Ayodhyā-kāṇḍa came out 1, 5, 2, 6, 3, 7, 4, 8. Lines that start right of
    the page centre are emitted after those left of it, but only when both sides
    cover the same band, so a centred heading is not mistaken for a column.
  * The position must be computed properly: PageMaker puts the point size in the
    text matrix (`14 0 0 14 2.4 631.8 Tm`), so a `Td` or `T*` line advance is in
    text-space units and has to be multiplied by that scale — unscaled, whole
    blocks of a page collapse onto one height and shuffle.
  * **Front matter goes.** Gita Press folios the front matter in parentheses —
    `(४)`, `(41)` — and the body with a bare number beside a running head, so the
    front matter is every page up to the end of that run of folios: title page,
    dedication, contents, and the pūjā and māhātmya extracts printed before the
    text. A parenthesised number elsewhere is not front matter (the last page of
    the Bhāgavata carries `(१०२४)`), and the title page itself has no folio, so
    the run is taken from the front of the book. `--keep-front` keeps it all.
  * A running head is a line recurring at one position in the page's top band;
    a page number is digits alone there. This cannot be done on the text: a page
    number followed by a heading reads as a single number (page ४६ before
    heading १५ becomes `४६१५—`). With the size filter on, the head is dropped by
    its size, so the recurring-line rule is used only under `--weight any`,
    where it cannot eat a real heading or speaker tag.
* repeated draws at one position are collapsed, since PageMaker fakes bold by
  overprinting.

Printed line structure is kept, one pada per line as the book sets it, and verse
numbers are kept. Nothing is normalised and no editorial convention is applied.

| Book | Lines | Verse numbers | Backward steps | Latin left |
|---|---|---|---|---|
| Stotraratnāvalī | 2,675 | 741 | 61 (8.2%) | 0 |
| Bāla-kāṇḍa | 4,823 | 2,346 | 29 (1.2%) | 0 |
| Ayodhyā-kāṇḍa | 9,435 | 4,423 | 28 (0.6%) | 0 |
| Araṇya-kāṇḍa | 5,352 | 2,548 | 30 (1.2%) | 0 |
| Kiṣkindhā-kāṇḍa | 5,529 | 2,529 | 19 (0.8%) | 0 |
| Sundara-kāṇḍa | 6,495 | 2,932 | 28 (1.0%) | 0 |
| Yuddha-kāṇḍa | 12,850 | 5,914 | 42 (0.7%) | 0 |
| Uttara-kāṇḍa | 7,523 | 3,652 | 12 (0.3%) | 0 |
| Bhāgavata 1–8 | 24,305 | 7,968 | 113 (1.4%) | 0 |
| Bhāgavata 9–12 | 19,592 | 7,213 | 68 (0.9%) | 0 |

"Backward steps" counts verse numbers that fall back by less than twelve — the
signature of two columns read across. Before the column and text-matrix fixes
the Rāmāyaṇa ran at 25–34%; what is left is sarga and chapter boundaries, where
the numbering restarts (every residual case sampled in the Uttara-kāṇḍa and the
Bhāgavata was one), and in Stotraratnāvalī the next stotra.

Known leaks, after the front matter is dropped: the Bhāgavata's Hindi ārati
(19 lines, on the page just past the last parenthesised folio), a plate caption
in some Rāmāyaṇa kāṇḍas (`ध्यानमग्न श्रीसीताजी…`, one line), and one bold Hindi
colophon in Stotraratnāvalī.

## Adding a book

1. Run with `--report`: it prints the glyph count and every unresolved name.
2. Run the structural audit (no `्`+vowel, no `ं्`, no doubled `्`, no line
   opening with a mātrā). Both must be clean before the text is trusted.
3. Resolve what is left from context. A new book uses conjuncts the last one did
   not: the Rāmāyaṇa needed ष्ट, ष्ठ, श्व, श्च, प्त, स्न, ष्ट्व, ल्ल, च्च, ज्ज
   and a post-base न, none of which occur in Stotraratnāvalī.

## Validation

* **22 verses from well-known stotras**, whose Devanāgarī came from sources
  independent of this PDF: **20 found verbatim**; the other 2 are present and
  character-correct, differing only in line layout (a heading run into the verse,
  and justified cover spacing).
* Independently checked passages: Rudrāṣṭakam (p45), Jayadeva's Daśāvatāra (p104),
  Govinda-Dāmodara stotra (p200), Śaṅkara's Ṣaṭpadī (p11), Śiva Tāṇḍava (p40,
  including `डमड्डमड्डमड्डमन्निनाद`), Mṛtyuñjaya verses (p287).
* **Structural audit over the whole text: zero** malformed clusters —
  no `्`+vowel, no `ं्`, no doubled `्`, no line beginning with a matrā.
  (This audit is cheap and is the right gate for the other books.)

Second book, *Śrīmad Vālmīki-Rāmāyaṇa* Bāla-kāṇḍa (281 pages, 860,116 glyphs):
**0 unresolved, no malformed clusters.** Bāla-kāṇḍa 1.1 reads
`ॐ तपःस्वाध्यायनिरतं तपस्वी वाग्विदां वरम्।` and the English
`Śrīmad Vālmīki-Rāmāyaṇa … [Bālakāṇḍa, Ayodhyākāṇḍa, Araṇyakāṇḍa and
Kiṣkindhākāṇḍa]`, both exact. Adding it did not change the Stotraratnāvalī
output by a single byte.

All ten Gita Press books to hand (12.5 M glyphs: Stotraratnāvalī, the seven
Rāmāyaṇa kāṇḍas, and the two Śrīmad Bhāgavata volumes) decode with **≈100 unresolved
glyphs in total** — 8 per million, all of them in the English/footnote layer (en dashes,
footnote markers) bar one Devanāgarī glyph — and a **structural audit of three flags in
all**, every one of them in Bhāgavata 1–8: no `्`+vowel, no doubled `्` or `ं`, one `ं्`
(मेढं्र) and two lines opening with a mātrā.
Per book: Ayodhyā 5, Araṇya 1, Kiṣkindhā 3, Sundara 32, Yuddha 4, Uttara 3,
Bhāgavata 1–8 50, Bhāgavata 9–12 42, Bāla 0, Stotraratnāvalī 0.

The Bhāgavata (Times/Helvetica for the Roman layer rather than Nalanda, and a Symbol
font) needed no new Devanāgarī glyphs: the same table carried over unchanged.

## Known limits

* Validated on **ten** books from the same shop. The table is keyed by glyph name, so it should carry
  over to other titles from the same shop, but each new book needs the `--report`
  unresolved count and the structural audit before its text is trusted.
* **Overprinting:** PageMaker fakes bold by drawing a heading several times, so a
  running head can appear five times over. That is in the PDF, not a decode error.
* **Layout, not characters:** headings run into the following verse on one line, and
  verse-internal line breaks follow the printed column, because the PDF marks no
  structure. Any import needs a splitting pass.
* The decoded text follows the **print**, including its own spellings. It has had no
  proof-reading pass and none of the house conventions (avagraha, consonant-final
  splitting, ṇatva) applied.

## Files

* `chanakya2unicode.py` — self-contained decoder: `python3 chanakya2unicode.py BOOK.pdf --report`
* `mulam.py` — the Devanāgarī root text alone, clean
* `stotraratnavali.txt` — the decoded book, one `=== page N ===` marker per page
* `table.py` / `walk.py` / `decode.py` — the same logic as separate modules
