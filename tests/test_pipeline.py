import io
import json
import shutil
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from fixtures import page_response, sample_book_responses  # noqa: E402
from lipi import apply, normalize, suspects, vision  # noqa: E402
from lipi.book import Book, read_json, write_json  # noqa: E402
from lipi.cli import main  # noqa: E402


@pytest.fixture
def gcs_dir(tmp_path):
    """Old-style GCS output: one JSON per page, as retrieve_and_process_OCR.sh renamed them."""
    d = tmp_path / "json"
    d.mkdir()
    for n, r in sample_book_responses().items():
        (d / f"{n:04d}.json").write_text(json.dumps({"inputConfig": {}, "responses": [r]}, ensure_ascii=False))
    return d


@pytest.fixture
def book(tmp_path, gcs_dir):
    main(["import", str(gcs_dir), "--out", str(tmp_path / "bk"), "--id", "sample"])
    return Book(tmp_path / "bk")


def test_normalise_reproduces_vision_text():
    for n, r in sample_book_responses().items():
        p = normalize.normalise_page(n, r)
        assert normalize.words_text(p) == r["fullTextAnnotation"]["text"]
        assert [w["id"] for w in p["words"]] == [f"p{n}.w{k}" for k in range(1, len(p["words"]) + 1)]
        for w in p["words"]:
            x0, y0, x1, y1 = w["box"]
            assert 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1


def test_pixel_vertices_and_missing_zeros():
    r = page_response(1, [[["क"]]])
    vp = r["fullTextAnnotation"]["pages"][0]
    vp["width"], vp["height"] = 1000, 2000
    w = vp["blocks"][0]["paragraphs"][0]["words"][0]
    w["boundingBox"] = {"vertices": [{"y": 200}, {"x": 500, "y": 200}, {"x": 500, "y": 400}, {"y": 400}]}
    p = normalize.normalise_page(1, r)
    assert p["words"][0]["box"] == [0.0, 0.1, 0.5, 0.2]


def test_lines(book):
    ocr = read_json(book.ocr_path)
    p1 = ocr["pages"][0]
    assert [l["w"] for l in p1["lines"]] == [[0, 2], [3, 6], [7, 11]]
    assert p1["words"][6]["brk"] == "-\n"


def test_import_is_frozen_and_verifies(book):
    assert book.frozen and book.verify() == []
    p = book.raw_page_path(2)
    data = p.read_bytes()
    p.write_bytes(data + b"x")
    assert any("changed" in x for x in book.verify())


def test_ocr_txt_matches_legacy_script(book, gcs_dir):
    legacy = subprocess.run(
        [sys.executable, str(ROOT / "tests/legacy/concat_OCR_json_output.py")] + sorted(x.name for x in gcs_dir.iterdir()),
        cwd=gcs_dir, capture_output=True, text=True, check=True,
    ).stdout
    assert book.ocr_txt_path.read_text(encoding="utf-8") == legacy


def _by_text(s):
    return {it["text"]: it for it in s["items"]}


def test_suspects(book):
    s = read_json(book.suspects_path)
    t = _by_text(s)
    assert t["सानं"]["suggest"] == ["स्नानं"]
    assert set(t["ब्राझे"]["kinds"]) == {"conf", "confusion"} and t["ब्राझे"]["suggest"] == ["ब्राह्मे"]
    assert "conf" in t["गृहामि"]["kinds"] and t["गृहामि"]["suggest"] == ["गृह्णामि"]
    assert "script" in t["काeर्य"]["kinds"]
    assert t["विधि-\nवत्"]["suggest"] == ["विधिवत्"] and t["विधि-\nवत्"]["words"] == ["p1.w7", "p1.w8"]
    heads = [it for it in s["items"] if it["text"] == "॥ स्मृतिकौस्तुभः ॥"]
    assert {it["page"] for it in heads} == {2, 3, 4} and all(it["suggest"] == [""] for it in heads)
    assert t["१२"]["kinds"] == ["layout"]
    assert t["||"]["kinds"] == ["punct"] and t["||"]["suggest"] == ["॥"]
    assert t["विनायकत्रतं"]["suggest"] == ["विनायकव्रतं"] and "तत्रतत्र" not in t
    assert "श्रीगणेशाय" not in t and "पूजयेत्" not in t


