"""The shared review store (Supabase): publish a book, pull decisions back, manage reviewers.

Needs, in the environment (never in a file in the repo):
  LIPI_SUPABASE_URL           https://<project>.supabase.co
  LIPI_SUPABASE_SERVICE_KEY   the project's service_role key (Settings → API); it bypasses row-level
                              security, so keep it on your machine only
`lipi pull` only reads, so it also works with the public anon key (LIPI_SUPABASE_ANON_KEY).
docs/COLLABORATE.md has the whole setup.
"""

import json
import mimetypes
import os
from pathlib import Path

from .sections import SHARED_SUFFIX
from .sections import merge as merge_sections

BUCKET = "books"


class SharedError(RuntimeError):
    pass


class Client:
    def __init__(self, url=None, key=None, session=None, need_service=True):
        self.url = (url or os.environ.get("LIPI_SUPABASE_URL") or "").rstrip("/")
        key = key or os.environ.get("LIPI_SUPABASE_SERVICE_KEY") or (None if need_service else os.environ.get("LIPI_SUPABASE_ANON_KEY"))
        if not self.url or not key:
            raise SharedError("set LIPI_SUPABASE_URL and LIPI_SUPABASE_SERVICE_KEY"
                              + ("" if need_service else " (or LIPI_SUPABASE_ANON_KEY to read)") + "; see docs/COLLABORATE.md")
        if session is None:
            import requests

            session = _Guarded(requests.Session(), self.url)
        self.s = session
        if key.startswith("sb_"):
            # new-style keys (sb_secret_..., sb_publishable_...) are not JWTs: apikey header only,
            # the API gateway turns it into the right role
            self.s.headers.update({"apikey": key})
        else:
            self.s.headers.update({"apikey": key, "Authorization": f"Bearer {key}"})

    def _check(self, r, what):
        if r.status_code >= 300:
            hint = ""
            if '"42501"' in r.text:
                hint = (" (the key acts as an ordinary visitor: LIPI_SUPABASE_SERVICE_KEY must be the service_role"
                        " / sb_secret_ key, not the anon / publishable one)")
            raise SharedError(f"{what}: HTTP {r.status_code}: {r.text[:300]}{hint}")
        return r

    # ---------------- tables (PostgREST)
    def select(self, table, params):
        out, offset = [], 0
        while True:
            q = dict(params, offset=str(offset), limit="1000")
            r = self._check(self.s.get(f"{self.url}/rest/v1/{table}", params=q), f"read {table}")
            rows = r.json()
            out.extend(rows)
            if len(rows) < 1000:
                return out
            offset += 1000

    def upsert(self, table, rows, ignore_duplicates=False):
        pref = "resolution=ignore-duplicates" if ignore_duplicates else "resolution=merge-duplicates"
        for i in range(0, len(rows), 500):
            self._check(self.s.post(f"{self.url}/rest/v1/{table}", data=json.dumps(rows[i:i + 500], ensure_ascii=False).encode("utf-8"),
                                    headers={"Content-Type": "application/json", "Prefer": pref + ",return=minimal"}),
                        f"write {table}")

    def delete(self, table, params):
        self._check(self.s.delete(f"{self.url}/rest/v1/{table}", params=params, headers={"Prefer": "return=minimal"}),
                    f"delete from {table}")

    # ---------------- storage
    def list_objects(self, prefix):
        names, offset = set(), 0
        while True:
            r = self._check(self.s.post(f"{self.url}/storage/v1/object/list/{BUCKET}",
                                        json={"prefix": prefix, "limit": 1000, "offset": offset}), "list files")
            rows = r.json()
            names.update(x["name"] for x in rows)
            if len(rows) < 1000:
                return names
            offset += 1000

    def upload(self, path, data, content_type):
        self._check(self.s.post(f"{self.url}/storage/v1/object/{BUCKET}/{path}", data=data,
                                headers={"Content-Type": content_type, "x-upsert": "true", "Cache-Control": "max-age=300"}),
                    f"upload {path}")


