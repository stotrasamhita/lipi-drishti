# Reviewing together

The review page runs on GitHub Pages (https://stotrasamhita.github.io/lipi-drishti/); a free
[Supabase](https://supabase.com) project holds the shared decisions and the book files. Anyone can open a
book and read; GitHub users you add as reviewers can decide. Decisions appear for everyone as they are made,
each stamped with the reviewer's GitHub name and kept in a log (`events`). `lipi pull` brings them back into
`decisions.json`, the record kept in git.

```
browser (GitHub Pages)  ── sign in with GitHub ──>  Supabase Auth
        │  reads book files + page images  <──────  Supabase Storage, bucket "books" (public)
        │  reads / writes decisions (live) <──────  Supabase Postgres (row-level security: reviewers only)
your machine:  lipi publish  ──>  (files, images, auto decisions)        lipi pull  <──  (decisions)
```

## One-time setup (about 15 minutes)

1. **Create the project.** At https://supabase.com sign in (with GitHub is fine), *New project*, any name
   (e.g. `lipi-drishti`), free plan, a region near you. Note the project URL
   (`https://<ref>.supabase.co`) and, under *Project Settings → API*, the **anon** key and the
   **service_role** key.
2. **Create the tables.** *SQL Editor → New query*, paste all of `supabase/schema.sql`, *Run*. (It can be run
   again after an update.)
3. **GitHub sign-in.**
   - On GitHub: *Settings → Developer settings → OAuth Apps → New OAuth App* (under the
     StotraSamhita organisation or your account). Homepage URL `https://stotrasamhita.github.io/lipi-drishti/`;
     Authorization callback URL `https://<ref>.supabase.co/auth/v1/callback`. Create, then *Generate a new
     client secret*.
   - In Supabase: *Authentication → Sign In / Providers → GitHub*: enable, paste the Client ID and secret, save.
   - *Authentication → URL Configuration*: Site URL `https://stotrasamhita.github.io/lipi-drishti/`; under
     Redirect URLs add `https://stotrasamhita.github.io/lipi-drishti/**` (and `http://127.0.0.1:8765/**` if
     you want to test locally).
4. **Tell the page where the project is.** Put the URL and the **anon** key in `review/config.js` and commit.
   Both are public by design; the database's rules decide who may write.
5. **Your machine** (never commit these; e.g. in your shell's startup file):
   ```bash
   export LIPI_SUPABASE_URL=https://<ref>.supabase.co
   export LIPI_SUPABASE_SERVICE_KEY=<service_role key>
   ```
   The service key bypasses all the rules: it stays on your machine only.
6. **Reviewers**: yourself first, then whoever you invite (GitHub usernames):
   ```bash
   lipi reviewers add karthikraman --editor
   ```
   ```bash
   lipi reviewers add some-volunteer another-volunteer
   ```
7. **The site**: merge into `main` and turn on GitHub Pages (*Settings → Pages → Source: GitHub Actions*);
   the `review page` workflow publishes `review/`.

## Per book

```bash
lipi pages books/vrataratnakara --pdf Vrataratnakara.pdf
```

```bash
lipi auto books/vrataratnakara
```

```bash
lipi publish books/vrataratnakara
```

`lipi publish` uploads the OCR, suspects, suggestions, printed page numbers and page images (only those not
yet there), and adds your local decisions (e.g. `lipi auto`'s) that are not yet shared, never overwriting a
reviewer's. Then share https://stotrasamhita.github.io/lipi-drishti/?book=vrataratnakara (the page without
`?book` lists the published books). Run it again after `lipi proof` or new page images.

To bring the work home:

```bash
lipi pull books/vrataratnakara
```

```bash
lipi apply books/vrataratnakara
```

`lipi pull` writes the shared decisions to `decisions.json` (the shared copy wins; each decision notes `who`);
commit it with `clean.txt`.

## How it behaves

- Not signed in: everything visible, nothing can be decided (a "Sign in with GitHub" button).
- Signed in but not a reviewer: the same, with a note to ask the editor.
- Reviewers: every decision is saved at once to the database (the header says when, or shows a red
  **NOT saved** with the reason). Decisions by others arrive live, with a notice ("@ravi: corrected सानं → स्नानं").
  If two people decide the same words, the later one stands; the log keeps both.
- Undo is shared too (the row is marked undone, so everyone's page drops it). Un-resolving an auto decision
  is remembered for everyone (`declined`).
- Sections (`sections.html`): `lipi publish` uploads `sections.json` as the draft; changes made on the site are kept over it, as
  rows under the book id `ID~sections`, apart from the decisions. Publishing again never overwrites them. `lipi pull`
  writes the result to `sections.json`: pull before editing that file by hand.
- `lipi review` on your own machine still works as before, with `decisions.json` as its store; use
  `lipi pull` before and `lipi publish` after if you mix the two.

## If supabase.co is blocked: the relay

Several Indian ISPs block `*.supabase.co` (2025-): the connection is cut off during the TLS handshake
(`curl -sv https://<ref>.supabase.co/rest/v1/` ends in `SSL_ERROR_SYSCALL`; `lipi` says "the secure connection
... was cut off"). Then everything goes through a small Cloudflare Worker, `relay/worker.js`, on
`lipi-relay.<your-subdomain>.workers.dev`:

- it forwards every request to the project (database, storage, live updates);
- it runs the GitHub sign-in itself (Supabase's own sign-in would send the browser to supabase.co): GitHub
  returns to the relay, which reads the GitHub username and hands the page a token signed with the project's
  JWT secret. The database's rules are unchanged: they check the GitHub username in the token.
  Supabase's own GitHub provider (step 3 above) is then not used.

Setup (about 10 minutes; Cloudflare's free plan is plenty):

1. **Cloudflare**: sign up at https://dash.cloudflare.com (free). Choose your `workers.dev` subdomain when asked
   (*Workers & Pages*). On your machine you need Node.js (`node --version`).
2. **GitHub OAuth app for the relay**: GitHub *Settings → Developer settings → OAuth Apps → New OAuth App*:
   Homepage `https://stotrasamhita.github.io/lipi-drishti/`; callback
   `https://lipi-relay.<your-subdomain>.workers.dev/lipi/callback`. *Generate a new client secret*.
3. **The project's JWT secret**: Supabase *Project Settings → JWT Keys* → the **Legacy JWT secret** (reveal and
   copy). It signs the reviewers' tokens, so it goes only into Cloudflare's secret store.
4. **Deploy**, from the repository:
   ```bash
   cd relay
   ```
   ```bash
   npx wrangler login
   ```
   ```bash
   npx wrangler secret put GITHUB_CLIENT_ID
   ```
   ```bash
   npx wrangler secret put GITHUB_CLIENT_SECRET
   ```
   ```bash
   npx wrangler secret put SUPABASE_JWT_SECRET
   ```
   ```bash
   npx wrangler deploy
   ```
   (Each `secret put` asks for the value; `deploy` prints the relay's address. If wrangler asks to create the
   worker first, let it.) `wrangler.toml` has the project URL and the sites allowed to sign in
   (`ALLOWED_ORIGINS`); edit them there if they change.
5. **Check**: `curl https://lipi-relay.<sub>.workers.dev/lipi/ping` prints `lipi-relay ok`, and
   `curl https://lipi-relay.<sub>.workers.dev/rest/v1/` answers with a JSON message from Supabase (no API key):
   the relay reaches the project.
6. **Use it**: in `review/config.js` set `relayUrl` to the relay's address (keep `supabaseUrl` and the anon key);
   on your machine set `LIPI_SUPABASE_URL` to the relay's address too (the service key stays as it is).

Signing in: *Sign in with GitHub* goes to the relay, then GitHub, then back to the page; the token lasts 7 days.
The first time, the page should then show `@yourname (editor)`: that also proves the database accepts the
relay's tokens.

## Costs and limits

Supabase's free plan: 500 MB database (decisions are tiny), 1 GB file storage (about 20 books of 250 pages
at 150 dpi), 5 GB a month of downloads (each reviewer loading a whole book's images is ~50 MB). A paused
free project (after a week without use) wakes up from the Supabase dashboard.