def test_ascii_rules_only_on_devanagari_pages():
    r = page_response(1, [[["I", "am", "here", "I"]]])
    s = suspects.find({"pages": [normalize.normalise_page(1, r)]})
    assert not [it for it in s["items"] if "confusion" in it["kinds"]]


def _dec(items):
    return {"schema": "lipi-drishti/decisions@1", "items": {i["words"][0]: i for i in items}}


def test_apply(book):
    ocr = read_json(book.ocr_path)
    d = _dec([
        {"words": ["p1.w5"], "old": "सानं", "new": "स्नानं", "status": "fix"},
        {"words": ["p1.w7", "p1.w8"], "old": "विधि-\nवत्", "new": "विधिवत्", "status": "fix"},
        {"words": ["p2.w5"], "old": "ब्राझे", "status": "doubt"},
        {"words": ["p2.w8"], "old": "गृहामि", "status": "keep"},
        {"words": ["p2.w9"], "old": "काeर्य", "new": "कार्यं", "status": "doubt"},
        {"words": ["p3.w1", "p3.w2", "p3.w3"], "old": "॥ स्मृतिकौस्तुभः ॥", "new": "", "status": "fix"},
    ])
    text, valid, problems = apply.clean_text(ocr, d, markers=False)
    assert problems == []
    pages = text  # plain
    assert "अथ स्नानं कृत्वा विधिवत् पूजयेत् || १ ॥\n" in pages
    assert "ततो ब्राझे [?] मुहूर्ते तु\n" in pages
    assert "स्मृतिकौस्तुभः ॥\nएवं" not in pages and "॥ स्मृतिकौस्तुभः ॥\nततो" in pages
    assert "\nएवं विनायकत्रतं तत्रतत्र कुर्यात् ।\n" in text
    tsv = apply.corrections_tsv(ocr, valid)
    assert "कार्यं [?] च" in pages
    assert tsv.count("\n") == 6  # header + 5 (keep not listed)


def test_apply_rejects_stale_and_overlap(book):
    ocr = read_json(book.ocr_path)
    d = _dec([
        {"words": ["p1.w5"], "old": "स्नानं", "new": "x", "status": "fix"},
        {"words": ["p1.w7", "p1.w8"], "old": "विधि-\nवत्", "new": "विधिवत्", "status": "fix"},
        {"words": ["p1.w8"], "old": "वत्", "new": "y", "status": "fix"},
        {"words": ["p1.w9", "p1.w11"], "old": "", "new": "y", "status": "fix"},
    ])
    _, valid, problems = apply.clean_text(ocr, d)
    msgs = dict(problems)
    assert "stale" in msgs["p1.w5"] and "overlaps" in msgs["p1.w8"] and "consecutive" in msgs["p1.w9"]
    assert list(valid) == ["p1.w7"]


def test_cli_apply_writes_files(book, capsys):
    write_json(book.decisions_path, _dec([{"words": ["p1.w5"], "old": "सानं", "new": "स्नानं", "status": "fix"}]))
    main(["apply", str(book.root)])
    clean = (book.root / "clean.txt").read_text(encoding="utf-8")
    raw = book.ocr_txt_path.read_text(encoding="utf-8")
    assert clean == raw.replace("सानं", "स्नानं")


# ---------------------------------------------------------------- engine with a fake API

class FakeResp:
    def __init__(self, obj, code=200):
        self.status_code, self._obj, self.text = code, obj, json.dumps(obj)

    def json(self):
        return self._obj


