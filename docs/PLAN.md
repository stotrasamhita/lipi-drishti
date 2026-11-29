# Plan (agreed 2026-11-28)

Decisions taken with the editor:
- OCR runs from a local command line with the editor's Google credentials. A GitHub Action may come later.
- Google Cloud Vision is the only engine for now. The engine is a module (`lipi/vision.py`), so a second
  reader can be added later. Words where two engines disagree are the best suspects.
- Books live as folders, `books/<id>/`. The first idea was one repo per book, as for Smṛti-kaustubha; the
  editor found that would become unwieldy (2026-11-28).
  Which repo holds `books/`, and whether it is public, is still open (copyright of the scans' OCR).
- The Claude proofreading pass runs in a Claude Code session and writes `suggestions/*.json`. No API key
  is kept in the repo.

## Steps (each usable on its own)

1. **Done.** `lipi ocr` / `import` → frozen `raw/` → `ocr.json.gz` (words, boxes, confidences) and
   `raw/ocr.txt` (old format, identical to concat_OCR_json_output.py).
2. **Done.** Suspects (confidence, confusions, script, hyphen, layout, rare), the review page (local
   server or static site), `lipi apply` → `clean.txt` + `corrections.tsv`.
3. **Done (2026-11-29).** `lipi proof`: proofreader word + metre checks (verses found from the dandas) mapped
   onto word ids as `suggestions/proofreader.json`; gold lexicon drops `rare`/confidence noise. `lipi auto`:
   dandas, page numbers (with the printed-page map), running heads, decided by position, un-resolvable.
   Still open: the consonant-split checks on OCR text.
4. Claude proofreading pass: per page, the page image + `lipi page BOOK N` → `suggestions/claude.json`.
5. Later: a second engine (Tesseract or a vision LLM) for disagreement; a GitHub Action for OCR; a
   decisions store in the proofreader's round format (artifact DB, `proof.py submit` pull requests).

Checked on the Vrataratnakara (248 pages): the word layer reproduces Vision's own text on every page.
