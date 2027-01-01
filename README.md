# lipi-dṛṣṭi (लिपिदृष्टि)

Proofreading for StotraSamhita, from a scanned page to a text you can trust. Two layers:

- **[`proofreader/`](proofreader/README.md), the core engine**: the gold corpus of proofread texts,
  the word and metre checks, review rounds and `apply`. It works on any text, typed or OCR'd.
- **OCR** (`lipi`, below): a scanned PDF → frozen Vision output → suspects → review → clean text,
  which then goes to the proofreader like any other text.

Both share the review pages in `review/`. The proofreader was its own repository
(stotrasamhita/proofreader) until 2026-12-24; its history is kept here.

## OCR

1. **OCR** the PDF with Google Cloud Vision (`DOCUMENT_TEXT_DETECTION`). The run can be resumed, and no bucket is needed.
2. **Freeze** the engine's response for each page exactly as returned. It keeps every word's box,
   confidence and per-character confidences, which the old scripts threw away.
3. **Flag suspects**: low confidence, known OCR confusions, impossible Devanagari, broken
   words, running heads and page numbers, words seen once that look like a frequent word.
4. **Review** each suspect on a page that shows the line from the scan above the OCR text. Keyboard
   driven: fix, keep or mark as doubtful, then go on to the next one.
5. **Apply**: clean text = frozen OCR + decisions, with a list of every change.

Then run the [proofreader](proofreader/README.md) checks (gold words, n-grams,
metre, consonant splits) on the clean text, as for any other text.

## Install

```bash
git clone https://github.com/stotrasamhita/lipi-drishti && cd lipi-drishti
```

```bash
pip install -e .
```

Also needs `pdftoppm`, `pdftocairo` and `pdfimages` (poppler-utils: `apt install poppler-utils`, `brew install poppler`).
`lipi doctor` checks tools and credentials.

## Credentials (never committed)

Use one of these:

- an **API key** restricted to the Cloud Vision API: `export LIPI_VISION_API_KEY=...`
- **Application Default Credentials**: `gcloud auth application-default login`, or
  `export GOOGLE_APPLICATION_CREDENTIALS=SERVICE-ACCOUNT.json` (kept outside the repository)

For billing/quota: `--project ID` or `export LIPI_GCP_PROJECT=ID`. The Vision API must be
enabled on that project. Price: about $1.50 per 1,000 pages after the first 1,000 each month.

## Use

```bash
lipi ocr book.pdf --out books/mybook --title "My book"
```

This OCRs the book, freezes `raw/`, and writes `ocr.json.gz`, `raw/ocr.txt` and `suspects.json`.
If it is interrupted or some pages fail, run the same command again: only the missing pages are sent.

Then run the rest in one go, before reviewing or publishing:

```bash
lipi prepare books/mybook
```

It makes the page images (the PDF is looked for by name here and beside the book; else `--pdf book.pdf`), then runs
`lipi auto`, `lipi proof` and `lipi sections`, and skips what is done already. Each of these commands ends by naming
the next one still to run, and `lipi publish` refuses a book whose pages have no image.

```bash
lipi review books/mybook --pdf book.pdf
```

`lipi review` opens http://127.0.0.1:8765/, and decisions save to `books/mybook/decisions.json` as you go.

What `lipi prepare` lets the machine take, step by step:

```bash
lipi auto books/mybook
```

```bash
lipi proof books/mybook
```

`lipi auto` resolves the mechanical suspects (ASCII strokes read for dandas, page numbers, running heads,
decided by page position) as decisions you can un-resolve on the page. `lipi proof` runs the proofreader's
word and metre checks against gold and puts the hits on the page (`suggestions/proofreader.json`); it uses
this repository's [`proofreader/`](proofreader/README.md) (or `--proofreader PATH`), with
`./proof.py setup` run there once.

```bash
lipi apply books/mybook
```

