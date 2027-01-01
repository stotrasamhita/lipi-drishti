"""A StotraSamhita text as a book: TeX -> blocks and notes -> an edit back into the same TeX line."""
import json

from lipi.book import read_json
from lipi.texbook import apply, build

TEX = r"""% set-up
{\centerline{आदितः}}

\chapt{काण्डम्}

\sect{प्रथमः सर्गः}

\uvacha{सूत उवाच}
\twolineshloka
{रामो राजमणिः सदा विजयते}
{तस्मै नमः} %1-1

\gadyam{ॐ नमो भगवते} %1-2

\twolineshloka*
{गुणानां गुणिनां च}
{सङ्ग व्युदस्य} %१-३

\iti{रामवर्णनं}{नाम प्रथमः}{१}
"""


def make(tmp_path, rows="1-3\tslip\tसङ्ग व्युदस्य\tसङ्गं व्युदस्य\twhy\n9-9\tslip\tx\ty\tno such verse\n"):
    repo, book = tmp_path / "repo", tmp_path / "book"
    (repo / "TeX").mkdir(parents=True)
    book.mkdir()
    (repo / "TeX/a.tex").write_text(TEX, encoding="utf-8")
    (book / "source.json").write_text(json.dumps({"repo": "r", "volumes": [{"name": "v", "sections": [{"title": "s", "files": ["TeX/*.tex"]}]}]}))
    (book / "manifest.json").write_text(json.dumps({"id": "x", "kind": "spelling"}))
    (book / "notes.tsv").write_text("verse\tkind\told\tnew\twhy\n" + rows, encoding="utf-8")
    return repo, book


def decide(book, **items):
    (book / "decisions.json").write_text(json.dumps({"items": {k.replace("_", "."): v for k, v in items.items()}}), encoding="utf-8")


def test_build(tmp_path):
    repo, book = make(tmp_path)
    chs, flags, lost = build(book, repo)
    assert [c["title"] for c in chs] == ["प्रथमः सर्गः"]
    c = read_json(book / "text/1.json.gz")["chapters"][0]
    assert c["id"] == "1.01.001" and c["labels"] == ["", "1-1", "1-2", "1-3", ""]
    assert c["blocks"][1] == "```verse sa\nरामो राजमणिः सदा विजयते\nतस्मै नमः\n```"
    assert c["blocks"][2] == "ॐ नमो भगवते"
    assert (flags[0]["verse"], flags[0]["in"]) == ("1-3", "प्रथमः सर्गः")
    assert [f["key"] for f in flags] == ["1.01.001.b4"] and lost == ["9-9 x"]
    assert read_json(book / "flags/index.json")["volumes"] == [{"vol": 1, "flags": 1}]


def test_round_rows_find_their_line_after_it_moved(tmp_path):
    repo, book = make(tmp_path, "")
    row = dict(round="G1", id=1, category="word", section="5. Word check", file="TeX/a.tex", line=2, current="विजयते",
               proposed="विजयते", context="{रामो राजमणिः सदा विजयते}", note="flag")
    joined = dict(row, id=2, line=19, current="रामवर्णनंनाम", proposed="रामवर्णनं", context=r"\iti{रामवर्णनं}{नाम प्रथमः}{१}")
    gone = dict(row, id=3, current="रावणः", context="{रावणः}")
    (book / "rounds").mkdir()
    (book / "rounds/G1.json").write_text(json.dumps({"rows": [row, joined, gone]}), encoding="utf-8")
    _, flags, lost = build(book, repo)
    assert [(f["key"], f["old"], f["new"]) for f in flags] == [("1.01.001.b2", "विजयते", None), ("1.01.001.b5", "रामवर्णनं}{नाम", None)]
    assert len(lost) == 1 and lost[0].startswith("G1-3")


def test_apply(tmp_path):
    repo, book = make(tmp_path)
    old = "```verse sa\nगुणानां गुणिनां च\nसङ्ग व्युदस्य\n```"
    fix = dict(kind="text", status="fix", old=old, new=old.replace("सङ्ग ", "सङ्गं "))
    stale = dict(kind="text", status="fix", old="ॐ नमः", new="ॐ नमो")
    title = dict(kind="text", status="fix", old="प्रथमः सर्गः", new="प्रथमः सर्गः — रामः")
    decide(book, **{"1_01_001_b4": fix, "1_01_001_b3": stale, "1_01_001_t": title, "1_01_001_b2": dict(fix, status="doubt"),
                    "1_01_001_b4_xabc": dict(kind="flag", status="used")})
    done, by_hand = apply(book, repo, log=lambda *_: None)
    assert done == 2 and [k for k, *_ in by_hand] == ["1.01.001.b3"]
    assert (repo / "TeX/a.tex").read_text(encoding="utf-8") == TEX                  # nothing without --write
    apply(book, repo, write=True, log=lambda *_: None)
    want = TEX.replace("{सङ्ग व्युदस्य}", "{सङ्गं व्युदस्य}").replace(r"\sect{प्रथमः सर्गः}", r"\sect{प्रथमः सर्गः — रामः}")
    assert (repo / "TeX/a.tex").read_text(encoding="utf-8") == want
    assert apply(book, repo, write=True, log=lambda *_: None)[0] == 0               # a second run finds them done
