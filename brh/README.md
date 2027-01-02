# BRH Devanagari (Baraha) books: decoded text

Text decoded by `helper-scripts/brh2unicode.py`. Nothing here is proof-read, and none of the house conventions has
been applied: it is what the book prints.

## Vishnustuti_Manjari-1.txt (श्रीविष्णुस्तुतिमञ्जरी, प्रथमो भागः)

| | |
|---|---|
| Source | `Vsmanjari-1.pdf`, Microsoft Word 2010, 2 Sep 2015 |
| sha256 | `7c07e9b58cc165ea519e1205c87ccb9e67ee2c42ff2e43cf3df1860fdcb32e50` |
| Pages | 902 (the printed folio is the PDF page) |
| Output | 20,790 lines, of which 19,888 are text; 922,093 Devanāgarī characters |

The PDF is not in the repo. Regenerate (4 seconds) with

    python3 helper-scripts/brh2unicode.py Vsmanjari-1.pdf > brh/Vishnustuti_Manjari-1.txt

One printed line is one line, with `=== page N ===` markers; the folios are dropped.

* `Vishnustuti_Manjari-1-contents.md`: the 134 headings with their pages.
* `Vishnustuti_Manjari-1-slips.md`: 69 places where a sign has no place to go, nearly all typing slips of the print.

### How far it was checked

* Every code is in the table: none unresolved in 1.17 million characters.
* The characters read from each page are the same as PyMuPDF reads, but for marks struck twice in one place.
* Pages 2 (accents included), 60, 427 and 793 were read against the page image, line for line. Every code was read in up to three places.
* The conjuncts found in no Gita Press or VLC text were listed, and a sample looked up on the page: the print has them.

### Known limits

* **The book was never proof-read, and it shows:** तुरीयाट्म for तुरीयात्म (27 times), श्रेश्ठ, वैष्नव, पादाभ्ज, वह्नव्य्ज्ग् for वह्नये. All kept.
* Verse lines follow the print; prose breaks where the page does.
* The accented pages (1-5) have accents missing or misplaced in the print. Use the Taittirīya texts for those.