class _Guarded:
    """A requests.Session whose network failures become one-line SharedErrors."""

    def __init__(self, s, url):
        self._s, self._url = s, url
        self.headers = s.headers

    def _call(self, method, *a, **k):
        import requests

        k.setdefault("timeout", 120)
        try:
            return getattr(self._s, method)(*a, **k)
        except requests.exceptions.SSLError as e:
            raise SharedError(f"the secure connection to {self._url} was cut off ({type(e).__name__}). "
                              "Usually the network blocks the site (some Indian ISPs block *.supabase.co): try "
                              "another network or a VPN; docs/COLLABORATE.md, 'If supabase.co is blocked'") from None
        except requests.exceptions.ConnectionError as e:
            raise SharedError(f"cannot reach {self._url}: {str(e)[:200]}") from None
        except requests.exceptions.Timeout:
            raise SharedError(f"{self._url} did not answer in time") from None

    def get(self, *a, **k):
        return self._call("get", *a, **k)

    def post(self, *a, **k):
        return self._call("post", *a, **k)

    def delete(self, *a, **k):
        return self._call("delete", *a, **k)


def _ctype(p):
    if p.name.endswith(".gz"):
        return "application/octet-stream"  # served as is; the page gunzips it
    return mimetypes.guess_type(p.name)[0] or "application/octet-stream"


def publish(book, client, images=True, decisions=True, force_images=False, log=print):
    from .book import read_json

    m = book.manifest()
    bid = m["id"]
    client.upsert("books", [{"id": bid, "title": m.get("title") or bid}])
    if m.get("kind") == "spelling":
        return _publish_rounds(book, client, bid, decisions, log)
    files = [book.ocr_path, book.suspects_path, book.root / "pages.json", book.sections_path, book.manifest_path]
    sugg = sorted(book.suggestions_dir.glob("*.json")) if book.suggestions_dir.exists() else []
    for f in files:
        if f.exists():
            client.upload(f"{bid}/{f.name}", f.read_bytes(), _ctype(f))
    for f in sugg:
        client.upload(f"{bid}/suggestions/{f.name}", f.read_bytes(), _ctype(f))
    client.upload(f"{bid}/suggestions/index.json", json.dumps({"files": [f.name for f in sugg]}).encode(), "application/json")
    log(f"book files uploaded ({len(files) + len(sugg)})")
    if book.sections_path.exists():
        # the site's edits to sections are rows of this second "book"; what it holds is never overwritten here
        client.upsert("books", [{"id": bid + SHARED_SUFFIX, "title": f"{m.get('title') or bid}: sections"}])
    if images:
        imgs = sorted(book.pages_dir.glob("*.jpg")) if book.pages_dir.exists() else []
        have = set() if force_images else client.list_objects(f"{bid}/pages/")
        todo = [p for p in imgs if p.name not in have]
        for k, p in enumerate(todo, 1):
            client.upload(f"{bid}/pages/{p.name}", p.read_bytes(), "image/jpeg")
            if k % 20 == 0 or k == len(todo):
                log(f"  page images {k}/{len(todo)}")
        if not imgs:
            log("no page images (lipi pages BOOK --pdf ...): reviewers will see boxes and OCR text only")
        elif not todo:
            log(f"page images: all {len(imgs)} already there")
    if decisions and book.decisions_path.exists():
        dec = read_json(book.decisions_path)
        on_server = {r["key"] for r in client.select("decisions", {"book": f"eq.{bid}", "select": "key"})}
        new = [{"book": bid, "key": k, "doc": d, "deleted": False, "updated_by": "lipi"}
               for k, d in dec["items"].items() if k not in on_server]
        client.upsert("decisions", new)
        decl = [{"book": bid, "key": k, "by": "lipi"} for k in dec.get("auto_declined", [])]
        if decl:
            client.upsert("declined", decl, ignore_duplicates=True)
        log(f"decisions: {len(new)} added; {len(dec['items']) - len(new)} already shared (left as the reviewers have them)")
    return bid


