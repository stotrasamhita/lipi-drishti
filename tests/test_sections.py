import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from lipi import sections, shared  # noqa: E402
from lipi.book import read_json, write_json  # noqa: E402
from test_auto import page  # noqa: E402
from test_shared import FakeSupabase, make_book  # noqa: E402

BODY = ["ततो", "रामः", "समागम्य", "वचनं", "॥"]


def book():
    def body(n):
        return [f"{w}{'कखगघङचछ'[n % 7]}" for w in BODY]
    return {"book": "t", "pages": [
        page(1, [(0.2, 0.23, ["४१०.", "आदित्यहृदयम्", "।"]), (0.3, 0.33, body(1)), (0.4, 0.43, ["१", "॥", "अथ", "वचः"])]),
        page(2, [(0.2, 0.23, body(2)), (0.3, 0.33, ["४१७.", "सूर्यकवचम्", "|"]), (0.4, 0.43, body(3))]),   # misread ४११
        page(3, [(0.2, 0.23, ["४१२.", "सूर्यस्तोत्रम्", "।"]), (0.3, 0.33, body(4))]),
        page(4, [(0.2, 0.23, ["४१३.", "सूर्याष्टकम्", "।"]), (0.3, 0.33, body(5))]),
    ]}


def test_draft_repairs_a_misread_number():
    doc = sections.draft(book())
    assert [(s["id"], s["title"], s["from"], s["to"]) for s in doc["sections"]] == [
        ("410", "आदित्यहृदयम्", "p1.w1", "p2.w5"), ("411", "सूर्यकवचम्", "p2.w6", "p2.w13"),
        ("412", "सूर्यस्तोत्रम्", "p3.w1", "p3.w8"), ("413", "सूर्याष्टकम्", "p4.w1", "p4.w8")]
    assert "417" in doc["sections"][1]["note"]


def test_draft_from_chapter_headings():
    end = ["विंशोऽध्यायः", "॥"]
    ocr = {"book": "t", "pages": [
        page(1, [(0.1, 0.12, ["२०", "विंशोऽध्यायः", "]", "पुराणम्", "।"]), (0.2, 0.23, ["नामैकोनविंशोऽध्यायः", "॥", "१९", "॥"]),
                 (0.3, 0.33, ["अथ", "विंशोऽध्यायः", "।"]), (0.4, 0.43, BODY), (0.5, 0.53, [*end, "२", "०", "॥", "(", "१", ")"]),
                 (0.6, 0.63, ["अथैकविंशोऽध्यायः", "।"]), (0.7, 0.73, BODY)]),
        page(2, [(0.2, 0.23, BODY), (0.3, 0.33, ["एकविंशोऽध्यायः", "॥", "७१", "॥"]),         # misread २१
                 (0.4, 0.43, ["res", "द्वाविंशोऽध्यायः", "।"]), (0.5, 0.53, BODY), (0.6, 0.63, ["द्वाविंशोऽध्यायः", "॥", "२२", "॥"]),
                 (0.7, 0.73, ["अथ", "त्रयोविंशोऽध्यायः"]), (0.8, 0.83, BODY),
                 (0.85, 0.87, ["इति", "पुराणे", "माहात्म्ये"]), (0.9, 0.92, ["त्रयोविंशोऽध्यायः", "॥"])]),   # a colophon, not a heading
    ]}
    doc = sections.draft(ocr)
    assert [(s["id"], s["title"], s["from"]) for s in doc["sections"]] == [
        ("20", "विंशोऽध्यायः", "p1.w10"), ("21", "एकविंशोऽध्यायः", "p1.w26"),
        ("22", "res द्वाविंशोऽध्यायः", "p2.w10"), ("23", "त्रयोविंशोऽध्यायः", "p2.w22")]
    assert doc["sections"][0]["to"] == "p1.w25" and doc["sections"][-1]["to"] == "p2.w33"
    assert "71" in doc["sections"][1]["note"] and "note" not in doc["sections"][2] and "note" in doc["sections"][3]


def test_repeated_pages():
    words = [f"शब्द{c}" for c in "कखगघङचछजझञटठडढणतथदधनपफबभम"]
    pages = [page(1, [(0.2, 0.23, words)]), page(2, [(0.2, 0.23, ["अन्य" + w for w in words])]), page(3, [(0.2, 0.23, words)])]
    assert sections.repeated_pages(pages) == [3]


