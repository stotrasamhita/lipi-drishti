"""What `lipi` says to do next, prepare, the check before publishing, and accept."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from lipi import cli, shared, steps, suggest  # noqa: E402
from lipi.book import read_json, write_json  # noqa: E402
from test_shared import FakeSupabase, make_book  # noqa: E402


@pytest.fixture
def bk(tmp_path):
    b = make_book(tmp_path)
    m = b.manifest()
    m["pages"] = {str(p["n"]): {} for p in read_json(b.ocr_path)["pages"]}
    m["pdf"] = {**(m.get("pdf") or {}), "name": "my book.pdf"}
    b.save_manifest(m)
    for f in b.pages_dir.glob("*.jpg"):
        f.unlink()
    return b


def images(b):
    b.pages_dir.mkdir(exist_ok=True)
    for n in b.manifest()["pages"]:
        (b.pages_dir / f"{int(n):04d}.jpg").write_bytes(b"jpg")


def test_next_steps_and_where_the_pdf_is(bk, capsys):
    cmds = [c for c, _ in steps.next_steps(bk)]
    assert any(c.startswith("lipi proof") for c in cmds) and "--pdf 'my book.pdf'" in cmds[-1]
    (bk.root.parent / "my book.pdf").write_bytes(b"%PDF")
    assert "--pdf" not in steps.next_steps(bk)[-1][0]
    images(bk)
    assert not any("lipi pages" in c for c, _ in steps.next_steps(bk))
    steps.report(bk)
    assert "lipi prepare" in capsys.readouterr().out


def test_next_steps_write_nothing(bk):
    before = {f: f.read_bytes() for f in bk.root.rglob("*") if f.is_file()}
    steps.next_steps(bk)
    assert before == {f: f.read_bytes() for f in bk.root.rglob("*") if f.is_file()}


def test_publish_refuses_a_book_without_page_images(bk, monkeypatch, capsys):
    fake = FakeSupabase()
    c = shared.Client(url="https://x.supabase.co", key="service", session=fake)
    monkeypatch.setattr(shared, "Client", lambda **k: c)
    with pytest.raises(SystemExit) as e:
        cli.main(["publish", str(bk.root)])
    assert "lipi pages" in str(e.value) and not fake.files
    images(bk)
    cli.main(["publish", str(bk.root)])
    out = capsys.readouterr().out
    assert f"https://stotrasamhita.github.io/lipi-drishti/?book={bk.manifest()['id']}" in out and "note: lipi proof" in out


def test_prepare_goes_on_without_the_pdf(bk, monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(cli, "cmd_proof", lambda a: ran.append("proof"))
    monkeypatch.chdir(bk.root)
    with pytest.raises(SystemExit):
        cli.main(["prepare", str(bk.root)])
    out = capsys.readouterr().out
    assert ran == ["proof"] and "where is my book.pdf?" in out and "== sections" in out


def test_accept_takes_the_certain_verdicts_only():
    item = lambda w, kinds, s: {"words": [w], "text": "क", "kinds": kinds, "suggest": s}
    doc = {"source": "claude", "items": [item("p1.w1", ["claude"], ["ख"]), item("p1.w2", ["claude", "claude-ok"], []),
                                         item("p1.w3", ["claude", "claude-doubt"], ["ग"]), item("p1.w4", ["claude"], ["घ"])]}
    dec = {"items": {"p1.w4": {"words": ["p1.w4"], "old": "क", "status": "keep"}}}
    assert suggest.accept(doc, dec) == {"fix": 1, "keep": 1}
    assert dec["items"]["p1.w1"]["new"] == "ख" and dec["items"]["p1.w1"]["by"] == "claude"
    assert "p1.w3" not in dec["items"] and "by" not in dec["items"]["p1.w4"]
