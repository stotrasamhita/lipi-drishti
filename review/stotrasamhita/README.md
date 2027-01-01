# StotraSamhita texts on lipi-dṛṣṭi

**All proofreading questions on a StotraSamhita text go here**, not on a page made in a chat:
https://stotrasamhita.github.io/lipi-drishti/stotrasamhita/

One page per text, opened with `?book=ID` (https://stotrasamhita.github.io/lipi-drishti/stotrasamhita/?book=Bhagavatam-GitaPress).
It opens on the list of its open questions. The whole text is there to read, and each question stands under its verse, with **Accept**, **Edit it** and **Keep**.
Decisions are shared and live (GitHub sign-in, reviewers list: `docs/COLLABORATE.md`).

StotraSamhita's own working rules for these reviews (what to ask, what not to ask again) are in the private notes repository
`ongoing-projects`, file `stotrasamhita/proofreading.md`. Read that first if you can open it; this page has the mechanics.

## What a text is made of

`books/<ID>/`, with `<ID>` the name of its repository where there is one:

| file | made by | |
|---|---|---|
| `manifest.json` | by hand | title; `"kind": "spelling"`, `"lang": "sa"`, `"group": "stotrasamhita"`, `"review": "text.html"`; `"parked": true` for a text set aside |
| `source.json` | by hand | the repository, and which TeX files make each volume and section |
| `notes.tsv` | by hand or by a chat | questions by verse number |
| `rounds/<ROUND>.json` | the proofreader | its round files (`{"round", "title", "rows": […]}`), by file and line |
| `text/`, `flags/` | `python3 -m lipi.texbook build` | the text and the notes as the page reads them. Never edited by hand |
| `decisions.json` | `lipi pull` | **the work** |

The page reads these files from this repository's `main`, so a push is all it takes to publish a question. `lipi publish` is not needed for
these texts, and should not be used: the site would then show the uploaded copy and no longer `main`.

## To ask something

1. Add a line to `notes.tsv`. The columns are separated by tabs: `verse  kind  old  new  why`.
   - `verse`: the number in the TeX comment, `3-21-19`. Where numbers begin again in each volume, `6:12-78` (volume 6).
   - `kind`: `question`, `sandhi`, `slip`, `meter` or `word`.
   - `old`: words exactly as they stand in the verse, occurring there once; `\n` where they run over a line.
   - `new`: the proposal; empty when there is none.
   - `why`: one plain sentence in English, with the evidence.

   Many rows from the proofreader (`proof.py round`) go in as `rounds/<ROUND>.json` instead. Never renumber a published round.
2. Build, from the branch of the text that is being reviewed:

   ```bash
   python3 -m lipi.texbook build books/<ID> --repo <clone of the text> --commit $(git -C <clone of the text> rev-parse HEAD)
   ```

   It lists each note it found no place for: a typing slip in `old`, or a place already corrected. None should be left unexplained.
3. Commit `books/<ID>/` and push to `main`. The page shows it within about five minutes.

A note keeps its id while its verse, kind, `old` and `new` stay the same, so a decision survives a new build.
Keys go by position (`<volume>.<section>.<chapter>.b<N>`): **take the decisions home before adding or removing a verse**, or changing the files in `source.json`.

## To take the decisions home

```bash
lipi pull books/<ID>
```

```bash
python3 -m lipi.texbook apply books/<ID> --repo <clone of the text>
```

`lipi pull` only reads; it needs `LIPI_SUPABASE_URL` and, as `LIPI_SUPABASE_ANON_KEY`, the public key, both in `review/config.js`. `apply` shows every change;
add `--write` to make them. It changes only the line an edit came from. An edit whose verse has changed since is listed as BY HAND and left alone.
Edits marked doubtful are never applied. Then commit in the text's own repository, build again here, and push both.

**Keep** means the text is right as it stands: do not ask it again. Leave the line in `notes.tsv`, so the answer stays with the question.

## A new text

1. Write `manifest.json` and `source.json` (copy those of a text like it), build, and add it to `books.json` in this folder.
2. Give it a row in the shared table, once; until then the page can be read but not decided on. The editor runs this in the Supabase SQL editor:

   ```sql
   insert into books (id, title) values ('<ID>', '<title>') on conflict (id) do nothing;
   ```

## Where things stand

```bash
python3 -m lipi.status
```

prints every book on the site: notes open, edits waiting to go into the text, and who did what in the last seven days.
