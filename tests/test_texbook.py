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
    chs, flags, lost, _ = build(book, repo)
    assert [c["title"] for c in chs] == ["प्रथमः सर्गः"]
    c = read_json(book / "text/1.json.gz")["chapters"][0]
    assert c["id"] == "1.01.001" and c["labels"] == ["", "1-1", "1-2", "1-3", ""]
    assert c["blocks"][1] == "```verse sa\nरामो राजमणिः सदा विजयते\nतस्मै नमः\n```"
    assert c["blocks"][2] == "ॐ नमो भगवते"
    assert (flags[0]["verse"], flags[0]["in"]) == ("1-3", "प्रथमः सर्गः")
    assert [f["key"] for f in flags] == ["1.01.001.b4"] and lost == ["notes.tsv: 9-9 x"]
    assert read_json(book / "flags/index.json")["volumes"] == [{"vol": 1, "flags": 1}]


def test_round_rows_find_their_line_after_it_moved(tmp_path):
    repo, book = make(tmp_path, "")
    row = dict(round="G1", id=1, category="word", section="5. Word check", file="TeX/a.tex", line=2, current="विजयते",
               proposed="विजयते", context="{रामो राजमणिः सदा विजयते}", note="flag")
    joined = dict(row, id=2, line=19, current="रामवर्णनंनाम", proposed="रामवर्णनं", context=r"\iti{रामवर्णनं}{नाम प्रथमः}{१}")
    gone = dict(row, id=3, current="रावणः", context="{रावणः}")
    (book / "rounds").mkdir()
    (book / "rounds/G1.json").write_text(json.dumps({"rows": [row, joined, gone]}), encoding="utf-8")
    _, flags, lost, _ = build(book, repo)
    assert [(f["key"], f["old"], f["new"]) for f in flags] == [("1.01.001.b2", "विजयते", None), ("1.01.001.b5", "रामवर्णनं}{नाम", None)]
    assert len(lost) == 1 and lost[0].startswith("G1-3")
    assert flags[0]["lists"] == ["G1-1"] and read_json(book / "flags/index.json")["lists"][-1] == {"id": "G1-1", "title": "Word check", "about": ""}


def test_apply(tmp_path):
    repo, book = make(tmp_path)
    old = "```verse sa\nगुणानां गुणिनां च\nसङ्ग व्युदस्य\n```"
    fix = dict(kind="text", status="fix", old=old, new=old.replace("सङ्ग ", "सङ्गं "))
    stale = dict(kind="text", status="fix", old="ॐ नमः", new="ॐ नमो")
    title = dict(kind="text", status="fix", old="प्रथमः सर्गः", new="प्रथमः सर्गः — रामः")
    decide(book, **{"1_01_001_b4": fix, "1_01_001_b3": stale, "1_01_001_t": title, "1_01_001_b2": dict(fix, status="doubt", note="join with\nthe next", at="T"),
                    "1_01_001_b4_xabc": dict(kind="flag", status="used")})
    said = []
    done, by_hand = apply(book, repo, log=said.append)
    assert done == 2 and [k for k, *_ in by_hand] == ["1.01.001.b2", "1.01.001.b3"]     # a flag is work for somebody
    assert "BY HAND 1.01.001.b2: flagged: join with / the next" in said
    assert (repo / "TeX/a.tex").read_text(encoding="utf-8") == TEX                  # nothing without --write
    apply(book, repo, write=True, log=lambda *_: None)
    want = TEX.replace("{सङ्ग व्युदस्य}", "{सङ्गं व्युदस्य}").replace(r"\sect{प्रथमः सर्गः}", r"\sect{प्रथमः सर्गः — रामः}")
    assert (repo / "TeX/a.tex").read_text(encoding="utf-8") == want
    assert apply(book, repo, write=True, log=lambda *_: None)[0] == 0               # a second run finds them done
    (book / "applied.json").write_text('{"1.01.001.b2": "T"}')
    assert [k for k, *_ in apply(book, repo, log=lambda *_: None)[1]] == ["1.01.001.b3"]   # the flag was seen to
    build(book, repo)
    assert read_json(book / "applied.json")["1.01.001.b2"] == "T"


