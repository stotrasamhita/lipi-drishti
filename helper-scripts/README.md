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

Chanakya is **glyph-level, not syllable-level**. The decoder collects
everything drawn for one syllable and then writes it in Unicode order, whatever order it was typed
in. Reconstructing Unicode needs these rules:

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
   follows (कीर्ति, महर्षि, पूर्ति). 2,164 of them in two books. `Idieresis` is the same
   glyph **with an anusvāra** (महर्षिं, चतुर्विंश); `Igrave` has none.
   The same hook after इ spells ई (कोई, ईश्वर), not a reph.
5. **The anusvāra is pre-posed too.** `ं` / `ँ` are drawn ahead of the cluster they are
   read after: after a bare stem (तस्मिंस्त्वां, not तसिंमस्त्वां), with a pre-posed `ि`
   (मुक्तिं, not मुंक्ति), and before a rakār or a post-base consonant (शीघ्रं, अग्निं).
   A bar may reach *past* one to complete its stem (सं). PageMaker also draws it twice
   for fake bold, which is one sign, not two.
6. **Zero-width spacers and CR line wraps** (`U`, `section`, `Ocircumflex`, byte `0x0D`)
   occupy a slot but contribute nothing — and the bar look-ahead must see *past* them,
   or `शरण` comes out as `शरण्ा`.

7. **ॄ has no glyph.** It is ृ struck twice with the second hook moved *down* (about
   0.145 em, from the vertical offset of the `Td`): पितॄणां. Two ृ at the same height are
   fake bold and one sign (शृणु, पृथ्वी). `lower()` marks the lowered one.
8. **A word space may be a jump of the pen**, a number in the `TJ` array and no glyph
   (निशम्य च, मे बलम्). `shown()` reads a net jump of 0.24 em or more before a letter as a
   space; 0.10–0.23 only tightens a pair (वाङ्मुख). The jump is summed across signs of no
   width, and is unknown until a letter has been shown.
9. **Quotes** are single glyphs (‘ ’); two of them make “ ”.

What fits no rule is reported, not guessed: `chanakya2unicode.py --report` lists such places.
Over ten books they are slips of the typing (a vowel sign struck twice, a sign with no letter),
and the page shows them too: भु्ङ्क्ते, Rāmāyaṇa 6.92.43.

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
python3 helper-scripts/mulam.py BOOK.pdf --keep-plates    # keep plate captions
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
  **italic** Chanakya, which carries the Sanskrit speaker tag, Sanskrit prose and
  the colophon that closes a stotra. The books set all three at 14–15pt whatever
  their verse size, so the floor for italic is the verse size less 2.5pt but
  never more than 14: measured against the verse alone, Stotraratnāvalī (17pt
  verse, 14pt colophons) lost every `इति … सम्पूर्णम्।` in the book — 111 lines.
  Three Hindi italic tags come in with them (`अर्जुनने पूछा—`), and a lower floor
  brings in more Hindi, so 14 is where it stops. A heading *larger* than the verse size is
  kept (`एकादशः सर्गः` is 20pt against a 14pt verse); a bold line smaller than it
  is apparatus. A letter typed in the regular cut at
  exactly the verse size, on a line of verse, is kept (रु of रुधिर, Yuddha 46.5; nine places in ten
  books). `--weight any` turns the whole filter off, `--commentary` takes
  the Hindi instead.