This writes `clean.txt` (in the `### 0001.json` page format the proofreader's `--ocr` reads) and `corrections.tsv`.

Other commands:

| command | what it does |
|---|---|
| `lipi read book.pdf --model M.safetensors --out BOOK` | read Grantha print with a Kraken model on this computer, in place of `lipi ocr`; needs `kraken` (≥ 7.3), numpy and scipy. `--bodhan FOLDER` reads every line again with a Bodhan model (also `transformers` 5, `torchvision`), takes its text and flags where the two differ. Works without a GPU, slowly |
| `lipi import DIR... --out BOOK [--pdf X]` | bring in Vision JSON from an earlier run (`completed/<name>/json/`); several DIRs = one PDF split into parts, numbered on |
| `lipi auto BOOK [--undo]` | auto-resolve dandas, page numbers, running heads (docs/SUSPECTS.md) |
| `lipi proof BOOK [--proofreader P]` | proofreader word + metre checks onto the page |
| `lipi witness BOOK TEXT.txt [--name Wikisource]` | compare with a second text of the same work: flags are cleared where the two agree, and likely misreadings get its reading as a suggestion |
| `lipi accept BOOK [--name claude] [--undo]` | make decisions of a proofreading pass's certain verdicts; its doubts stay open. For the editor to run |
| `lipi publish BOOK` / `lipi pull BOOK` | share a book for reviewing together / bring the decisions home |
| `lipi reviewers add\|remove\|list NAMES` | who may decide on the shared site |
| `lipi info BOOK` | pages, words, confidence, suspects, decisions |
| `lipi verify BOOK` | check the frozen raw files against `raw/SHA256SUMS` |
| `lipi suspects BOOK [--vedic] [--confusions F]` | re-run the checks (e.g. after adding rows to `data/confusions.tsv`) |
| `lipi normalize BOOK` | rebuild everything derived from `raw/` |
| `lipi page BOOK N` | one page with word ids (for a proofreading pass) |

Language hints go to Vision (`--hints sa,hi`, the default). `--lang`/`--vedic` set the script checks:
with `--vedic`, ॑ ॒ are not flagged.

## One stotra at a time: sections

```bash
lipi sections books/mybook
```

The first run drafts `sections.json` from the book's numbered headings (`४१०. आदित्यहृदयम् ।`), repairs a misread
number from its place in the run, leaves out leaves scanned twice, and lists numbers it could not find. In a book of
chapters it goes by the chapter headings (`अथ विंशोऽध्यायः ।`), numbered from their colophons (`… विंशोऽध्यायः ॥ २० ॥`). Later runs
list the sections with what is left to decide in each. The review page then has a menu of sections: with one chosen,
the counts, `Space`, `j`/`k` and `[`/`]` stay inside it, and `&section=410` in the address opens it directly.
**sections…** beside the menu opens `sections.html`, where a click on the scan moves the beginning or end of a section, and
sections can be renamed, added, split or removed. Only the grouping changes, never a decision.
`lipi apply BOOK --section 410` writes that section's clean text to `BOOK/sections/410.txt`.

## Reviewing together

The review page can use a shared database (Supabase, free plan): reviewers sign in with GitHub and
decide on https://stotrasamhita.github.io/lipi-drishti/?book=ID, live, each decision stamped with who made it.
`lipi publish BOOK` puts a book there, `lipi pull BOOK` brings the decisions back into `decisions.json`,
`lipi reviewers add NAME` lets someone decide. A book can also be a set of spelling-normalisation rounds for a text
made elsewhere, with the text itself (no OCR): `books/deivattin-kural/`, read and corrected on
`text.html`, spellings decided on `spelling.html`. Setup: [docs/COLLABORATE.md](docs/COLLABORATE.md); where
`*.supabase.co` is blocked (several Indian ISPs), a Cloudflare Worker relay (`relay/`) carries everything, sign-in included.

**StotraSamhita texts** (Bhāgavata, Rāmāyaṇa, pūjās and kathās) have a page of their own, with every open proofreading question
under its verse: https://stotrasamhita.github.io/lipi-drishti/stotrasamhita/. How to add a question, take the decisions home or add
a text: [review/stotrasamhita/README.md](review/stotrasamhita/README.md). `python3 -m lipi.status` prints where every book stands.

## The review page without the command line

https://stotrasamhita.github.io/lipi-drishti/ is the same page as a static site. Drop in
`ocr.json.gz`, `suspects.json`, the PDF (or page images) and, to continue, a `decisions.json`. Nothing
is uploaded: the files stay in your browser, and decisions are kept there until you **Export** them.
`lipi apply BOOK --decisions exported.json` turns an export into clean text, or **Clean text** on the
page downloads it directly.
`?src=URL` loads a book folder from the web, for example a raw.githubusercontent.com link to `books/NAME/`.

Each suspect shows the **print** (cut from the scan) above the **OCR** line, and four choices, each saying
exactly what will be saved: `x` **OCR is right** · `1`–`9` **use a suggestion** · `e` **type the reading** (the box
starts as the OCR text; Enter saves; empty deletes the span) · `d` **unsure** (` [?]`, with the typed reading as a
tentative one, as in the Smṛti-kaustubha edition). A decided suspect shows its decision, when it was saved and Undo.
`k`/`j` (‹ Prev / Next ›) go through every suspect, decided or not; `Space` (Next to do ») goes to the next undecided one;
`b` goes back. The **auto-advance** checkbox moves on after each decision. The progress button at the top opens the
decisions drawer: counts, progress by kind, every decision (click to go there, undo), problems, export, clean text.
After a correction, the page offers to make the same correction wherever else the same OCR word occurs.

## Layout

```
lipi/           the package (cli, vision engine, normalise, suspects, apply, import, local server)
review/         the review page (index.html + lipi-core.js, the clean-text rules shared with lipi/apply.py)
data/           confusions.tsv: known misreadings, grown book by book
books/<id>/     one folder per book (see docs/FORMATS.md)
docs/           FORMATS.md (files and schemas), SUSPECTS.md (every check), PLAN.md
helper-scripts/ standalone utilities, outside the pipeline (see its README)
vlc/            text decoded out of Vedic Literature Collection PDFs (see its README)
gitapress/      text decoded out of Gita Press PDFs (see its README)
tests/          pytest; a fake Vision API; checks against the old concat_OCR_json_output.py
```