VEDA = ("\\chapt{काण्डम् १}\r\n\\sect{प्रथमः प्रश्नः}\\setcounter{anuvakam}{0}\r\n\r\n%1.1.1.1\r\nइ॒षे त्वो॒र्जे त्वा॑ श्रेष्ठ॑\\-तमाय~(1)\\ip\r\n\r\n"
        "{\\anuvakamend[{इ॒षे त्रिच॑त्वारिꣳशत्}]}%॥1॥\r\n\r\n%1.1.2.1\r\nय॒ज्ञस्य॑ घो॒षद॑सि~(2)\\ip\r\n{\\anuvakamend[{य॒ज्ञस्य॑}]}\r\n"
        "\\sect{द्वितीयः प्रश्नः}\r\n%1.2.1.1\r\nआप॑ उन्दन्तु॥१॥\\ip\\anuvakamend[आपः॑]\r\n")


def veda(tmp_path, rows):
    repo, book = make(tmp_path, rows)
    (repo / "R0.tex").write_bytes(VEDA.encode())
    (book / "source.json").write_text(json.dumps({"repo": "r", "form": "veda", "volumes": [{"name": "१", "sections": [
        {"title": "प्रथमः", "files": ["R0.tex"], "sect": 1}, {"title": "द्वितीयः", "files": ["R0.tex"], "sect": 2}]}]}))
    return repo, book


def test_veda(tmp_path):
    repo, book = veda(tmp_path, "1.1.1.1\tsvara\tश्रेष्ठ॑तमाय\tश्रेष्ठ॑तमाय॒\twhy\n")
    chs, flags, lost, _ = build(book, repo)
    assert [(c["id"], c["title"]) for c in chs] == [("1.01.001", "अनुवाकः १"), ("1.01.002", "अनुवाकः २"), ("1.02.001", "द्वितीयः प्रश्नः")]
    assert [b["text"] for b in chs[0]["blocks"]] == ["इ॒षे त्वो॒र्जे त्वा॑ श्रेष्ठ॑\\-तमाय", "इ॒षे त्रिच॑त्वारिꣳशत्"] and not lost
    assert flags[0]["old"] == "श्रेष्ठ॑\\-तमाय" and flags[0]["verse"] == "1-1-1-1"
    old = chs[1]["blocks"][0]["text"]
    decide(book, **{"1_01_002_b1": dict(kind="text", status="fix", old=old, new=old + "॒")})
    assert apply(book, repo, write=True, log=lambda *_: None)[0] == 1
    assert (repo / "R0.tex").read_bytes() == VEDA.replace("घो॒षद॑सि", "घो॒षद॑सि॒").encode()       # nothing else, the \r\n included


def test_a_question_is_asked_once(tmp_path):
    repo, book = make(tmp_path)
    (book / "notes").mkdir()
    (book / "notes/meter.tsv").write_text("#title: Metre\n#about: does not scan\nverse\tkind\told\tnew\twhy\nTeX/a.tex\tmeter\tसङ्ग व्युदस्य\tसङ्गं व्युदस्य\ta second chat\n"
                                          "1-1\tslip\tनमो\tनमः\talready so\n1-1\tword\tरामो\t\tis it?\n", encoding="utf-8")
    _, flags, lost, done = build(book, repo)
    assert [f["why"] for f in flags] == ["is it?", "why · a second chat"] and done == 1 and len(lost) == 1
    assert [f["lists"] for f in flags] == [["meter"], ["notes", "meter"]]
    assert read_json(book / "flags/index.json")["lists"][1] == {"id": "meter", "title": "Metre", "about": "does not scan"}
    keep = flags[0]
    decide(book, **{f"{keep['key']}.x{keep['id']}": dict(kind="flag", status="ok", who="k", at="2027-01-02T00:00:00Z")})
    (book / "notes/again.tsv").write_text("verse\tkind\told\tnew\twhy\n1-1\tslip\tरामो\tरामः\ta third chat\n", encoding="utf-8")
    build(book, repo)
    _, flags, _, done = build(book, repo)
    assert [f["why"] for f in flags] == ["is it?", "why · a second chat"] and done == 2
    assert "रामो\t\tkept\tk\t2027-01-02\tmeter\tis it?" in (book / "answers.tsv").read_text(encoding="utf-8")


