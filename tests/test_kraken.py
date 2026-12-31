"""lipi read (Kraken) without Kraken: a made-up raw page, and the parts that need only numpy."""
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lipi import apply, kraken, normalize, proofbridge, suspects  # noqa: E402
from lipi.book import Book, new_manifest, read_json, write_json  # noqa: E402
from lipi.cli import main  # noqa: E402


def word(t, x, sp=True, ch=None, **more):
    return {"t": t, "box": [x, 10, x + 50, 40], "sp": sp, "ch": ch or [[c, 0.99] for c in t], **more}


RAW = {"schema": kraken.RAW_SCHEMA, "page": 3, "width": 1000, "height": 2000, "angle": 0.0, "pitch": 60.0, "lines": [
    {"box": [0, 10, 300, 40], "words": [
        word("𑌰𑌾𑌮𑌃", 0, ch=[["𑌰", 0.9], ["𑌾", 0.55, [["", 0.4]]], ["𑌮", 0.99], ["𑌃", 0.99]]),
        word("𑌕𑌤", 100, sp=False, miss=[[1, "𑍍", 0.3]]), word("॥", 200), word("௨௩", 250, sp=False)]},
    {"box": [0, 70, 300, 100], "words": [word("𑌚", 0, sp=False)]}]}


@pytest.fixture
def book(tmp_path):
    b = Book(tmp_path / "bk")
    b.save_manifest(new_manifest("bk", engine={"name": "kraken", "script": "Grantha"}))
    write_json(b.raw_page_path(3), RAW, indent=None)
    b.freeze()
    return b


def test_raw_pages_live_in_their_own_folder_and_verify(book):
    assert (book.root / "raw/kraken/0003.json.gz").exists() and "kraken/0003.json.gz" in book.sums_path.read_text()
    assert book.verify() == []
    write_json(book.raw_page_path(4), RAW, indent=None)
    assert book.verify() == ["not in SHA256SUMS: raw/kraken/0004.json.gz"]


def test_normalised_page_is_devanagari_with_ids_boxes_and_choices(book):
    main(["normalize", str(book.root)])
    p = read_json(book.ocr_path)["pages"][0]
    assert normalize.words_text(p) == "रामः कत॥ २३\nच"
    assert book.ocr_txt_path.read_text(encoding="utf-8").count("रामः कत॥ २३\nच") == 1
    w = p["words"][0]
    assert (w["id"], w["c"], w["box"], w["alt"]) == ("p3.w1", 0.55, [0.0, 0.005, 0.05, 0.02], [[1, "", 0.4]])
    assert p["words"][1]["miss"] == [[1, "्", 0.3]] and [l["w"] for l in p["lines"]] == [[0, 3], [4, 4]]
    text, _, problems = apply.clean_text(read_json(book.ocr_path), {"items": {
        "p3.w2": {"words": ["p3.w2"], "old": "कत", "new": "क्त", "status": "fix"}}})
    assert not problems and "रामः क्त॥ २३" in text


def test_second_choice_flags(book):
    main(["normalize", str(book.root)])
    got = {i["id"]: i for i in read_json(book.suspects_path)["items"]}
    assert "second" in got["p3.w1"]["kinds"] and any("ा or nothing" in r for r in got["p3.w1"]["reasons"])
    assert any("a ् was missed" in r for r in got["p3.w2"]["reasons"]) and "p3.w5" not in got


def test_second_readings_need_both_the_reader_and_gold():
    w = {"t": "कत", "sy": [["क", 0.9], ["त", 0.6]], "alt": [[1, "र", 0.3]], "miss": [[1, "्", 0.3]]}
    likes = lambda good: lambda t: 0.0 if t == good else -8.0  # noqa: E731
    assert proofbridge.second_readings(w, likes("क्त"))[0][1] == "क्त"
    assert proofbridge.second_readings(w, likes("क्र"))[0][1] == "क्र"  # two changes together
    assert proofbridge.second_readings(w, likes("कत")) == []            # gold is content with the word as read
    assert proofbridge.second_readings(w, likes("कम")) == []            # never a reading the reader did not see
    assert proofbridge.second_readings({"t": "क", "sy": [["क", 1.0]]}, likes("ख")) == []