* **position** gives the reading order and drops the furniture.
  * Two columns are read one after the other. The Rāmāyaṇa sets its verses in
    two columns, so sorting a page by height alone interleaves them — p101 of
    the Ayodhyā-kāṇḍa came out 1, 5, 2, 6, 3, 7, 4, 8. Lines that start right of
    the page centre are emitted after those left of it, but only when both sides
    cover the same band, so a centred heading is not mistaken for a column.
    Only lines of some length count towards that decision, and the split is made
    at the second column's own left edge rather than at the page centre:
    Stotraratnāvalī shows the closing danda of every other line on its own at
    x=254 of a 288pt page, and a page of them was read as a second column of
    single characters, which moved them all to the foot of the page and glued
    them together as `।।।।।।`.
  * **A page-wide line printed under both columns goes after them.** A sarga's
    colophon is centred at the foot of the page, so by height it ends the left
    column and lands ahead of the verses in the right one — Kiṣkindhā p81 closed
    sarga 5 and then ran on into verses 29–31. Height alone cannot see this,
    because the left column normally reaches further down the page than the
    right; the content stream can, since PageMaker writes one block at a time,
    left column, right column, footer. A line left of the centre written after
    the whole right column is a footer *if it is also below everything else on
    the page* — the heading of the next sarga is written last too, but sits at
    the top (Kiṣkindhā p72). This moved 166 colophons in the seven kāṇḍas; the
    7 that remain are the ends of books and sargas whose heading is on the next
    page.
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
  * **Plates go.** A full-page illustration is captioned (`ध्यानमग्न श्रीसीताजी`),
    and the caption is bold at 16pt in a book whose verse is 14, so weight and
    size keep it. A page is a plate when *both* hold: it carries a large image
    XObject (1639×2270 pixels on a 444×672 page — an ornament or a rule is
    small, a page of text carries none), and every line on it is set larger than
    the verse. Neither test alone is safe: Stotraratnāvalī sets whole stotras at
    19pt against a modal verse of 17, and an illustration printed beside text
    leaves the verse at the verse size. `--keep-plates` keeps them.
* repeated draws at one position are collapsed, since PageMaker fakes bold by
  overprinting.

Printed line structure is kept, one pada per line as the book sets it, and verse
numbers are kept as the book prints them. Two things make that structure come
out right:

* **runs shown at one height in one column are one printed line.** A justified
  line is often shown in several runs, so its closing danda or verse number
  arrives separately: Bāla p60 gave `स जगाम वनं वीरः प्रतिज्ञामनुपालयन्` and then
  `।` on a line of its own. The join happens *after* the columns are split, so
  the two columns of a page — which share every height — are never joined
  across.
* **a line holding nothing but a number joins the line above it.** What is left
  after the join is a verse number that did not fit at the end of a long prose
  line (`॥३५॥` under a paragraph of the Bhāgavata's gadya) and the odd
  superscript footnote marker, which carries a baseline of its own between two
  lines of verse. It has to hold a digit: a run of dandas is an ornament or a
  stray rule, and is left where it is. A page that opens with such a line has
  no line above and keeps it as it stands.

Nothing is normalised and no editorial convention is applied. The verse numbers
are not made uniform either: the Rāmāyaṇa closes them (`॥२४॥`) and the Bhāgavata
opens them only (`॥९`), and that is what each file holds — checked against the
glyphs, the closing `॥` is simply not in the Bhāgavata's PDF.

| Book | Lines | Verse numbers | Backward steps | Latin left |
|---|---|---|---|---|
| Stotraratnāvalī | 2,588 | 750 | 64 (8.5%) | 0 |
| Bāla-kāṇḍa | 4,772 | 2,346 | 23 (1.0%) | 0 |
| Ayodhyā-kāṇḍa | 9,372 | 4,423 | 23 (0.5%) | 0 |
| Araṇya-kāṇḍa | 5,331 | 2,548 | 24 (0.9%) | 0 |
| Kiṣkindhā-kāṇḍa | 5,518 | 2,529 | 26 (1.0%) | 0 |
| Sundara-kāṇḍa | 6,468 | 2,932 | 22 (0.8%) | 0 |
| Yuddha-kāṇḍa | 12,804 | 5,914 | 36 (0.6%) | 0 |
| Uttara-kāṇḍa | 7,482 | 3,652 | 14 (0.4%) | 0 |
| Bhāgavata 1–8 | 21,859 | 7,967 | 112 (1.4%) | 0 |
| Bhāgavata 9–12 | 17,764 | 7,214 | 68 (0.9%) | 0 |

The line counts fell against the first run (Bhāgavata 1–8: 24,305) because the
runs of one printed line are now joined, not because text went: stripped of
whitespace, every file is the same character stream as before bar the plate
captions (19 characters each, in the Sundara-, Yuddha- and Uttara-kāṇḍa).

"Backward steps" counts verse numbers that fall back by less than twelve — the
signature of two columns read across. A colophon's own number (`॥५॥` after verse
31) counts as one, so the figure went up slightly in the Kiṣkindhā-kāṇḍa when the
colophons were moved to where they are printed. Before the column and text-matrix fixes
the Rāmāyaṇa ran at 25–34%; what is left is sarga and chapter boundaries, where
the numbering restarts (every residual case sampled in the Uttara-kāṇḍa and the
Bhāgavata was one), and in Stotraratnāvalī the next stotra.

