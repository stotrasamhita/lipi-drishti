# Vrataratnakara (व्रतरत्नाकरः)

Placeholder: nothing is here yet. Source of the ten Vrataratnakara texts in puja-vidhanam
(Phase G of the proofreader). The text-only OCR used for Phase G is in
`proofread-review-archive/phaseG/ocr/Vrataratnakara.txt`. That has no boxes or confidences, so it
can't be used here.

## Add it

Either import the raw Vision JSON from the earlier run (no new OCR cost):

```bash
cp /path/to/completed/Vrataratnakara/json/*.json books/vrataratnakara/incoming/
lipi import books/vrataratnakara/incoming --out books/vrataratnakara.new --id vrataratnakara --title "Vrataratnakara" --pdf /path/to/Vrataratnakara.pdf
```

(`--out` must be a new directory: move this README into it afterwards, or import straight into
`books/vrataratnakara` after deleting this placeholder.)

or OCR the PDF afresh:

```bash
lipi ocr /path/to/Vrataratnakara.pdf --out books/vrataratnakara --id vrataratnakara --title "Vrataratnakara"
```

Then:

```bash
lipi pages books/vrataratnakara --pdf /path/to/Vrataratnakara.pdf
```

```bash
lipi review books/vrataratnakara --pdf /path/to/Vrataratnakara.pdf
```

```bash
lipi apply books/vrataratnakara
```

Commit `manifest.json`, `raw/`, `ocr.json.gz`, `suspects.json`, `decisions.json`, `clean.txt` and `corrections.tsv`.
The PDF, `pages/` and `incoming/` stay out of git.
