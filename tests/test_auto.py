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


def low_head_book(skip_from=30, bodies=BODY):
    """Heads at 8-11% of the page; two printed pages are missing before PDF page `skip_from`."""
    pages = []
    names = ["प्रथमस्तोत्रम्", "गङ्गाष्टकम्", "शीतलास्तवः", "भवानीभुजङ्गम्"]
    for n in range(15, 45):
        v = str(n - (10 if n < skip_from else 8)).translate(str.maketrans("0123456789", "०१२३४५६७८९"))
        pages.append(page(n, [(0.085, 0.11, [v]), (0.08, 0.108, ["[", names[n % 4] + "कखगघचछजझटठ"[n % 10] * 4]),
                              (0.13, 0.16, list(bodies)), (0.17, 0.2, ["ततो", "॥"])]))
    return {"book": "t", "pages": pages}


def test_low_heads_and_shifting_offset():
    ocr = low_head_book()
    assert 0.11 < auto.top_band(ocr["pages"]) < 0.13
    dec = {"items": {}}
    added, printed, _ = auto.resolve(ocr, dec)
    assert added["layout: page number"] == 30 and added["layout: running head"] == 30
    assert printed[29] == 19 and printed[30] == 22
    assert auto.offset_runs(printed) == [[15, 29, 10], [30, 44, 8]]
    text, _, problems = apply.clean_text(ocr, dec, markers=False)
    assert problems == [] and "[" not in text and text.count("प्रवक्ष्यामि") == 30


def test_misread_number_and_bracketed_verse_are_left():
    ocr = low_head_book()
    p20, p21 = ocr["pages"][5], ocr["pages"][6]
    p20["words"][0]["t"] = "१२"                     # fits neither offset near it (10)
    p21["words"][2]["t"] += "।"                     # a danda: verse, not a head
    dec = {"items": {}}
    _, printed, _ = auto.resolve(ocr, dec)
    assert 20 not in printed and "p20.w1" not in dec["items"] and "p21.w2" not in dec["items"]


def test_high_heads_keep_the_default_band():
    assert auto.top_band(book()["pages"]) == auto.TOP_BAND


def test_section_title_in_a_deep_band_is_left():
    ocr = low_head_book()
    for p in ocr["pages"][:4]:
        p["words"][1]["t"], p["words"][2]["t"] = "देवी", "स्तोत्राणि"
    ocr["pages"][3]["words"][2]["t"] = "स्तोत्राणि।"
    dec = {"items": {}}
    auto.resolve(ocr, dec)
    assert "p15.w2" in dec["items"] and "p18.w2" not in dec["items"]


def test_pieces_join_literal_hyphens():
    """Vision usually leaves the hyphen as the line's last character, with a plain line break."""
    ocr = {"pages": [page(1, [(0.2, 0.23, ["आश्रित्य", "नितरा-"]), (0.24, 0.27, ["मयोध्यायां", "राम", "-"]),
                              (0.28, 0.31, ["चन्द्रः", "॥", "-"]), (0.32, 0.35, ["सुर-"])]),
                     page(2, [(0.03, 0.05, ["२"]), (0.2, 0.23, ["चितम्", "इति-"]), (0.24, 0.27, ["॥"])])]}
    ocr["pages"][0]["words"][3]["brk"] = ""        # राम + a hyphen that is its own word
    dec = {"items": {"p2.w1": {"words": ["p2.w1"], "old": "२", "new": "", "status": "fix"}}}
    ps = proofbridge.pieces(ocr, dec)
    assert [p[0] for p in ps] == ["आश्रित्य", "नितरामयोध्यायां", "रामचन्द्रः", "॥", "-", "सुरचितम्", "इति-", "॥"]
    assert ps[1][1] == ["p1.w2", "p1.w3"] and ps[5][1] == ["p1.w9", "p2.w2"]


def test_rare_check_reads_broken_words_whole():
    from lipi import suspects

    lines = [(0.2, 0.23, ["नितरां"] * 6 + ["कखगघ"] * 2000), (0.3, 0.33, ["नितरा-"]), (0.34, 0.37, ["मयोध्यायां", "नितरीं"])]
    col = suspects.Collector()
    suspects.check_rare_repeat([page(1, lines)], col)
    assert [it["text"] for it in col.result()] == ["नितरीं"]


def wide_margin_book():
    """The print begins at 18% of the page; verse numbers stand alone on the last line of some pages."""
    dev = str.maketrans("0123456789", "०१२३४५६७८९")
    pages = []
    for n in range(1, 31):
        foot = [(0.94, 0.955, [str(n + 3).translate(dev)])] if n in (12, 18, 20) else []      # three agree by chance
        pages.append(page(n, [(0.18, 0.2, ["२२१", "एकविंशो" + "कखगघच"[n % 5] * 4 + "ऽध्यायः", "]", "पद्मपुराणम्", "।"]),
                              (0.185, 0.2, [str(n + 1686).translate(dev)]), (0.215, 0.24, [*BODY, "।"])] + foot))
    return {"book": "t", "pages": pages}


def test_heads_below_a_wide_margin():
    ocr = wide_margin_book()
    assert 0.2 < auto.top_band(ocr["pages"]) < 0.24
    dec = {"items": {}}
    added, printed, off = auto.resolve(ocr, dec)
    assert off == -1686 and len(printed) == 30 and added == {"layout: page number": 30, "layout: running head": 30}
    assert apply.clean_text(ocr, dec, markers=False)[0].count("१५\n") == 1      # the verse number stays


def test_a_few_numbers_agreeing_by_chance_are_no_page_numbers():
    ocr = wide_margin_book()
    ocr["pages"] += [page(n, [(0.2, 0.23, BODY)]) for n in range(31, 80)]
    for p in ocr["pages"][:30]:
        p["words"][5]["t"] = "क"                     # no printed page numbers in this one
    ocr["pages"][11]["n"], ocr["pages"][11]["words"][-1]["t"] = 75, "७८"     # too far apart to vouch for each other
    _, printed, _ = auto.resolve(ocr, {"items": {}})
    assert printed == {}


def test_known_page_number_clears_verse_numbers():
    from lipi import suspects

    ocr = wide_margin_book()
    col = suspects.Collector()
    suspects.check_layout(ocr["pages"], col)
    texts = [it["text"] for it in col.result()]
    assert "१५" not in texts and "१६९८" in texts