def _publish_rounds(book, client, bid, decisions, log):
    """A spelling book (no OCR): its review rounds (spelling.html) and its text (text.html). Decisions made on the page are
    never overwritten; local ones are added only where the page has none."""
    from .book import read_json

    rounds = sorted(book.rounds_dir.glob("*.json")) if book.rounds_dir.exists() else []
    rounds = [f for f in rounds if f.name != "index.json"]
    client.upload(f"{bid}/manifest.json", book.manifest_path.read_bytes(), "application/json")
    for f in rounds:
        client.upload(f"{bid}/rounds/{f.name}", f.read_bytes(), "application/json")
    client.upload(f"{bid}/rounds/index.json", json.dumps({"rounds": [f.stem for f in rounds]}).encode(), "application/json")
    log(f"rounds uploaded: {', '.join(f.stem for f in rounds) or 'none'}")
    text = sorted(book.text_dir.glob("*")) if book.text_dir.exists() else []
    for f in text:
        client.upload(f"{bid}/text/{f.name}", f.read_bytes(), _ctype(f))
    if text:
        log(f"text uploaded ({len(text)} files)")
    flags = sorted((book.root / "flags").glob("*.json")) if (book.root / "flags").exists() else []
    for f in flags:
        client.upload(f"{bid}/flags/{f.name}", f.read_bytes(), "application/json")
    if flags:
        log(f"flags uploaded ({len(flags)} files)")
    if decisions and book.decisions_path.exists():
        dec = read_json(book.decisions_path)
        on_server = {r["key"] for r in client.select("decisions", {"book": f"eq.{bid}", "select": "key"})}
        new = [{"book": bid, "key": k, "doc": d, "deleted": False, "updated_by": "lipi"}
               for k, d in dec["items"].items() if k not in on_server]
        client.upsert("decisions", new)
        log(f"decisions: {len(new)} added; {len(dec['items']) - len(new)} already shared")
    return bid


def pull(book, client, log=print):
    """Shared decisions -> decisions.json. The shared copy wins; decisions only here are kept and listed."""
    from .apply import empty_decisions
    from .book import read_json, write_json

    m = book.manifest()
    bid = m["id"]
    rows = client.select("decisions", {"book": f"eq.{bid}", "select": "key,doc,deleted,updated_by,updated_at", "order": "key"})
    declined = [r["key"] for r in client.select("declined", {"book": f"eq.{bid}", "select": "key", "order": "key"})]
    if book.decisions_path.exists():
        local = read_json(book.decisions_path)
    elif m.get("kind") == "spelling":
        local = {"schema": "lipi-drishti/decisions@1", "book": bid, "items": {}}
    else:
        local = empty_decisions(read_json(book.ocr_path))
    items = {}
    by = {}
    for r in rows:
        if r["deleted"]:
            continue
        d = dict(r["doc"])
        d["who"] = r["updated_by"]
        items[r["key"]] = d
        by[r["updated_by"]] = by.get(r["updated_by"], 0) + 1
    server_keys = {r["key"] for r in rows}
    only_local = {k: d for k, d in local["items"].items() if k not in server_keys}
    covered = {w for d in items.values() for w in d.get("words") or []}
    kept = 0
    for k, d in only_local.items():
        if not any(w in covered for w in d.get("words") or [k]):
            items[k] = d
            kept += 1
    local["items"] = dict(sorted(items.items()))
    local["auto_declined"] = sorted(set(local.get("auto_declined", [])) | set(declined))
    write_json(book.decisions_path, local)
    edits = client.select("decisions", {"book": f"eq.{bid}{SHARED_SUFFIX}", "select": "key,doc,deleted", "order": "key"})
    if edits:
        before = read_json(book.sections_path) if book.sections_path.exists() else None
        after = merge_sections(before, edits, read_json(book.ocr_path))
        write_json(book.sections_path, after)
        log(f"{book.sections_path}: {len(after['sections'])} sections, with the {len(edits)} edited on the site")
    log(f"{book.decisions_path}: {len(items) - kept} shared decisions"
        + (f" ({', '.join(f'@{k} {v}' for k, v in sorted(by.items(), key=lambda kv: -kv[1]))})" if by else "")
        + (f"; {kept} decisions only on this machine kept (lipi publish shares them)" if kept else ""))
    return local


def reviewers(client, action, names=(), role="reviewer"):
    if action == "add":
        client.upsert("reviewers", [{"github": n.lstrip("@"), "role": role} for n in names])
    elif action == "remove":
        for n in names:
            client.delete("reviewers", {"github": f"eq.{n.lstrip('@')}"})
    return client.select("reviewers", {"select": "github,role,added_at", "order": "github"})
