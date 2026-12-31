# Vedic Literature Collection: decoded text

Text decoded out of a Maharishi University of Management **Vedic Literature Collection**
PDF by `helper-scripts/vlc2unicode.py`. Nothing here is proof-read, and none of the
house conventions (avagraha, consonant-final words, ṇatva) has been applied: it is what
the book prints.

## Agni_Puranam.txt

| | |
|---|---|
| Source | `Agni_Puranam.pdf`, "Agni_Purana_proofed.qxd", Peter Freund, 17 Oct 2006 |
| sha256 | `a57663589dd574fbf363f1a530fec86b5bc572d3df4e854a42b9f1a65adb08e6` |
| Pages | 970 |
| Output | 30,640 lines, of which 25,784 carry Devanāgarī; 932,223 Devanāgarī characters |

The PDF itself is not in the repo. Ask the editor for it.

Regenerate with

    python3 helper-scripts/vlc2unicode.py Agni_Puranam.pdf > vlc/Agni_Puranam.txt

which takes about three seconds and must give this file byte for byte.

Last regenerated and compared on 2026-12-31, after the decoder fixes below.

### What the file looks like

Every printed line is one line, in the order the page sets them, with `=== page N ===`
markers (N is the PDF page, which this book numbers the same as the printed page). The
running heads are in the file too, as the roman lines that open each page. There is no
`mulam.py` for this book: it is mūlam throughout, with no translation or commentary layer.

### How far it was checked

* **No unresolved codes.** Every byte the book draws is in the decoder's table; `--report`
  lists anything that is not.
* **The structural audit is clean**: no virāma before or after a vowel sign, no vowel sign after
  an independent vowel, no doubled virāma or
  anusvāra, no two vowel signs together, no line opening with a mātrā, and no stray Latin
  in any Devanāgarī line.
* **Pages read against the rendered image**: 1, 35, 41, 49, 154 (line for line, including the
  Narasiṃha mantra's prose and the colophons), and 99, 107, 402, 430, 469, 798, 868, 947
  for particular readings, and 671-672 for the Viṣṇu-pañjara.
* **One decoder slip was found and fixed after the first release of this file** (2026-12-31):
  `~` is the half घ्, not the conjunct घ्य, so अर्घ्यं had come out as अघ्यर्यं. 97 words changed;
  see the entry in `helper-scripts/README.md`. Anything taken from the earlier copy of this
  file should be checked for `घ्यर्य` and `घ्यव`.
* **A second decoder slip was fixed the same day**: ि stood before a virāma that is drawn as a
  mark (षट्त्रिंशत् had come out as `षटि्त्रंशत्`; 127 places), and ऐ was left as `ए` + `े` (80 places).
  Then an anusvāra typed before its vowel sign (`शिशंु` for शिशुं; 15 places), and one repha drawn
  twice (p351 गन्धर्वाः). Anything taken from an earlier copy should be checked for `ि्`, `एे` and `ं`
  before a vowel sign.
* The print's own slips are kept, not corrected — `सर्वतोऽनत` for `सर्वतोऽनन्त`,
  `इत्यदिमहापुराणे`, `त्रिभिर्वषैर्` on p430 where p441 has `त्रिभिर्वर्षैर्`, and the stray
  anusvāra of `विवर्जितम्ं` on p947. Also read on the page and kept: `सृप्टिर्` (p9), `संस्कृतश्चैतेइर्`
  (p78), `मण्दले` (p144), `मदनद्वादशईव्रती` (p462), `भवेद्कीटो` (p943).

### What is in it

`Agni_Puranam-chapters.md` is a chapter-by-chapter map: pages, the printed heading of each
of the 378 chapters, a subject tag, and the vrata block (pp. 443-489) listed in full.

### Known limits

* The edition prints no daṇḍas inside a verse — a verse ends with its number alone — so the
  text has none either.
* Verse-internal line breaks follow the printed line.
* ᳵ and ᳶ (jihvāmūlīya and upadhmānīya, the visarga before a guttural and before a labial)
  are written as the book prints them, on p868 and wherever else they occur.
