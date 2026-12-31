# गङ्गावतरणम् (Grantha print, 1938): pilot

Śāstrasañjīvinī Press, Madras, 1938. The first book read from Grantha print. It tests whether Claude can read such
pages well enough for the review page to work on. The scan is not in the repo. Page numbers are PDF pages.

| file | what |
|---|---|
| `pilot/first-reading/NNNN.txt` | Claude's reading of PDF pages 4 to 27, made without opening a reference. **Frozen**; `pilot/SHA256SUMS` |
| `pilot/first-reading-29-43/NNNN.txt` | the same for PDF pages 29 to 43. **Frozen**; `pilot/SHA256SUMS-29-43` |
| `reading/NNNN.txt` | both, with the corrections in `pilot/RESULTS.md` and `pilot/RESULTS-29-43.md`; not yet read by an editor |
| `reading-grantha.txt` | derived: `reading/` in Grantha Unicode |
| `pilot/score.py` | compares a reading with a reference text |
| `pilot/diffs.tsv` | derived: every place where the first reading and the reference differ |
| `pilot/RESULTS.md`, `pilot/RESULTS-29-43.md` | what was measured, and what was not |

Each line is `line number<TAB>text`. The numbers count what is on the page from the top (rules and ornaments too), so
some are skipped. The text is in Devanāgarī, as printed: the book's word breaks, sandhi, spelling and misprints are kept;
Tamil verse numerals become Devanāgarī digits; `[?]` marks doubt. On pages 29 to 43 a line
under a letter is ॒, a curve above is ॑ and an upright stroke above is ᳚.

To score again (the reference is `TeX/1-BalaKanda` in ValmikiRamayanam-GitaPress):

    python3 pilot/score.py pilot/first-reading PATH/bala-kanda-sarga-03[5-9].tex PATH/bala-kanda-sarga-04[0-4].tex --diffs pilot/diffs.tsv