def test_text_and_counts_of_one_section():
    ocr = book()
    doc = sections.draft(ocr)
    dec = {"items": {"p2.w5": {"words": ["p2.w5"], "old": "॥ग", "new": "॥", "status": "fix"},
                     "p2.w7": {"words": ["p2.w7"], "old": "सूर्यकवचम्", "status": "keep"}}}
    text, problems = sections.section_text(ocr, dec, doc, "411", markers=False)
    assert problems == [] and text.startswith("४१७. सूर्यकवचम् |\n") and "आदित्य" not in text and "४१२" not in text
    text, _ = sections.section_text(ocr, dec, doc, "410", markers=False)
    assert text.endswith("॥\n") and "सूर्यकवचम्" not in text
    flags = {"items": [{"words": [w]} for w in ("p1.w4", "p2.w5", "p2.w7", "p2.w9")]}
    n = sections.counts(ocr, doc, [flags, flags], dec)
    assert n["410"] == [2, 1] and n["411"] == [2, 1] and n[None] == [0, 0]
    doc["skip"] = [2]
    assert sections.counts(ocr, doc, [flags], dec)[None] == [3, 1]


def test_ranges_report_overlaps_and_bad_words():
    doc = {"sections": [{"id": "1", "from": "p1.w1", "to": "p2.w2"}, {"id": "2", "from": "p2.w1", "to": "p2.w5"},
                        {"id": "3", "from": "p3.w3", "to": "p3.w1"}, {"id": "4", "from": "p9.w1", "to": "p9.w2"}]}
    _, problems = sections.ranges(book(), doc)
    assert [p.split(":")[0] for p in problems] == ["2", "3", "4"]


EDITS = [{"key": "411", "doc": {"removed": True}, "deleted": False},
         {"key": "410", "doc": {"title": "आदित्यहृदयम्", "from": "p1.w1", "to": "p2.w13"}, "deleted": False},
         {"key": "0", "doc": {"title": "ध्यानम्", "from": "p4.w4", "to": "p4.w8"}, "deleted": False},
         {"key": "@skip", "doc": {"pages": [3]}, "deleted": False},
         {"key": "412", "doc": {}, "deleted": True}]


def test_edits_lie_over_the_draft():
    m = sections.merge(sections.draft(book()), EDITS, book())
    assert [s["id"] for s in m["sections"]] == ["410", "412", "413", "0"] and m["skip"] == [3]
    assert m["sections"][0]["to"] == "p2.w13"


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_js_merge_and_ranges_match_python():
    ocr = book()
    doc = sections.draft(ocr)
    js = f"""const C=require({json.dumps(str(ROOT / 'review/lipi-core.js'))}); 
      const L=require({json.dumps(str(ROOT / 'review/lipi-sections.js'))}), d=JSON.parse(require('fs').readFileSync(0)), idx=C.indexWords(d.ocr);
      const m=L.merge(d.doc,d.edits,idx), rows=L.diff(d.doc,m), back=L.merge(d.doc,Object.entries(rows).map(([key,doc])=>({{key,doc}})),idx);
      const R=L.resolve(m,idx); console.log(JSON.stringify({{m, same: JSON.stringify(back)===JSON.stringify(m), ranges:R.list.map(s=>[s.id,s.a,s.b]), in410:R.find([2,12]).id, skipped:R.find([3,1])}}))"""
    out = json.loads(subprocess.run(["node", "-e", js], input=json.dumps({"ocr": ocr, "doc": doc, "edits": EDITS}), capture_output=True, text=True, check=True).stdout)
    want = sections.merge(doc, EDITS, ocr)
    assert out["m"]["sections"] == want["sections"] and out["m"]["skip"] == want["skip"] and out["same"]
    assert {i: ((a[0], a[1]), (b[0], b[1])) for i, a, b in out["ranges"]} == sections.ranges(ocr, want)[0]
    assert out["in410"] == "410" and out["skipped"] is None


def test_shared_edits_stay_apart_from_decisions(tmp_path):
    bk, fake = make_book(tmp_path), FakeSupabase()
    c = shared.Client(url="https://x.supabase.co", key="service", session=fake)
    write_json(bk.sections_path, {"schema": sections.SECTIONS_SCHEMA, "book": "demo", "skip": [], "sections": [
        {"id": "1", "title": "अ", "from": "p1.w1", "to": "p1.w4"}, {"id": "2", "title": "आ", "from": "p1.w5", "to": "p2.w2"}]})
    shared.publish(bk, c, images=False, log=lambda *a: None)
    assert "demo/sections.json" in fake.files and ("demo~sections",) in fake.tables["books"]
    fake.tables["decisions"][("demo~sections", "2")] = {"book": "demo~sections", "key": "2", "deleted": False, "updated_by": "meera", "doc": {"removed": True}}
    shared.publish(bk, c, images=False, log=lambda *a: None)      # the draft again: the edit stands
    shared.pull(bk, c, log=lambda *a: None)
    assert [s["id"] for s in read_json(bk.sections_path)["sections"]] == ["1"]
    assert "2" not in read_json(bk.decisions_path)["items"]