Known leaks, after the front matter and the plates are dropped: the Bhāgavata's
Hindi ārati, 19 lines printed twice (pages 31 and 1023 of volume 1–8, the same
text both times) — it is set at 18pt against a 16pt verse but carries no
illustration, so the plate rule leaves it; Stotraratnāvalī's title page and
`विषयानुक्रमणिका` heading, four lines (that book folios nothing in parentheses, so
it has no detectable front matter), one bold Hindi colophon in it, and the three
Hindi italic tags that come in with its 14pt colophons.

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

## vlc2unicode.py — a second legacy font, a second book

`Agni_Puranam.pdf` (970 pages, "Agni_Purana_proofed.qxd", Peter Freund, 2006) is from the
Maharishi University of Management **Vedic Literature Collection**: QuarkXPress on Windows,
printed to Distiller 5. It has the same disease as the Gita Press books and needs its own
cure, so it has its own script. Copying out of it gives

    ai¶pur;,m(          for    अग्निपुराणम्

The font is a different one: the subsets are named `MSTT31b3f9fa67O15204302` and such (Quark's
own naming), so the original font's name is gone. Unlike Chanakya it is a **syllable-piece
encoding, not a stroke encoding** — one byte is one akṣara piece, with no detached bars to
reassemble — which makes it much the easier of the two:

* `k` क, `%` ख, `g` ग … full consonants, with the inherent *a*;
* `K` क्, `N` न्, `S` स् … half forms, in the capitals;
* several marks come in width-matched variants, chosen to fit the letter: four of ु, three of
  ी, four of े and four of ै (`w ì ¯ Ÿ`, the last the wide one, over भ, ठ, ढ);
* about 90 one-byte conjuncts: `¶` ग्न, `˜` ह्म, `≈` श्र, `∑` ष्ट, `’` कृ, `£` क्र, `¤` ङ्क्त;
* `;` ा, `u` ु, `e` े, `'` ं, `"` ः, `(` ्, `å` ऽ, `[` ्र under the cluster;
* digits print as Devanāgarī (`1` is १), and `)` is a daṇḍa;
* `ã` is the **jihvāmūlīya** ᳵ, the visarga before क and ख (`kã%net(` is कᳵखनेत्); the
  **upadhmānīya** ᳶ, its mate before प and फ, is in the second subset (below).

Three things are not in reading order, and the script puts them right:

* **ि is written before its consonant**, and the font carries *six* width-matched variants of
  it (`i … ≤ · æ Æ`). It has to be held until the whole cluster is written: `ip[y` is प्रिय.
  A virāma drawn as a mark does not end the cluster either: षट्त्रिंशत् has one, and ि waits for the त्र.
* **repha is written after the syllable it is read before** (`sg;Rid"` is सर्गादिः), in four
  variants, and `|` is repha and anusvāra in one glyph (`ikmq|` is किमर्थं).
* **a half form followed by a vowel sign is a full consonant** — the sign supplies the stem,
  so `Xo` is शो, not श्ो. One ligature takes two codes (`ˇ_` is क्त, while `ˇ` alone is त्त),
  and a mark may stand between them (`xiˇ'_` is शक्तिं).
* **`~` is the half घ्**, not the conjunct घ्य: it is drawn only before य and व (`a~y|` is
  अर्घ्यं, `l~v;h;ro` is लघ्वाहारो). Read as घ्य it doubles the य and strands the repha
  (*अघ्यर्यं*), which is how the slip was found — 97 words in the Agni Purāṇa.

Six pieces are drawn rather than spelled, and are put together again:

* **ई is इ plus the hook that elsewhere is repha** (`îRx;¥;n(` is ईशाद्यान्; र्इ is not a
  possible word), and **ू under a conjunct is ु plus a tail** (`ÓuU` is ह्लू).
* **ऐ is ए plus the sign े**, and is written as the one letter.
* **A mark drawn twice is one mark**: the anusvāra has width 0, so a second strike lands on
  the first (`ipilipÔ''` is पिलिपिञ्जं, with one dot on the page) The same goes for a repha.
* **An anusvāra may be typed before its vowel sign** (शिशुं as श ं ु): the two are put in order.
* **A virāma written after an anusvāra belongs to the consonant** (`m'(` is म्ं).

Devanāgarī and roman runs are told apart by the size of the font's `/Differences`: the
Devanāgarī subsets carry the whole 8-bit page (≥ 120 glyphs), the roman ones a few dozen.
Roman lines (the running heads) are passed through as they are.

Two things that only the page geometry can tell:

* **A second Devanāgarī subset.** The face needs more than 256 slots, so Quark writes the
  overflow as a subset of its own with a few glyphs and an encoding of its own — too small for
  the `/Differences` test, and its glyph names say nothing. Its **widths** give it away: they
  are in em units, so the same typeface at another size still gives the same numbers. A code
  whose width differs from the main subset's is a re-encoded glyph and is looked up in `EXTRA`
  (in the Agni Purāṇa there is one, the upadhmānīya, on p868); any other such code is reported
  rather than guessed.
* **A word space can be a move of the pen** rather than a space glyph, as in the Gita Press
  books. A run that starts further right than the previous run ended, by half a space or more,
  takes a space — unless it starts with a mark, which is the pen placing a mark on the letter
  before it.

### How good it is

The whole book decodes in three seconds to **932,223 Devanāgarī characters** over 25,784 lines.

* **No unresolved codes.** The first pass left three (`Ÿ`, `â`, `ã`, fifteen occurrences); each
  was read off the page and is now in the table — the wide ै, the second ्र, the jihvāmūlīya.
  `--report` still lists anything the table does not cover.
* **The structural audit is clean**: no doubled anusvāra, no two vowel signs together, no
  virāma before a vowel sign, no doubled virāma, no line opening with a mātrā. The three flags
  of the first pass (`पिलिपिञ्जंं`, `ह्लुू`, `विवर्जितमं्`) were all the decoder's, not the
  print's, and are fixed.
* **No Devanāgarī line carries stray Latin**, which is what a missed glyph or a misread font
  would leave behind.
* Pages 1, 35, 41 and 154 were read against the rendered page: identical, line for line,
  including the Narasiṃha mantra's prose and the colophons; pages 99, 107, 430, 798, 868 and
  947 were read for the points above. Where the print has a slip (`सर्वतोऽनत` for
  `सर्वतोऽनन्त`, `इत्यदिमहापुराणे`, and `त्रिभिर्वषैर्` on p430 against `त्रिभिर्वर्षैर्` on
  p441), the slip is kept: this is a decoder, not an editor. The stray anusvāra of
  `विवर्जितम्ं` (p947) is the print's own too.

### Known limits

* The edition prints no daṇḍas inside a verse — a verse ends with its number alone — so the
  output has none either.
* Verse-internal line breaks follow the printed line, as with the Gita Press books.
* The text has had no proof-reading pass and none of the house conventions applied.

## glyphnames2unicode.py — a Unicode font with a lossy ToUnicode map

```
python3 helper-scripts/glyphnames2unicode.py BOOK.pdf > book.txt
python3 helper-scripts/glyphnames2unicode.py BOOK.pdf --pages 5-12
```

A different failure from the legacy fonts above: the font *is* Unicode, but the PDF's ToUnicode map
covers only the base letters. Calibre 3.27 PDFs set in Lohit Tamil (CID, Identity-H, subset) map 42
glyphs, so copying text drops every ligature: கி, க்ஷ, ஜு and the like come out as their base letter or
nothing. The subset TrueType still carries its `post` glyph names, and Lohit names each ligature by
its code points: `u0B95_u0BBF.abvs` (கி), `u0B95_u0BCD_u0BB7.akhn` (க்ஷ). CID = GID, so each glyph is
read from its name, the `.suffix` dropped; glyphs with ordinary names (`period`, `quotedblleft`) and
fonts without usable names fall back to ToUnicode. Two Lohit glyphs have no name (`glyph175` ஜு,
`glyph194` ஜூ, read from their outlines, in `FIX`); anything else unknown prints as ⁇ and is counted,
never guessed. The pre-base vowel signs ெ ே ை are drawn before their consonant (cluster), so they are
moved after it, and ெ/ே + ா/ௗ composed into ொ ோ ௌ. Output: `### NNNN` per page, one text box per
line. Needs pdfminer.six and fontTools.

**Book tested:** தெய்வத்தின் குரல் volume 1, a calibre 3.27.1 PDF (2019), 572 A4 pages, about 122,000
words, 49 s. **0 unknown glyphs.** Its use: a second copy of the Deivattin Kural text for
`proofreader/corpus-checks/witness.py` (METHODS.md, 31). The PDF and its text are not in the repo.

## brh2unicode.py — Baraha's BRH Devanagari, a third legacy font

```
python3 helper-scripts/brh2unicode.py BOOK.pdf > book.txt
python3 helper-scripts/brh2unicode.py BOOK.pdf --pages 35-40
python3 helper-scripts/brh2unicode.py BOOK.pdf --headings      # contents, from the type size
python3 helper-scripts/brh2unicode.py BOOK.pdf --report        # codes not in the table, misfit pieces
```

Books typed in Baraha's "ANSI" mode and printed from Word. Copying out gives `´ÉÏÌuÉwhÉÑ` for श्रीविष्णु. The fonts are
named in the PDF (`BRH Devanagari`, and `BRH Devanagari Extra` with the Vedic accents), so there is no guessing at
which face is which. It is a **stroke encoding**, like Chanakya and unlike the VLC font:

* **Half form + bar.** `i` is त्, `iÉ` is त, and a second bar is ा (`iÉÉ` ता). Round letters are whole without a bar (`S` द, `U` र).
* **Tails mean nothing.** `ü û ¡` finish the drawing of क फ ह ट ठ ड ङ्ग …, and come after a vowel sign set below: `MÑü` is कु.
* **ि is written first** (`Ì Í Î`, and `Ë` joined to र), **repha last** (`kÉqÉÉï` धर्मा), ो ौ are ा + े, ा + ै.
* **Accents** are `ý` (॒), `þ` (॑), `ÿ` (᳚). They may be typed before the bar, or after the space that follows the word; they are
  put at the end of their own syllable.
* **A mark struck twice in one place is one mark** (भूमि॑ on p. 1 has two codes). PyMuPDF drops the same ones.
* **Byte 0x8F is ट्ट.** WinAnsi has no such code, so readers call it a bullet, and poppler leaves a hole on the page (p. 793).

Each syllable is collected into slots (letters, repha, vowel sign, dot, accent) and written in Unicode order. A piece that fits no
slot is listed by `--report` with its page: these are typing slips, and as good as a proof-reader's first list.

**Book tested:** श्रीविष्णुस्तुतिमञ्जरी part 1, 902 pages, 4 seconds; see [`brh/README.md`](../brh/README.md).

## Files

Everything lives in this directory; the scripts are self-contained (pypdf only, except
`glyphnames2unicode.py`) and depend on
nothing else in `lipi-drishti`.

* `chanakya2unicode.py` — the decoder. Whole book with page markers:
  `python3 chanakya2unicode.py BOOK.pdf > BOOK.txt`; glyph audit: `--report`.
* `mulam.py` — the Devanāgarī root text alone, clean:
  `python3 mulam.py BOOK.pdf > BOOK-mulam.txt`. Flags in [mulam.py](#mulampy) above.
* `vlc2unicode.py` — the Vedic Literature Collection decoder:
  `python3 vlc2unicode.py BOOK.pdf > BOOK.txt`, `--pages 35` or `--pages 35-40` for part of
  it, `--report` for the fonts and every code the table does not cover.
* `brh2unicode.py` — the BRH Devanagari (Baraha) decoder; flags above. Tests in `tests/test_brh.py`.
* `glyphnames2unicode.py` — Unicode fonts whose ToUnicode map is lossy (calibre, Lohit Tamil); needs
  pdfminer.six and fontTools: `python3 glyphnames2unicode.py BOOK.pdf > BOOK.txt`.
* `README.md` — this file.
* `tests/test_textchecks.py::test_glyph_names` (repo root) — its name and reordering rules.
* `tests/test_chanakya.py` and `tests/test_vlc.py` (repo root, not here) — the tests for the
  two decoders, `python3 -m pytest -q`. Every expected reading in them was taken off a printed
  page, never from the decoder's own output.

**The decoded books are not in `main`.** They sit on the `gitapress-text` branch, under
`gitapress/mulam/` (clean root text) and `gitapress/full/` (every line, with `=== page N ===`
markers), with provenance and the source PDFs' checksums in `gitapress/README.md`. The PDFs
themselves are in neither branch. Rebuild any file from `main`'s scripts whenever they change.
