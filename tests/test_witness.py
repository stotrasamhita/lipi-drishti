import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from lipi import witness  # noqa: E402
from test_auto import page  # noqa: E402


def letters(t):
    return "".join(c for c, _, _ in witness.fold(t))


def test_fold_ignores_spelling_conventions():
    assert letters("पुण्डरीकोऽपि शङ्करम् ।") == letters("पुंडरीकोपि शंकरं १।")
    assert letters("उपार्ज्जितं") == letters("उपार्जितं") and letters("जन्म") != letters("जंम")


def test_lookalikes():
    for a, b in (("सिद्धाश्व", "सिद्धाश्च"), ("मत्रो", "मन्त्रो"), ("वभौ", "बभौ"), ("देवयुतिः", "देवद्युतिः"), ("कचित्", "क्वचित्")):
        assert witness.lookalike(a, b), (a, b)
    for a, b in (("वर्णितो", "वर्ण्यते"), ("हृदये", "हृदि"), ("राम", "राम")):
        assert not witness.lookalike(a, b), (a, b)


LINES = ["ततो रामः समागम्य वचनं चेदमब्रवीत्", "सिद्धाश्व मुनयः सर्वे तत्र गच्छन्ति पर्वते",
         "नारायणं नमस्कृत्य वर्णितो विस्तरेण ह", "शृण्वन्तु मुनयः सर्वे पुण्डरीकस्य भाषितम्"]
OTHER = ("ततो रामः समागम्य वचनं चेदमब्रवीत् १। सिद्धाश्च मुनयः सर्वे तत्र गच्छंति पर्वते २। "
         "नारायणं नमस्कृत्य वर्ण्यते विस्तरेण ह ३। शृण्वंतु मुनयः सर्वे पुंडरीकस्य भाषितं ४।")


def run(**k):
    ocr = {"book": "t", "pages": [page(1, [(0.2 + i / 20, 0.23 + i / 20, t.split()) for i, t in enumerate(LINES)])]}
    return ocr, *witness.run(ocr, {"items": {}}, OTHER, "W", **k)


def test_agreement_misreading_and_variant():
    ocr, doc, agree = run()
    words = {w["t"]: w["id"] for w in ocr["pages"][0]["words"]}
    assert [(it["text"], it["suggest"], it["kinds"]) for it in doc["items"]] == [("सिद्धाश्व", ["सिद्धाश्च"], ["witness"])]
    assert {words["पुण्डरीकस्य"], words["भाषितम्"], words["गच्छन्ति"]} <= agree and words["वर्णितो"] not in agree
    _, doc, _ = run(flagged=[words["वर्णितो"]])              # flagged already: the variant is shown there
    assert [it["kinds"] for it in doc["items"]] == [["witness"], ["witness-variant"]]


def test_settle_drops_doubt_only():
    _, _, agree = run()
    w = sorted(agree)[0]
    doc = {"items": [{"words": [w], "kinds": ["conf"]}, {"words": [w], "kinds": ["conf", "script"]}, {"words": ["p9.w9"], "kinds": ["conf"]}]}
    assert witness.settle(doc, agree) == 1 and len(doc["items"]) == 2