def test_an_edit_finds_its_verse_after_others_were_added(tmp_path):
    repo, book = make(tmp_path)
    build(book, repo)
    (repo / "TeX/a.tex").write_text(TEX.replace(r"\gadyam", "\\gadyam{नूतनम्}\n\n\\gadyam"), encoding="utf-8")
    (repo / "TeX/0.tex").write_text("\\sect{पूर्वम्}\n\nनूतनः पाठः\n", encoding="utf-8")
    old = "```verse sa\nगुणानां गुणिनां च\nसङ्ग व्युदस्य\n```"
    fix = dict(kind="text", status="fix", old=old, new=old.replace("सङ्ग ", "सङ्गं "), at="2027-01-02T00:00:00Z", who="Editor")
    tex = dict(fix, old="ॐ नमो भगवते", new=r"ॐ \textbf{नमो} भगवते")
    decide(book, **{"1_01_001_b4": fix, "1_01_001_b3": tex})
    assert apply(book, repo, write=True, log=lambda *_: None, by=["someone"])[0] == 0        # another reviewer's: waits
    done, by_hand = apply(book, repo, write=True, log=lambda *_: None, by=["editor"])
    assert done == 1 and [k for k, *_ in by_hand] == ["1.01.001.b3"]
    assert "{सङ्गं व्युदस्य}" in (repo / "TeX/a.tex").read_text(encoding="utf-8")
    chs, *_ = build(book, repo)
    assert [(c["title"], c["id"]) for c in chs] == [("पूर्वम्", "1.01.002"), ("प्रथमः सर्गः", "1.01.001")]      # the old chapter keeps its number
    assert read_json(book / "applied.json") == {"1.01.001.b4": fix["at"]}


def test_names_and_files_made_by_a_script(tmp_path):
    repo, book = make(tmp_path, "TeX/n.tex\tslip\tविकृत्ये\tविकृत्यै\twhy\n")
    (repo / "TeX/n.tex").write_text("\\chapt{नामावलिः}\n\\begin{multicols}{2}\nप्रकृत्यै~नमः\\\\\nविकृत्ये~नमः\\hfill\\devanumber{10}\\\\\n", encoding="utf-8")
    src = {"repo": "r", "form": "names", "volumes": [{"name": "v", "sections": [{"title": "s", "files": ["TeX/n.tex"]}]}]}
    (book / "source.json").write_text(json.dumps(src))
    chs, flags, *_ = build(book, repo)
    assert [b["text"] for b in chs[0]["blocks"]] == ["प्रकृत्यै~नमः", "विकृत्ये~नमः"] and flags[0]["key"] == "1.01.001.b2"
    decide(book, **{"1_01_001_b2": dict(kind="text", status="fix", old="विकृत्ये~नमः", new="विकृत्यै~नमः")})
    (book / "source.json").write_text(json.dumps({**src, "by_hand": ["TeX/n*"]}))
    assert len(apply(book, repo, write=True, log=lambda *_: None)[1]) == 1
    (book / "source.json").write_text(json.dumps(src))
    assert apply(book, repo, write=True, log=lambda *_: None)[0] == 1
    assert "विकृत्यै~नमः\\hfill\\devanumber{10}\\\\" in (repo / "TeX/n.tex").read_text(encoding="utf-8")
