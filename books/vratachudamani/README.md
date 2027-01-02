# व्रतचूडामणिः (Grantha print)

A 458-page book of vratas in Grantha type: rules, pūjās, kathās and udyāpanas, by tithi and then by weekday. Read on 2027-01-02 with
`lipi read` (Kraken, then every line again with Bodhan; both trained further on this book), all pages but the blank page 2. Printed
page = PDF page − 11.

```bash
lipi pages books/vratachudamani --pdf "Vrata Chudamani [Grantham].pdf"
```

```bash
lipi publish books/vratachudamani
```

How far to trust it: the scan is poor, and about a third of the words still have a wrong letter. On the two vratas checked last, at
least one of the two readers had 55% to 69% of the printed lines exactly right. The print runs words together, so spaces are mostly missing.

Suggestions, all by Claude and none decided yet, on three vratas that were read line by line against the scan (Saṅkaṣṭaharacaturthī, PDF 65
to 71; Ṛṣipañcamī, 90 to 112; Somavatyamāvāsyā, 283 to 294):

| file | what |
|---|---|
| `suggestions/claude.json` | letters read differently, and doubts: worn places, and misprints with what the sense asks for |
| `suggestions/claude-spacing.json` | the same letters, with word spaces, class nasals and avagraha put in |
| `suggestions/proofreader.json` | the word and metre checks, on the whole book |

`lipi accept books/vratachudamani --name claude-spacing` would take all the second kind at once; `sections.json` gives the 58 parts of the book,
from its printed headings.

## The first pilot: three kathās

Ten pages, read by Claude before there was a trained reader, to see how it copes with a poorer scan and different type from
the गङ्गावतरणम् pilot. The scan is not in the repo. Page numbers are PDF pages; printed page = PDF page − 11.

| PDF | what |
|---|---|
| 78 to 80 | end of the Siddhivināyaka pūjā, its kathā, and the start of the Syamantaka story |
| 358 to 361 | end of the Varalakṣmī pūjā, its kathā, and the start of the Śanaiścara pūjā |
| 362 to 364 | the Śanaiścara pūjā and kathā |

| file | what |
|---|---|
| `contents.md` | where the kathās are in the book |
| `pilot/first-reading/NNNN.txt` | Claude's first reading. **Frozen**; `pilot/SHA256SUMS` |
| `reading/NNNN.txt` | the same after a second reading by Claude; not yet read by an editor |
| `reading-grantha.txt` | derived: `reading/` in Grantha Unicode |
| `pilot/RESULTS.md` | what was measured, and what was not |

Each line is `line number<TAB>text`, in Devanāgarī, as printed: word breaks, sandhi, spelling and misprints are kept,
Tamil page numbers become Devanāgarī digits, and `[?]` marks doubt.

## Notes on the type

- द्व is a ligature that can hardly be told from च (द्वादश, द्विज, द्वितीये). It is read by sense.
- क्षि and क्षी look the same here, with one curled loop; क्षि or क्षी is chosen by sense.
- ई is printed `०र०`, as in old Malayalam type.
- न्द, न्त, न्ति and ञ्च are ligatures; ळ looks like Tamil இ; final त् looks like initial अ.
- Anusvāra is often broken to a half circle, and the sign for ा and the hoop of े are often broken too.
