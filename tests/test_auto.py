import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lipi import apply, auto, proofbridge  # noqa: E402


def page(n, lines, width=600, height=900):
    """lines: [(y0, y1, [word texts]), ...] -> a normalised page; each word box 0.04 wide."""
    words, out_lines = [], []
    for li, (y0, y1, ts) in enumerate(lines):
        first = len(words)
        x = 0.1
        for k, t in enumerate(ts):
            w = 0.01 if t in ("1", "|", "।") else 0.04
            words.append({"id": f"p{n}.w{len(words) + 1}", "t": t, "c": 0.9, "box": [x, y0, x + w, y1],
                          "brk": "\n" if k == len(ts) - 1 else " ", "line": li, "sy": []})
            x += w + 0.01
        out_lines.append({"id": f"p{n}.l{li + 1}", "box": [0.1, y0, x, y1], "w": [first, len(words) - 1], "block": 0, "para": li})
    if words:
        words[-1]["brk"] = ""
    return {"n": n, "width": width, "height": height, "words": words, "lines": out_lines, "blocks": []}


BODY = ["अथ", "व्रतं", "प्रवक्ष्यामि", "सर्वकामफलप्रदम्"]


def book():
    pages = []
    for n in range(10, 16):
        top = [(0.03, 0.05, [str("०१२३४५६७८९"[(n - 8) % 10])]), (0.03, 0.05, ["व्रतरत्नाकरः"])] if n % 2 == 0 else \
              [(0.03, 0.05, ["१.", "विनायकव्रतम्"]), (0.03, 0.05, ["०१२३४५६७८९"[(n - 8) % 10]])]
        body = [(0.08, 0.11, ["॥", "श्रीरस्तु", "॥"]), (0.12, 0.15, BODY + ["||", "१", "||"]),
                (0.16, 0.19, ["ततो", "1", "पूजयेत्", "|"])]
        pages.append(page(n, top + body))
    # a garbled head, and a page number that does not match the offset
    pages.append(page(16, [(0.03, 0.05, ["८"]), (0.03, 0.05, ["त्रतरत्नाकरः"]), (0.12, 0.15, BODY)]))
    pages.append(page(17, [(0.03, 0.05, ["४२"]), (0.12, 0.15, BODY)]))
    return {"book": "t", "pages": pages}


def test_offset_and_layout():
    ocr = book()
    dec = {"items": {}}
    added, printed, off = auto.resolve(ocr, dec)
    assert off == 8 and printed[10] == 2 and 17 not in printed
    gone = {d["old"] for d in dec["items"].values() if d["new"] == ""}
    assert {"व्रतरत्नाकरः", "१. विनायकव्रतम्", "त्रतरत्नाकरः"} <= gone
    assert "॥ श्रीरस्तु ॥" not in gone            # in the body band: text, not a head
    assert "४२" not in gone                         # does not fit PDF page − 8
    assert added["layout: page number"] == 7


def test_punct_rules():
    ocr = book()
    dec = {"items": {}}
    auto.resolve(ocr, dec)
    p10 = {d["old"]: d["new"] for k, d in dec["items"].items() if k.startswith("p10.")}
    assert p10["||"] == "॥" and p10["|"] == "।" and p10["1"] == "।"
    text, _, problems = apply.clean_text(ocr, dec, markers=False)
    assert problems == []
    assert "सर्वकामफलप्रदम् ॥ १ ॥\nततो । पूजयेत् ।" in text
    assert "व्रतरत्नाकरः" not in text and "॥ श्रीरस्तु ॥" in text


def test_lone_one_and_latin_context_are_left():
    p = page(20, [(0.2, 0.23, ["अथ", "व्रतं"]), (0.24, 0.27, ["1"]), (0.28, 0.31, ["Vol", "1", "अथ"])])
    assert list(auto.punct_rules(p)) == []


def test_declined_auto_is_not_reapplied():
    ocr = book()
    dec = {"items": {}}
    auto.resolve(ocr, dec)
    key = next(k for k, d in dec["items"].items() if d["old"] == "||")
    del dec["items"][key]
    dec["auto_declined"] = [key]
    auto.resolve(ocr, dec)
    assert key not in dec["items"]


def test_auto_does_not_touch_editor_decisions():
    ocr = book()
    dec = {"items": {"p10.w6": {"words": ["p10.w6"], "old": "व्रतं", "new": "व्रतम्", "status": "fix"},
                     "p10.w9": {"words": ["p10.w9"], "old": "||", "status": "keep"}}}
    auto.resolve(ocr, dec)
    assert dec["items"]["p10.w9"]["status"] == "keep" and "by" not in dec["items"]["p10.w9"]


def test_verse_segmentation():
    ps = [[t, [f"w{i}"], " ", 1] for i, t in enumerate(
        "अथ कथा । शृणु पार्थ प्रवक्ष्यामि व्रतानामुत्तमं व्रतम् । यं कृत्वा सर्वपापेभ्यो मुच्यते नात्र संशयः ॥ १ ॥ इति".split())]
    units = proofbridge.segment(ps)
    kinds = [k for k, _ in units]
    assert "verse" in kinds
    verse = next(parts for k, parts in units if k == "verse")
    assert verse[0][0][0] == "शृणु" and verse[1][-1][0] == "॥"
    assert proofbridge.syllables("शृणु पार्थ प्रवक्ष्यामि व्रतानामुत्तमं व्रतम्") == 16


def test_pieces_apply_decisions_and_join_hyphens():
    ocr = {"pages": [page(1, [(0.2, 0.23, ["अथ", "विधि"]), (0.24, 0.27, ["वत्", "||"])])]}
    ocr["pages"][0]["words"][1]["brk"] = "-\n"
    dec = {"items": {"p1.w4": {"words": ["p1.w4"], "old": "||", "new": "॥", "status": "fix"}}}
    ps = proofbridge.pieces(ocr, dec)
    assert [p[0] for p in ps] == ["अथ", "विधिवत्", "॥"] and ps[1][1] == ["p1.w2", "p1.w3"]


PROOFREADER = Path(__file__).resolve().parents[1] / "proofreader"


@pytest.mark.skipif(not (PROOFREADER / "index").exists(), reason="no proofreader index yet (run proofreader/proof.py setup)")
def test_proofreader_bridge_maps_hits_to_words():
    ocr = {"book": "t", "pages": [page(1, [(0.2, 0.23, ["शृणु", "पार्थ", "प्रवक्ष्यामि", "व्रतानामुत्तमं", "व्रतम्", "।"]),
                                            (0.24, 0.27, ["यं", "कृत्वा", "सर्वपापेभ्यो", "मुच्यते", "नात्र", "संशयः", "॥"]),
                                            (0.28, 0.31, ["अरणये", "वसति", "।"])])]}
    res, _ = proofbridge.run(ocr, {"items": {}}, proofreader=str(PROOFREADER), log=lambda *a: None)
    assert res["settings"]["verses"] == 1 and res["settings"]["unmapped"] == 0
    hit = next(it for it in res["items"] if it["text"] == "अरणये")
    assert hit["words"] == ["p1.w14"] and "अरण्ये" in hit["suggest"]
