"""The second reading (Bodhan) without the model: laying it beside Kraken's, the flags, and the read command."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lipi import bodhan, kraken, normalize  # noqa: E402
from lipi.book import Book, new_manifest, read_json, write_json  # noqa: E402
from lipi.cli import main  # noqa: E402


def word(t, x, sp=True):
    return {"t": t, "box": [x, 10, x + 10 * len(t), 40], "sp": sp, "ch": [[c, 0.8] for c in t]}


LINES = [{"box": [0, 10, 300, 40], "words": [word("𑌰𑌾𑌮𑌃", 0), word("𑌕𑌤", 100, False), word("॥", 200, False)]},
         {"box": [0, 70, 300, 100], "words": [word("𑌚𑌰𑌤𑌿𑌮𑌨", 0, False)]}]
PAGE = {"schema": kraken.RAW_SCHEMA, "page": 1, "width": 1000, "height": 2000, "angle": 0.0, "pitch": 60.0, "lines": LINES}


def says(t, p=0.99):
    return {"t": t, "p": [p] * len(t)}


def test_combine_takes_bodhans_text_and_krakens_places():
    got = bodhan.combine(LINES[0], says("रामः क्त॥"))
    assert [(w["t"], w.get("k"), w["box"]) for w in got] == [
        ("रामः", None, [0, 10, 40, 40]), ("क्त", ["कत", 0.8], [100, 10, 120, 40]), ("॥", None, [200, 10, 210, 40])]


def test_combine_divides_a_word_kraken_ran_together():
    got = bodhan.combine(LINES[1], says("चर तिमन"))
    assert [(w["t"], w.get("k"), w["box"][0], w["box"][2]) for w in got] == [("चर", None, 0, 20), ("तिमन", None, 20, 60)]


def test_svaras_are_no_difference():
    got = bodhan.combine(LINES[0], says("रा॒मः॑ कत॥"))
    assert [w["t"] for w in got] == ["रा॒मः॑", "कत", "॥"] and not any("k" in w for w in got)
    kraken_saw_one = {"box": [0, 10, 300, 40], "words": [word("𑌰𑌾॒𑌮𑌃", 0, False)]}
    assert "k" not in bodhan.combine(kraken_saw_one, says("रामः"))[0]


@pytest.mark.parametrize("t", ["", "च", "चरतिमन चरतिमन"])
def test_a_reading_that_lost_its_place_is_not_used(t):
    assert bodhan.combine(LINES[1], says(t)) is None


def test_every_letter_kraken_read_is_kept_in_some_word():
    got = bodhan.combine(LINES[0], says("मः कत॥"))
    assert got[0]["k"][0] == "रामः"


def test_tidy_keeps_probabilities_in_step():
    assert bodhan.tidy(" क\u2581 ख ", [.1, .9, .8, .7, .6, .5]) == ("क ख", [.9, .8, .6])


def make(tmp_path, *lines):
    b = Book(tmp_path / "bk")
    b.save_manifest(new_manifest("bk", engine={"name": "kraken", "script": "Grantha"}))
    write_json(b.raw_page_path(1), PAGE, indent=None)
    write_json(b.bodhan_page_path(1), {"schema": bodhan.RAW_SCHEMA, "page": 1, "lines": [says(*x) for x in lines]}, indent=None)
    b.freeze()
    main(["normalize", str(b.root)])
    return b, {i["id"]: i for i in read_json(b.suspects_path)["items"] if "differ" in i["kinds"]}


def test_differing_words_are_flagged_with_krakens_reading(tmp_path):
    b, got = make(tmp_path, ("रामः क्त॥",), ("च",))
    p = read_json(b.ocr_path)["pages"][0]
    assert normalize.words_text(p) == "रामः क्त॥\nचरतिमन" and p["lines"][1]["b"] == "च"
    assert got["p1.w2"]["suggest"] == ["कत"] and got["p1.w4"]["suggest"] == [] and len(got) == 2
    assert b.verify() == [] and "bodhan/0001.json.gz" in b.sums_path.read_text()
    b.bodhan_page_path(1).write_bytes(b"x")
    assert b.verify() == ["changed: raw/bodhan/0001.json.gz"]


def test_on_a_page_with_svaras_only_where_bodhan_is_unsure(tmp_path):
    _, got = make(tmp_path, ("रा॒मः क्त॑॥",), ("च॒रतिमप॑",))
    assert got == {}
    _, got = make(tmp_path / "b", ("रा॒मः क्त॑॥",), ("च॒रतिमप॑", 0.7))
    assert list(got) == ["p1.w4"] and got["p1.w4"]["suggest"] == []  # Kraken's reading would lose the svaras


def test_read_command_adds_a_second_reading(tmp_path, monkeypatch):
    np = pytest.importorskip("numpy")
    from lipi import vision

    pdf, model, second = tmp_path / "a.pdf", tmp_path / "m.safetensors", tmp_path / "bo"
    second.mkdir()
    for f in (pdf, model, second / "model.safetensors"):
        f.write_bytes(f.name.encode())
    made = []

    class K:
        def __init__(self, model):
            made.append("k")

        def page(self, n, gray, dpi):
            return {**PAGE, "page": n}

    class B:
        device = "cpu"

        def __init__(self, model):
            made.append("b")

        def lines(self, images):
            return [("रामः क्त॥", [0.9] * 9), ("चरतिमन", [0.9] * 7)]

    monkeypatch.setattr(kraken, "Reader", K)
    monkeypatch.setattr(bodhan, "Reader", B)
    monkeypatch.setattr(bodhan, "lines_of", lambda *a: [None, None])
    monkeypatch.setattr(kraken, "render", lambda *a: np.zeros((2, 2), np.uint8))
    monkeypatch.setattr(vision, "pdf_page_count", lambda p: 2)
    args = ["read", str(pdf), "--out", str(tmp_path / "bk"), "--model", str(model)]
    main(args)
    b = Book(tmp_path / "bk")
    assert b.frozen and made == ["k"]
    main(args + ["--bodhan", str(second)])  # added later, to a frozen reading
    assert made == ["k", "b"] and b.verify() == [] and "क्त" in b.ocr_txt_path.read_text(encoding="utf-8")
    for again in (args, args + ["--bodhan", str(second)]):
        with pytest.raises(SystemExit, match="frozen"):
            main(again)
    b.sums_path.unlink()
    with pytest.raises(SystemExit, match="give --bodhan"):
        main(args)
    (second / "model.safetensors").write_bytes(b"other")
    with pytest.raises(SystemExit, match="another Bodhan model"):
        main(args + ["--bodhan", str(second)])


def test_no_second_reading_once_there_are_decisions(tmp_path):
    pdf, model, second = tmp_path / "a.pdf", tmp_path / "m.safetensors", tmp_path / "bo"
    second.mkdir()
    for f in (pdf, model, second / "model.safetensors"):
        f.write_bytes(f.name.encode())
    b = Book(tmp_path / "bk")
    from lipi.book import sha256_file
    b.save_manifest(new_manifest("bk", pdf, pages=1, engine={"name": "kraken", "model": "m", "model_sha256": sha256_file(model), "dpi": 300}))
    write_json(b.raw_page_path(1), PAGE, indent=None)
    write_json(b.decisions_path, {"items": {"p1.w1": {"words": ["p1.w1"], "status": "ok"}}})
    with pytest.raises(SystemExit, match="decisions already"):
        main(["read", str(pdf), "--out", str(b.root), "--model", str(model), "--bodhan", str(second)])


def test_lines_are_found_again_on_the_page():
    np = pytest.importorskip("numpy")
    pytest.importorskip("scipy")
    pytest.importorskip("PIL")
    gray = np.full((900, 1200), 255, np.uint8)
    for y in range(100, 800, 70):
        for x in range(100, 1100, 40):
            gray[y:y + 30, x:x + 22] = 0
    _, _, back, cuts = kraken.page_lines(gray)
    page = {"lines": [{"box": kraken.line_box(back, *c)} for c in cuts[1:4]]}
    got = bodhan.lines_of(gray, page)
    assert len(got) == 3 and got[0].size == (982, 30)
    with pytest.raises(RuntimeError, match="not the ones Kraken read"):
        bodhan.lines_of(gray, {"lines": [{"box": [0, 0, 50, 50]}]})