class FakeSession:
    calls = []
    fail_page = None
    bad_image_pages = ()

    def post(self, url, json=None, timeout=None):
        from pypdf import PdfReader
        import base64

        req = json["requests"][0]
        FakeSession.calls.append(url.rsplit("/", 1)[1])
        if "image" in req:  # images:annotate; the fake rasteriser writes the page number
            n = int(base64.b64decode(req["image"]["content"]).decode())
            return FakeResp({"responses": [page_response(n, [[[f"पृष्ठ{n}", "चित्रम्"]]])]})
        data = base64.b64decode(req["inputConfig"]["content"])
        pdf = PdfReader(io.BytesIO(data))
        out = []
        for rel in req["pages"]:
            # the page's text tells us which absolute page this is
            label = pdf.pages[rel - 1].mediabox.width
            n = int(label) - 100
            if n == FakeSession.fail_page:
                out.append({"error": {"code": 13, "message": "internal"}, "context": {"pageNumber": rel}})
            elif n in FakeSession.bad_image_pages:
                out.append({"error": {"code": 3, "message": "Bad image data."}, "context": {"pageNumber": rel}})
            else:
                r = page_response(n, [[[f"पृष्ठ{n}", "पाठः"]]])
                r["context"]["pageNumber"] = rel
                out.append(r)
        return FakeResp({"responses": [{"responses": out, "totalPages": len(pdf.pages)}]})


def _pdf(path, n):
    from pypdf import PdfWriter

    w = PdfWriter()
    for k in range(1, n + 1):
        w.add_blank_page(width=100 + k, height=200)  # width encodes the page number
    with open(path, "wb") as f:
        w.write(f)


def test_engine_chunks_resumes_and_retries(tmp_path, monkeypatch):
    pdf = tmp_path / "b.pdf"
    _pdf(pdf, 12)
    real = vision.Client
    monkeypatch.setattr(vision, "Client", lambda project=None: real(session_factory=FakeSession))
    FakeSession.calls, FakeSession.fail_page = [], 7
    main(["ocr", str(pdf), "--out", str(tmp_path / "bk"), "--workers", "2"])
    bk = Book(tmp_path / "bk")
    assert FakeSession.calls == ["files:annotate"] * 3  # 5 + 5 + 2
    assert not bk.frozen  # page 7 failed
    ocr = read_json(bk.ocr_path)
    assert [p["words"][0]["t"] for p in ocr["pages"] if p["words"]] == [f"पृष्ठ{n}" for n in range(1, 13) if n != 7]
    FakeSession.calls, FakeSession.fail_page = [], None
    main(["ocr", str(pdf), "--out", str(tmp_path / "bk")])
    assert FakeSession.calls == ["files:annotate"]  # only page 7 again
    assert bk.frozen and bk.verify() == []
    assert len(read_json(bk.ocr_path)["pages"]) == 12
    with pytest.raises(SystemExit):
        main(["ocr", str(pdf), "--out", str(tmp_path / "bk")])  # frozen


def test_bad_image_data_falls_back_to_images(tmp_path, monkeypatch):
    pdf = tmp_path / "b.pdf"
    _pdf(pdf, 12)
    real = vision.Client
    monkeypatch.setattr(vision, "Client", lambda project=None: real(session_factory=FakeSession))
    monkeypatch.setattr(vision, "rasterise", lambda path, n, **k: (str(n).encode(), "300dpi"))
    FakeSession.calls, FakeSession.fail_page, FakeSession.bad_image_pages = [], None, range(1, 13)
    try:
        main(["ocr", str(pdf), "--out", str(tmp_path / "bk"), "--workers", "1"])
    finally:
        FakeSession.bad_image_pages = ()
    bk = Book(tmp_path / "bk")
    assert bk.frozen and bk.verify() == []
    # the first chunk finds out; every later page goes straight to images
    assert FakeSession.calls == ["files:annotate"] + ["images:annotate"] * 12
    ocr = read_json(bk.ocr_path)
    assert [p["words"][0]["t"] for p in ocr["pages"]] == [f"पृष्ठ{n}" for n in range(1, 13)]
    assert read_json(bk.manifest_path)["pages"]["3"]["via"] == "image:300dpi"


