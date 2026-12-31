"""The checks on text books (proofreader/corpus-checks: prose, verses, goldverse, witness, textflags)
and the glyph-name decoder, on a tiny made-up book. No corpus, no PDF, no credentials."""
import gzip
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CHECKS = ROOT / "proofreader" / "corpus-checks"
sys.path.insert(0, str(CHECKS))

import goldverse  # noqa: E402
import prose  # noqa: E402
import textbook  # noqa: E402
import verses  # noqa: E402
import witness  # noqa: E402

COMMON = "அவன் இதைக் கொண்டு வந்தான்."


def make_book(tmp_path, chapters):
    bk = tmp_path / "tb"
    (bk / "text").mkdir(parents=True)
    (bk / "manifest.json").write_text(json.dumps({"id": "tb", "kind": "spelling", "title": "சோதனை நூல்"}))
    doc = {"schema": "lipi-drishti/text@1", "vol": 1, "sections": [{"n": 1, "title": "முதல் பகுதி"}],
           "chapters": [{"id": f"1.01.{i:03d}", "sec": 1, "ch": i, "title": t, "blocks": b}
                        for i, (t, b) in enumerate(chapters, 1)]}
    with gzip.open(bk / "text" / "1.json.gz", "wt", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False)
    return str(bk)


def test_slip_needs_a_common_word_and_context(tmp_path):
    bk = make_book(tmp_path, [("ஒன்று", [COMMON] * 25 + ["அவன் இதைக் கீண்டு வந்தான்."])])
    got = [f for f in prose.slips(bk)]
    assert [(f["key"], f["old"], f["new"]) for f in got] == [("1.01.001.b26", "கீண்டு", "கொண்டு")]


def test_slip_leaves_endings_and_spelling_alone(tmp_path):
    bk = make_book(tmp_path, [("ஒன்று", ["அவன் ஆசைப் படுகிறான்."] * 25 + ["அவன் ஆசைச் படுகிறான்.", "அவன் ஸக்தி கொண்டு"] +
                               ["அவன் சக்தி கொண்டு"] * 25)])
    assert prose.slips(bk) == []


def test_mechanical_kinds(tmp_path):
    bk = make_book(tmp_path, [("ஒன்று", [
        "இது [தேவர்கள்](https://example.wordpress.com/x/) பற்றி.",
        "\u0ba4\u0bc7\u0bbe\u0bb7\u0bae\u0bcd[^1] என்றார்.",    # ோ typed as ே + ா
        "இது “ஒரு மேற்கோள் என்றார்.",
        "“இது தொடரும் மேற்கோள்.",
        "முடிவு.” என்றார்.",
        "[^2]: குறிப்பு.",
    ])])
    got = {(f["kind"], f["old"], f["new"]) for f in prose.mechanical(bk)}
    assert ("link", "[தேவர்கள்](https://example.wordpress.com/x/)", "தேவர்கள்") in got
    assert ("unicode", "\u0ba4\u0bc7\u0bbe\u0bb7\u0bae\u0bcd[^1]", "தோஷம்[^1]") in got
    kinds = sorted(f["kind"] for f in prose.mechanical(bk))
    # “… left open and never closed is a quote flag; the running quotation (b4, b5) is not
    assert kinds.count("quote") == 1 and kinds.count("footnote") == 2


def test_goldverse_folding():
    # the same line in Devanāgarī and as the book writes it, sandhi split and all
    dv = "गोविन्दयोगीन्द्रमथास्य शिष्यम्"
    tm, pos = goldverse.deva_tamil(dv)
    assert goldverse.key_pos(tm, pos)[0] == goldverse.tkey("கோவிந்த யோகீந்த்ரம் அதாஸ்ய சிஷ்யம்")
    assert goldverse.tkey("ஸெளந்தர்யம்") == goldverse.tkey("ஸௌந்தர்யம்")


def test_goldverse_proposes_devanagari(tmp_path):
    root = tmp_path / "corpus"
    root.mkdir()
    (root / "a.tex").write_text("\\shloka{नरत्वं देवत्वं नगवनमृगत्वं मशकता\npशुत्वं}\n"
                                "{सदा त्वत्पादाब्जस्मरणपरमानन्दलहरी ।}\n", encoding="utf-8")
    bk = make_book(tmp_path, [("ஒன்று", ["```verse sa-taml\nஸதா த்வத் பாதாப்ஜ ஸ்மரண பரமாநந்த லஹரீ |\n```"])])
    sys.modules.setdefault("corpus", type(sys)("corpus"))
    sys.modules["corpus"].gold = lambda: ["a.tex"]
    sys.modules["corpus"].reference = lambda: []
    sys.modules["corpus"].ROOT = str(root)
    got = goldverse.run(bk, root=str(root), files=["a.tex"])
    assert len(got) == 1 and got[0]["new"] == "```verse sa\nसदा त्वत्पादाब्जस्मरणपरमानन्दलहरी ।\n```"


def test_verses_majority_reading(tmp_path):
    v = "```verse ta\n{}\n```"
    good, bad = "அந்தணர் வேள்வி ஓர்க்கும் மழையால்", "அந்தணர் வேள்வி ஓர்க்கும் மழையாம்"
    bk = make_book(tmp_path, [("ஒன்று", [v.format(good)]), ("இரண்டு", [v.format(good)]), ("மூன்று", [v.format(bad)])])
    got = verses.run(bk)
    assert [(f["key"], f["new"]) for f in got] == [("1.01.003.b1", good)]


def test_witness_word_and_gap(tmp_path):
    text = [COMMON] * 5 + ["காடு, நாடு எல்லாம் பரமாத்மாதான். " + COMMON + " சொல்ல்யிருக்கிறது என்றார்."]
    bk = make_book(tmp_path, [("ஒன்று", text + ["சொல்லியிருக்கிறது இரண்டு", "சொல்லியிருக்கிறது மூன்று", "சொல்லியிருக்கிறது நான்கு"])])
    copy = tmp_path / "copy.txt"
    copy.write_text("### 0001\nஒன்று\n" + "\n".join([COMMON] * 5) +
                    "\nகாடு, நாடு எல்லாம் பரமாத்மாதான். காரியம், தியானம் இரண்டும் பரமாத்மாதான். " + COMMON +
                    " சொல்லியிருக்கிறது என்றார்.\n"
                    "சொல்லியிருக்கிறது இரண்டு சொல்லியிருக்கிறது மூன்று சொல்லியிருக்கிறது நான்கு\n", encoding="utf-8")
    got = witness.run(bk, 1, str(copy))
    assert any(f["old"] == "சொல்ல்யிருக்கிறது" and f["new"] == "சொல்லியிருக்கிறது" for f in got)
    gap = [f for f in got if "words more" in f["why"]]
    assert len(gap) == 1 and "காரியம், தியானம் இரண்டும்" in gap[0]["new"] and gap[0]["old"] in text[-1]


def test_glyph_names():
    pytest.importorskip("fontTools")
    pytest.importorskip("pdfminer")
    spec = importlib.util.spec_from_file_location("g2u", ROOT / "helper-scripts" / "glyphnames2unicode.py")
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    assert g.name2text("u0B95_u0BBF.abvs") == "கி"
    assert g.name2text("u0B95_u0BCD_u0BB7.akhn") == "க்ஷ"
    assert g.name2text("glyph175") == "ஜு" and g.name2text("glyph42") is None
    # visual order: the pre-base sign drawn first, ா after
    assert g.reorder("ெகாண்டு") == "கொண்டு"
    assert g.reorder("ேகாயில்") == "கோயில்"
    assert g.reorder("ெக்ஷத்") == "க்ஷெத்"
