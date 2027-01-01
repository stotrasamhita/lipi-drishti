# StotraSamhita texts on lipi-dṛṣṭi

**All proofreading questions on a StotraSamhita text go here**, not on a page made in a chat:
https://stotrasamhita.github.io/lipi-drishti/stotrasamhita/

One page per text, opened with `?book=ID` (https://stotrasamhita.github.io/lipi-drishti/stotrasamhita/?book=Bhagavatam-GitaPress).
It opens on the list of its open questions. The whole text is there to read, and each question stands under its verse, with **Accept**, **Edit it** and **Keep**.
Decisions are shared and live (GitHub sign-in, reviewers list: `docs/COLLABORATE.md`).

StotraSamhita's own working rules for these reviews (what to ask, what not to ask again) are in the private notes repository
`ongoing-projects`, file `stotrasamhita/proofreading.md`. Read that first if you can open it; this page has the mechanics.

## What a text is made of

`books/<ID>/`:

| file | made by | |
|---|---|---|
| `manifest.json`, `source.json` | by hand | the title; the repository, and which files make each volume and section (`lipi/texbook.py` has the options) |
| `notes/<topic>.tsv` (or `notes.tsv`) | a chat, or by hand | **the questions**. One file for each check, so that chats working side by side never touch each other's |
| `rounds/<ROUND>.json` | the proofreader | its round files, by file and line |
| `answers.tsv` | the daily workflow | **every question already answered**: kept, accepted or edited, by whom, when. Read it before asking |
| `decisions.json` | the daily workflow | everything decided on the page |
| `text/`, `flags/`, `applied.json` | the daily workflow | what the page reads |

Only the first three are written by people or chats. The workflow `texts` makes the rest: whenever a question is pushed to `main`, and once a day.
`lipi publish` is not for these texts.

## To ask something

1. Read `answers.tsv`, and the open questions (`notes*`, `flags/`). Ask nothing twice. A question whose answer was **Keep** is dropped by the build if it is asked again.
2. Write `books/<ID>/notes/<topic>.tsv`. **Each file is one list on the page, so make one for each check** ("Metre", "Avagraha after ā", "Svara that cannot occur"): the
   editor opens a list, sees what the check looked for, and answers that kind of question in one go. Two lines at the top name it:

   ```
   #title: Avagraha after ā
   #about: Words where ā + a was joined without ऽ. Found by comparing with the Gita Press print; about one in ten is a real compound.
   ```

   `#about` says how the questions were found and how far to trust them. If a check gives sure and unsure results, make two lists: the sure ones first, for quick work.
   A proofreader round becomes one list for each of its sections by itself. A question that two checks find stands once, in both lists.
   Then the heading `verse  kind  old  new  why` and the questions; the columns are separated by tabs.
   - `verse`: the number in the TeX comment, `3-21-19` or `1.1.3.2`. Where numbers begin again in each volume, `6:12-78` (volume 6).
     Where verses have no number, the file: `stotras/rama/NamaRamayanam.tex`; `old` must then stand in one place in it.
   - `kind`: `question`, `sandhi`, `slip`, `meter`, `svara`, `pada` or `word`.
   - `old`: words exactly as they stand in the verse, occurring there once; `\n` where they run over a line. `\-` may be left out.
   - `new`: the proposal; empty when there is none.
   - `why`: one plain sentence in English, with the evidence.
3. Check that every question finds its place. Nothing is written by this:

   ```bash
   python3 -m lipi.texbook check books/<ID> --repo <clone of the text>
   ```

4. Commit that one file and push it to `main`. The workflow does the rest; the page shows the questions some minutes later.

A note keeps its id while its verse, kind, `old` and `new` stay the same. Leave answered lines in the file.

## To take the corrections into the text

They go by themselves, once a day: the workflow `Apply corrections` in the text's own repository runs `itihaasa-styles/apply_corrections.py`,
writes the edits, makes the files that depend on them, and pushes. "Run workflow" on its page does it at once. By hand, in a clone of the text:

```bash
python3 ../itihaasa-styles/apply_corrections.py
```

It shows every change; `--write` makes them. What it will not do by itself, it lists:
- **BY HAND**: the line has changed since; the edit changes TeX commands or the number of lines; the file is made by a script; or the verse is copied from
  a full text, and must be corrected on that text's page.
- **WAITS FOR THE EDITOR**: another reviewer's edit. It goes in when the editor saves it too.

Edits marked doubtful are never applied. An edit that has gone in is noted in `applied.json` and is not looked at again, whatever becomes of the line later.

Keys go by position (`<volume>.<section>.<chapter>.b<N>`). A chapter keeps its number when files are added. When verses are added within a chapter, an edit
is still found by its words; an answer of **Keep** on a later verse of that chapter stays in `answers.tsv`.
Do not reorder volumes or sections in `source.json`: add new ones at the end.

## A new text

1. Write `manifest.json` and `source.json` (copy those of a text like it), run `check`, add it to `books.json` in this folder, and push.
   First look whether its files are already in another book: a file belongs to one book only.
2. Give it a row in the shared table, once; until then the page can be read but not decided on. The editor runs this in the Supabase SQL editor:

   ```sql
   insert into books (id, title) values ('<ID>', '<title>') on conflict (id) do nothing;
   ```
3. Put `.github/workflows/apply-corrections.yml` into its repository (copy it from `namavali-manjari`; `after:` names the scripts to run on a changed text,
   as in `vedamantra-book`).

The Taittirīya books are `"unlisted": true`: search engines are asked to pass them over. Do not link to them from other sites.

## Where things stand

```bash
python3 -m lipi.status
```

prints every book on the site: notes open, edits waiting to go into the text, and who did what in the last seven days.