def test_chunk_size_limit(tmp_path):
    pdf = tmp_path / "b.pdf"
    _pdf(pdf, 6)
    chunks = list(vision.plan_chunks(pdf, [1, 2, 3, 5, 6], max_bytes=10**9))
    assert [c[0] for c in chunks] == [[1, 2, 3], [5, 6]]
    one = len(vision._subset_bytes(__import__("pypdf").PdfReader(str(pdf)), [1]))
    chunks = list(vision.plan_chunks(pdf, [1, 2, 3, 4], max_bytes=one + 300))
    assert all(len(c[0]) <= 2 for c in chunks) and sum(len(c[0]) for c in chunks) == 4


# ---------------------------------------------------------------- browser core and server

@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_js_core_matches_python(book, tmp_path):
    ocr = read_json(book.ocr_path)
    d = _dec([
        {"words": ["p1.w5"], "old": "सानं", "new": "स्नानं", "status": "fix"},
        {"words": ["p1.w7", "p1.w8"], "old": "विधि-\nवत्", "new": "विधिवत्", "status": "fix"},
        {"words": ["p2.w5"], "old": "ब्राझे", "status": "doubt"},
        {"words": ["p2.w9"], "old": "काeर्य", "new": "कार्यं", "status": "doubt"},
        {"words": ["p3.w1", "p3.w2", "p3.w3"], "old": "॥ स्मृतिकौस्तुभः ॥", "new": "", "status": "fix"},
        {"words": ["p4.w2"], "old": "WRONG", "new": "z", "status": "fix"},
    ])
    (tmp_path / "ocr.json").write_text(json.dumps(ocr, ensure_ascii=False))
    (tmp_path / "d.json").write_text(json.dumps(d, ensure_ascii=False))
    js = f"""
      const core = require({json.dumps(str(ROOT / 'review/lipi-core.js'))});
      const fs = require('fs');
      const ocr = JSON.parse(fs.readFileSync({json.dumps(str(tmp_path / 'ocr.json'))}, 'utf8'));
      const d = JSON.parse(fs.readFileSync({json.dumps(str(tmp_path / 'd.json'))}, 'utf8'));
      const r = core.cleanText(ocr, d, {{markers: true}});
      process.stdout.write(JSON.stringify({{text: r.text, problems: r.problems.map(p => p[0])}}));
    """
    out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    text, _, problems = apply.clean_text(ocr, d, markers=True)
    assert out["text"] == text
    assert out["problems"] == [p[0] for p in problems] == ["p4.w2"]


def test_server(book):
    from http.server import ThreadingHTTPServer
    from lipi.server import make_handler

    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(book))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        info = json.load(urllib.request.urlopen(base + "/api/book"))
        assert info["files"]["ocr.json.gz"] == "/book/ocr.json.gz"
        assert urllib.request.urlopen(base + "/").read().startswith(b"<!doctype html>")
        doc = _dec([{"words": ["p1.w5"], "old": "सानं", "new": "स्नानं", "status": "fix"}])
        req = urllib.request.Request(base + "/api/decisions", data=json.dumps(doc).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        assert json.load(urllib.request.urlopen(req))["saved"] == 1
        assert read_json(book.decisions_path)["items"]["p1.w5"]["new"] == "स्नानं"
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(base + "/book/../../etc/passwd")
    finally:
        srv.shutdown()


@pytest.mark.skipif(not shutil.which("pdfimages") or not shutil.which("pdftocairo"), reason="poppler not installed")
def test_rasterise_keeps_the_scans_own_resolution(tmp_path):
    PIL = pytest.importorskip("PIL.Image")
    img2pdf = pytest.importorskip("img2pdf")
    im = PIL.new("1", (1781, 2713), 1)  # a 1-bit scan stored as 1 pixel = 1 point
    for x in range(100, 1600):
        im.putpixel((x, 500), 0)
    tif, pdf = tmp_path / "s.tif", tmp_path / "s.pdf"
    im.save(tif, compression="group4", dpi=(72, 72))
    pdf.write_bytes(img2pdf.convert(str(tif)))
    assert vision.page_scan(pdf, 1) == (72.0, 1, "gray")
    data, how = vision.rasterise(pdf, 1)
    assert how == "72dpi-png" and data[:8] == b"\x89PNG\r\n\x1a\n"
    out = PIL.open(io.BytesIO(data))
    assert out.size == (1781, 2713)
