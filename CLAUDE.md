# lipi-dṛṣṭi: notes for Claude

OCR pipeline for StotraSamhita (editor: Karthik Raman). Read README.md, docs/FORMATS.md, docs/SUSPECTS.md
and docs/PLAN.md before changing anything.

## Rules

- **`raw/` is frozen** once `raw/SHA256SUMS` exists. Never edit, regenerate or "fix" a raw file. Corrections
  are decisions, applied on top of it. `lipi verify BOOK` must stay clean.
- `ocr.json.gz`, `raw/ocr.txt` and `suspects.json` are derived. Changing how they are derived (normalise,
  checks) is fine; word ids must not change for existing raw files, since decisions refer to them.
- `decisions.json` is the editor's work: never regenerate or bulk-rewrite it without asking.
- Never apply an OCR substitution blindly: checks and passes *suggest*; only a decision changes the text.
- A new suspect check gets an entry in docs/SUSPECTS.md in the same change, and a test.
- `lipi/apply.py` and `review/lipi-core.js` implement the same clean-text rules: change both, and keep
  `tests/test_pipeline.py::test_js_core_matches_python` passing.
- Credentials (API keys, service-account JSON, the Supabase service_role key) never go in the repo, a
  commit, or a log. `review/config.js` holds only the Supabase URL and anon key, which are public by design.
- The shared store (docs/COLLABORATE.md) is the reviewers' work: `lipi pull` before changing decisions.json
  for a published book; never bulk-write the shared table without the editor's OK.
- Never send the editor's email address anywhere.
- Commit and push only with the editor's OK. Identity: `git -c user.name="Karthik Raman"
  -c user.email=karthikraman@users.noreply.github.com`.

## Proofreading pass (Claude in a session)

For each page: fetch the scan (the published copy: `<relay>/storage/v1/object/public/books/<id>/pages/NNNN.jpg`,
or `pages/NNNN.jpg`), cut it into 4 horizontal strips at 2× (the whole page is too small to read conjuncts),
and read every line against `lipi page BOOK N` (text with word ids, low confidences shown). Record differences
in `books/<id>/passes/claude-pNNN.tsv` (format in `lipi/suggest.py`: fix / doubt / ok, one reason each; also
mark flagged words that are right as ok) and run `lipi suggest BOOK FILE.tsv`. Report only what the print
shows; when the print itself looks wrong, use doubt. Never edit decisions.json. House conventions for
Sanskrit (avagraha, consonant-final words, ṇatva) are in the proofreader repo's CLAUDE.md.

## Tests

`python3 -m pytest -q` (needs pypdf, requests, google-auth; node for the JS parity test). The Vision API
is faked; no credentials are needed.
