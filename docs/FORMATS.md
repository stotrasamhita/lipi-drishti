# Files and formats

A book is a folder, normally `books/<id>/`:

| file | made by | in git | changes? |
|---|---|---|---|
| `manifest.json` | `ocr` / `import` | yes | while OCR runs; then fixed |
| `raw/vision/NNNN.json.gz` | `ocr` / `import` | yes | **frozen** |
| `raw/kraken/NNNN.json.gz` | `read` | yes | **frozen**; in place of `raw/vision/` for a book read with Kraken |
| `raw/bodhan/NNNN.json.gz` | `read --bodhan` | yes | **frozen**; a second reading of the lines in `raw/kraken/` |
| `raw/SHA256SUMS` | when every page is done | yes | **frozen**; `lipi verify` |
| `raw/ocr.txt` | `normalize` | yes | derived; Vision's own page text in the old format |
| `ocr.json.gz` | `normalize` | yes | derived from `raw/` (same input → same output) |
| `suspects.json` | `suspects` | yes | regenerable at any time |
| `suggestions/*.json` | `lipi proof` (proofreader.json), a proofreading pass | yes | regenerable / added per pass |
| `pages.json` | `lipi auto` | yes | printed page numbers: `{"offset": 8, "offsets": [[first PDF page, last, offset], ...], "printed": {"150": 142, ...}}` |
| `witness/*.txt` | the editor | yes | a second text of the same work, for `lipi witness`; `#` lines give its source |
| `sections.json` | `lipi sections` (draft), then the editor | yes | named stretches of the book: stotras, chapters |
| `decisions.json` | the review page | yes | **the work** |
| `clean.txt`, `corrections.tsv` | `apply` | yes | derived from the files above |
| `pages/*.jpg`, the PDF | `pages` | no | |

## raw/vision/NNNN.json.gz