def test_dva_cha():
    lm = lambda t: -5.0 * t.count("वाद्व") - 5.0 * t.count("चार")  # noqa: E731
    assert proofbridge.dva_cha("उवाद्व", lm) == [(5.0, "द्व", "उवाच")]
    assert proofbridge.dva_cha("चारं", lm) == [(5.0, "च", "द्वारं")]
    assert proofbridge.dva_cha("उवाच", lm) == [] and proofbridge.dva_cha("तद्वत् उच्च", lambda t: 0.0) == []


def test_decode_keeps_other_choices_and_near_misses():
    np = pytest.importorskip("numpy")
    # steps:            क    क    -    (्)   त    त
    p = np.array([[.05, .01, .98, .70, .02, .30],
                  [.90, .97, .01, .00, .01, .00],
                  [.00, .00, .01, .30, .00, .00],
                  [.05, .02, .00, .00, .97, .70]])
    chars, missed = kraken.decode(p, {1: "क", 2: "्", 3: "त"})
    assert [(c[0], c[2]) for c in chars] == [("क", 1), ("त", 4)]
    assert ("त", 0.05) in chars[0][3] and missed == [(1, "्", 0.3, 3)]


def test_words_split_at_spaces_and_dandas():
    chars = [(c,) for c in "कत।। म"]
    assert kraken.to_words(chars) == [(0, 2, False), (2, 4, True), (5, 6, False)]


def test_lines_are_found_and_cut_apart():
    np = pytest.importorskip("numpy")
    pytest.importorskip("scipy")
    ink = np.zeros((900, 1200), bool)
    for y in range(100, 800, 70):
        for x in range(100, 1100, 40):
            ink[y:y + 30, x:x + 22] = True
    ink[131:145, 140:160] = True  # a piece hanging under the first line
    lines, lab, pitch = kraken.find_lines(ink)
    assert len(lines) == 10 and abs(pitch - 70) <= 2
    img, x0, y0 = kraken.cut(lab, lines[0][1])
    assert (x0, y0) == (94, 94) and img.shape[0] == 45 + 12  # the hanging piece, and nothing of line 2


def test_read_command_resumes_and_refuses_another_model(tmp_path, monkeypatch):
    np = pytest.importorskip("numpy")
    from lipi import vision

    pdf, model, other = tmp_path / "a.pdf", tmp_path / "m.safetensors", tmp_path / "n.safetensors"
    for f in (pdf, model, other):
        f.write_bytes(f.name.encode())
    read = []

    class FakeReader:
        def __init__(self, model):
            pass

        def page(self, n, gray, dpi):
            read.append(n)
            if n == 2 and read.count(2) == 1:
                raise ValueError("bad page")
            return {**RAW, "page": n}

    monkeypatch.setattr(kraken, "Reader", FakeReader)
    monkeypatch.setattr(kraken, "render", lambda *a: np.zeros((2, 2), np.uint8))
    monkeypatch.setattr(vision, "pdf_page_count", lambda p: 3)
    args = ["read", str(pdf), "--out", str(tmp_path / "bk"), "--model"]
    main(args + [str(model)])
    b = Book(tmp_path / "bk")
    assert sorted(b.raw_pages()) == [1, 3] and not b.frozen
    with pytest.raises(SystemExit, match="another model"):
        main(args + [str(other)])
    main(args + [str(model)])
    assert read == [1, 2, 3, 2] and b.frozen and b.verify() == []
    with pytest.raises(SystemExit, match="frozen"):
        main(args + [str(model)])


def test_letter_probabilities_make_the_gain():
    w = {"t": "कत", "sy": [["क", 0.9], ["त", 0.5]], "alt": [[1, "म", 0.25]]}
    gain = proofbridge.second_readings(w, lambda t: 0.0 if t == "कम" else -10.0, weight=0.5)[0][0]
    assert gain == round(math.log(0.5) + 5.0, 2)
