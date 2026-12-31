"""lipi publish / pull / reviewers against an in-memory stand-in for Supabase's REST and storage APIs."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from fixtures import sample_book_responses  # noqa: E402
from lipi import shared  # noqa: E402
from lipi.book import Book, read_json, write_json  # noqa: E402
from lipi.cli import main  # noqa: E402

KEYS = {"books": ("id",), "reviewers": ("github",), "decisions": ("book", "key"), "declined": ("book", "key")}


class R:
    def __init__(self, obj=None, code=200):
        self.status_code, self._obj = code, obj
        self.text = json.dumps(obj)

    def json(self):
        return self._obj


class FakeSupabase:
    def __init__(self):
        self.tables = {t: {} for t in KEYS}
        self.files = {}
        self.headers = {}

    def _filter(self, table, params):
        rows = list(self.tables[table].values())
        for k, v in params.items():
            if isinstance(v, str) and v.startswith("eq."):
                rows = [r for r in rows if str(r.get(k)) == v[3:]]
        off, lim = int(params.get("offset", 0)), int(params.get("limit", 10**9))
        return rows[off:off + lim]

    def get(self, url, params=None):
        table = url.rsplit("/", 1)[1]
        return R(self._filter(table, params or {}))

    def post(self, url, data=None, json=None, headers=None):
        m = re.search(r"/rest/v1/(\w+)$", url)
        if m:
            table = m.group(1)
            rows = __import__("json").loads(data)
            ignore = "ignore-duplicates" in (headers or {}).get("Prefer", "")
            for r in rows:
                k = tuple(r[c] for c in KEYS[table])
                if ignore and k in self.tables[table]:
                    continue
                self.tables[table][k] = {**self.tables[table].get(k, {}), **r}
            return R([], 201)
        if "/object/list/" in url:
            pre = json["prefix"]
            return R([{"name": p[len(pre):]} for p in self.files if p.startswith(pre)])
        path = url.split("/storage/v1/object/books/", 1)[1]
        self.files[path] = data
        return R({}, 200)

    def delete(self, url, params=None, headers=None):
        table = url.rsplit("/", 1)[1]
        for r in self._filter(table, params or {}):
            self.tables[table].pop(tuple(r[c] for c in KEYS[table]))
        return R([], 204)


def make_book(tmp_path):
    d = tmp_path / "json"
    d.mkdir()
    for n, r in sample_book_responses().items():
        (d / f"{n:04d}.json").write_text(json.dumps({"responses": [r]}, ensure_ascii=False))
    main(["import", str(d), "--out", str(tmp_path / "bk"), "--id", "demo"])
    book = Book(tmp_path / "bk")
    (book.root / "pages").mkdir()
    for n in (1, 2):
        (book.root / "pages" / f"{n:04d}.jpg").write_bytes(b"\xff\xd8jpg")
    return book


def test_publish_then_pull(tmp_path):
    book = make_book(tmp_path)
    fake = FakeSupabase()
    c = shared.Client(url="https://x.supabase.co", key="service", session=fake)
    write_json(book.decisions_path, {"schema": "lipi-drishti/decisions@1", "items": {
        "p1.w5": {"words": ["p1.w5"], "old": "सानं", "new": "स्नानं", "status": "fix", "by": "auto"}},
        "auto_declined": ["p2.w1"]})
    shared.publish(book, c, log=lambda *a: None)
    assert {"demo/ocr.json.gz", "demo/suspects.json", "demo/manifest.json", "demo/pages/0001.jpg",
            "demo/suggestions/index.json"} <= set(fake.files)
    assert ("demo",) in fake.tables["books"] and ("demo", "p1.w5") in fake.tables["decisions"]
    assert ("demo", "p2.w1") in fake.tables["declined"]

    # a reviewer changes it online, another adds one; publishing again must not overwrite them
    fake.tables["decisions"][("demo", "p1.w5")].update(doc={"words": ["p1.w5"], "old": "सानं", "status": "keep"}, updated_by="ravi")
    fake.tables["decisions"][("demo", "p2.w5")] = {"book": "demo", "key": "p2.w5", "deleted": False, "updated_by": "meera",
                                                   "doc": {"words": ["p2.w5"], "old": "ब्राझे", "new": "ब्राह्मे", "status": "fix"}}
    fake.files.pop("demo/pages/0002.jpg")
    shared.publish(book, c, log=lambda *a: None)
    assert fake.tables["decisions"][("demo", "p1.w5")]["doc"]["status"] == "keep"
    assert "demo/pages/0002.jpg" in fake.files          # only the missing image re-sent

    # undone online: soft-deleted rows do not come back
    fake.tables["decisions"][("demo", "p3.w1")] = {"book": "demo", "key": "p3.w1", "deleted": True, "updated_by": "meera", "doc": {}}
    write_json(book.decisions_path, {"schema": "lipi-drishti/decisions@1", "items": {
        "p4.w2": {"words": ["p4.w2"], "old": "।", "status": "keep"}}})
    dec = shared.pull(book, c, log=lambda *a: None)
    assert dec["items"]["p1.w5"]["status"] == "keep" and dec["items"]["p1.w5"]["who"] == "ravi"
    assert dec["items"]["p2.w5"]["new"] == "ब्राह्मे" and "p3.w1" not in dec["items"]
    assert "p4.w2" in dec["items"]                       # only local, not overlapping: kept
    assert dec["auto_declined"] == ["p2.w1"]
    assert read_json(book.decisions_path)["items"].keys() == dec["items"].keys()


def test_reviewers(tmp_path):
    fake = FakeSupabase()
    c = shared.Client(url="https://x.supabase.co", key="service", session=fake)
    rows = shared.reviewers(c, "add", ["@karthikraman", "meera"])
    assert {r["github"] for r in rows} == {"karthikraman", "meera"}
    rows = shared.reviewers(c, "remove", ["meera"])
    assert [r["github"] for r in rows] == ["karthikraman"]


def test_missing_credentials(monkeypatch):
    for k in ("LIPI_SUPABASE_URL", "LIPI_SUPABASE_SERVICE_KEY", "LIPI_SUPABASE_ANON_KEY"):
        monkeypatch.delenv(k, raising=False)
    try:
        shared.Client()
    except shared.SharedError as e:
        assert "COLLABORATE" in str(e)
    else:
        raise AssertionError("expected SharedError")


def test_suggest_tsv(tmp_path):
    from lipi import suggest

    book = make_book(tmp_path)
    tsv = tmp_path / "p.tsv"
    tsv.write_text("# pass\np1.w5\t-\tस्नानं\tfix\tprint स्नानं\np1.w7\tp1.w8\tविधिवत्\tfix\tone word\n"
                   "p2.w4\t-\t=\tok\tcorrect\np2.w5\t-\tब्राह्मे\tdoubt\tunclear\np9.w1\t-\tx\tfix\tbad id\n", encoding="utf-8")
    path, doc, problems = suggest.add(book, "claude", suggest.load_tsv(tsv))
    by = {it["id"]: it for it in doc["items"]}
    assert by["p1.w5"]["suggest"] == ["स्नानं"] and by["p1.w5"]["kinds"] == ["claude"]
    assert by["p1.w7-8"]["text"] == "विधि-\nवत्" and by["p1.w7-8"]["suggest"] == ["विधिवत्"]
    assert by["p2.w4"]["suggest"] == [] and "claude-ok" in by["p2.w4"]["kinds"]
    assert "claude-doubt" in by["p2.w5"]["kinds"] and problems == ["p9.w1: unknown word id"]
    assert doc["pages_read"] == [1, 2]


def test_spelling_book(tmp_path):
    """A spelling book (no OCR): rounds go up, page decisions come back, local ones never overwrite them."""
    bk = tmp_path / "dk"
    (bk / "rounds").mkdir(parents=True)
    write_json(bk / "manifest.json", {"schema": "lipi-drishti/book@1", "id": "dk", "kind": "spelling", "title": "DK"})
    write_json(bk / "rounds" / "N1.json", {"round": "N1", "rows": [{"key": "சக்தி", "current": "சக்தி", "proposed": "ஶக்தி"}]})
    (bk / "text").mkdir()
    write_json(bk / "text" / "7.json.gz", {"vol": 7, "chapters": []})
    (bk / "flags").mkdir()
    write_json(bk / "flags" / "7.json", {"schema": "lipi-drishti/flags@1", "vol": 7, "flags": []})
    book = Book(bk)
    fake = FakeSupabase()
    c = shared.Client(url="https://x.supabase.co", key="service", session=fake)
    shared.publish(book, c, log=lambda *a: None)
    assert {"dk/manifest.json", "dk/rounds/N1.json", "dk/rounds/index.json", "dk/text/7.json.gz", "dk/flags/7.json"} <= set(fake.files)
    assert json.loads(fake.files["dk/rounds/index.json"]) == {"rounds": ["N1"]}
    assert ("dk",) in fake.tables["books"] and not any(p.startswith("dk/pages/") for p in fake.files)

    fake.tables["decisions"][("dk", "சக்தி")] = {"book": "dk", "key": "சக்தி", "deleted": False, "updated_by": "ravi",
                                                 "doc": {"kind": "spelling", "old": "சக்தி", "new": "ஶக்தி", "status": "fix"}}
    dec = shared.pull(book, c, log=lambda *a: None)
    assert dec["items"]["சக்தி"]["status"] == "fix" and dec["items"]["சக்தி"]["who"] == "ravi"
    dec["items"]["சக்தி"]["status"] = "keep"
    write_json(book.decisions_path, dec)
    shared.publish(book, c, log=lambda *a: None)
    assert fake.tables["decisions"][("dk", "சக்தி")]["doc"]["status"] == "fix"