`{"responses": [R]}`, where R is Vision's `AnnotateImageResponse` for PDF page NNNN, exactly as returned.
There is one exception: `context.pageNumber` is set to the absolute PDF page. A `files:annotate` call numbers
pages within its chunk; an import of a PDF split into parts keeps the part's number as `partPageNumber`.
`manifest.json` → `pages` records how each page was obtained (`pdf:1-5` = chunk, `image:300dpi` =
rasterised because it was too large or Vision could not decode its scan inside a PDF; never finer than the
scan's own resolution, and `image:72dpi-png` for a 1-bit scan sent as a lossless grayscale PNG; `import`).

## raw/kraken/NNNN.json.gz (`lipi-drishti/kraken@1`)

A page of Grantha print read on this computer by `lipi read` (`lipi/kraken.py`). Text is in the script of the print; boxes are pixels
of the page image at the manifest's `engine.dpi`, on the page as scanned (`angle` is how far it was turned to straighten it).

```json
{"schema": "lipi-drishti/kraken@1", "page": 8, "width": 1305, "height": 2130, "angle": -0.5, "pitch": 67.0,
 "lines": [{"box": [x0, y0, x1, y1],
            "words": [{"t": "𑌕𑍍𑌤", "box": [...], "sp": true,
                       "ch": [["𑌕", 0.99], ["𑍍", 0.61, [["𑌰", 0.31], ["", 0.05]]], ["𑌤", 0.98]],
                       "miss": [[1, "𑍍", 0.2]]}]}]}
```

- `ch`: each letter with its probability, then the model's other choices for that place (`""` = no letter there).
- `miss`: letters it half saw and left out: `[place in the word, letter, probability]`.
- `sp`: a space follows. Dandas are words of their own.
- `manifest.json` → `engine` records the model's file name and sha256. Word ids belong to one reading: a better
  model means a new book folder, or decisions would point at the wrong words. `lipi read` refuses to mix models.

`normalize` turns it into the same `ocr.json.gz`, in Devanagari. There a word's `c` is its weakest letter's
probability, and two fields are extra: `alt` (`[place, other letter, probability]`) and `miss`.

## raw/bodhan/NNNN.json.gz (`lipi-drishti/bodhan@1`)

The same lines read again by a Bodhan model (`lipi/bodhan.py`), one entry for each line of the page's `raw/kraken` file, in its order.
The text is Devanagari, with svaras; `p` is the probability of each character of `t`.

```json
{"schema": "lipi-drishti/bodhan@1", "page": 8, "lines": [{"t": "रामः क्त॥", "p": [0.99, 0.98]}]}
```

- `manifest.json` → `engine` also records the Bodhan model's folder name (`bodhan`) and the sha256 of its weights.
- With it, `normalize` makes the words from Bodhan's text and takes their boxes from Kraken. `c` and `sy` are Bodhan's probabilities;
  `k` (`[reading, probability]`) is what Kraken read, where the letters differ. Svaras and spaces are not compared.
- Where Bodhan's reading is less than 0.6 or more than 1.6 times as long as Kraken's, it has lost its place: the line keeps Kraken's
  words, and Bodhan's text is the line's `b`.
- It changes the word ids, so it can be added to an older reading only while that has no decisions.

## ocr.json.gz (`lipi-drishti/ocr@1`)

```json
{"schema": "lipi-drishti/ocr@1", "book": "id", "pdf": {"name", "sha256", "pages"}, "engine": {...},
 "pages": [{
   "n": 12, "width": 612, "height": 792, "lang": ["sa"], "c": 0.97,
   "words": [{"id": "p12.w1", "t": "श्रीगणेशाय", "c": 0.98, "box": [x0, y0, x1, y1],
              "brk": " ", "line": 0, "sy": [["श", 0.99], ["्", 0.97], ...], "l": "hi"}],
   "lines": [{"id": "p12.l1", "box": [...], "w": [0, 7], "block": 0, "para": 0}],
   "blocks": [{"box": [...], "type": "TEXT", "c": 0.97}],
   "text_differs": true, "error": "..."
 }]}
```

- `box`: fractions of the page width and height. Multiply by an image's size, at any resolution.
- `brk`: what follows the word: `" "`, `"\n"` (end of line), `"-\n"` (hyphenated line end),
  `""` (none, e.g. before punctuation that Vision splits off). Page text = Σ (t + brk).
- `sy`: the characters as Vision split them, each with its confidence.
- `l`: the word's language, when it differs from the page's.
- `text_differs`: the word layer doesn't reproduce Vision's `fullTextAnnotation.text` for this page
  (worth reporting: the reconstruction should be exact).
- Word ids are stable for a given raw file. Decisions refer to them.

## suspects.json (`lipi-drishti/suspects@1`) and suggestions

```json
{"schema": "lipi-drishti/suspects@1", "book": "id", "settings": {...}, "counts": {"conf": 120, ...},
 "items": [{"id": "p12.w40", "page": 12, "words": ["p12.w40"], "text": "सानं",
            "kinds": ["confusion", "conf"], "score": 7.2,
            "reasons": ["known confusion: स्न read as स", "word confidence 0.62"],
            "suggest": ["स्नानं"]}]}
```

A proofreading pass (Claude in a session, or anyone else) writes `suggestions/<name>.json` in the same
format, with its own kind (e.g. `"kinds": ["claude"]`). The review page merges items on the same span.

## decisions.json (`lipi-drishti/decisions@1`)

```json
{"schema": "lipi-drishti/decisions@1", "book": "id", "pdf_sha256": "...", "updated": "ISO",
 "items": {"p12.w40": {"words": ["p12.w40"], "old": "सानं", "new": "स्नानं", "status": "fix",
                        "src": ["confusion", "conf"], "at": "ISO"}}}
```

- Keyed by the first word of the span. A span is consecutive words on one page.
- `old` is the span's OCR text (words joined by their breaks, without the last). If it no longer
  matches, the decision is reported as stale and not applied.
- `fix` replaces the span by `new`, keeping the last word's break. An empty `new` deletes the span and
  its break (running heads, page numbers). `keep` means the OCR is right. `doubt` writes `new` (a tentative reading) if given, else the OCR text,
  followed by ` [?]`, as in the Smṛti-kaustubha edition.
- `"by": "auto"` and `"rule"`: made by `lipi auto`. Undoing one adds its key to the top-level
  `"auto_declined": [...]`, so `lipi auto` never re-applies it.
- `"absorbed": [{"key", "d"}]`: decisions that lay wholly inside this span when it was decided (a verse kept or
  retyped after a danda in it was fixed). The span's `new` already contains their effect; the review page
  restores them if this decision is undone. `lipi apply` ignores the field.
- `lipi/apply.py` and `review/lipi-core.js` implement the same rules; a test checks they agree.

## clean.txt

The same page format as `raw/ocr.txt` and the old scripts (`\n\n### 0001.json\n` … `\n###\n\n\n`), so
`proof.py round --ocr clean.txt` and `merge`-style tools keep working. `lipi apply --plain` leaves the markers out.

## Spelling books (no OCR)

A book whose `manifest.json` has `"kind": "spelling"` holds review rounds of word-spelling rows made
elsewhere (`rounds/<ROUND>.json`, listed in `rounds/index.json`), reviewed together on `review/spelling.html`,
and may carry the text itself (`text/<vol>.json.gz`: chapters split into blocks), read and corrected block by
block on `review/text.html` (the main page sends `?book=ID` to the manifest's `review` page). Decisions use the same shared table and `decisions.json`, keyed by
the row's `key`; `lipi publish` uploads the manifest, rounds and text, `lipi pull` brings the decisions home.
`books/deivattin-kural/README.md` describes the row and decision formats.

The StotraSamhita texts are books of this kind too, made from their TeX by `lipi/texbook.py`: see `review/stotrasamhita/README.md`.

## sections.json (`lipi-drishti/sections@1`)

```json
{"schema": "lipi-drishti/sections@1", "book": "id", "skip": [130, 131],
 "sections": [{"id": "410", "title": "आदित्यहृदयम्", "from": "p425.w25", "to": "p438.w5", "note": "optional"}]}
```

`from` and `to` are word ids, both included, so a section can begin or end inside a page. `skip` lists PDF pages in no
section (a leaf scanned twice). Sections only group: raw OCR, flags and decisions know nothing of them, so
changing a section never changes or loses a decision. `lipi/sections.py` and `review/lipi-sections.js` hold the same rules.
