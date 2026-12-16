"""The Chanakya font model in helper-scripts/chanakya2unicode.py.

Glyph-name sequences only: no PDF fixture, no Vision API, no credentials. Every
sequence below was taken from a real Gita Press PDF and its reading verified
against an independently sourced text of the verse.
"""
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "helper-scripts" / "chanakya2unicode.py"


def _load():
    spec = importlib.util.spec_from_file_location("chanakya2unicode", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def c2u():
    pytest.importorskip("pypdf")
    return _load()



# (what the case pins down, glyph names, expected Devanagari)
CASES = [
    # the bar rule: one stemless glyph is three different readings
    ("bare stem is the half form",   ["daggerdbl"],                               "श्"),
    ("stem + bar is the consonant",  ["daggerdbl", "Ecircumflex"],                "श"),
    ("stem + bar + bar is -aa",      ["daggerdbl", "Ecircumflex", "Ecircumflex"], "शा"),
    # bar+hook composites: identical glyphs, the bar decides the vowel
    ("bar+hook after a full letter is -o",
     ["daggerdbl", "Ecircumflex", "Ugrave", "divide", "Ecircumflex"], "शोभा"),
    ("bar+hook after a bare stem is -e",
     ["daggerdbl", "Ugrave", "pi"], "शेख"),
    # the anusvara is drawn ahead of the cluster it is read after
    ("anusvara after a bare stem waits for the cluster",
     ["Atilde", "Aacute", "S", "cent", "lozenge"], "तस्मिं"),
    ("anusvara drawn with the pre-posed i is read after it",
     ["lozenge", "Egrave", "Aacute", "Adieresis", "cent", "Atilde"], "मुक्तिं"),
    ("an anusvara drawn twice (fake bold) is one sign",
     ["lozenge", "Egrave", "Aacute", "Adieresis", "cent", "cent", "Atilde"], "मुक्तिं"),
    ("a stem the bar reaches past the anusvara is the full letter",
     ["S", "cent", "Ecircumflex"], "सं"),
    ("anusvara drawn before a rakar is read after it",
     ["Eacute", "Ecircumflex", "cent", "hungarumlaut"], "घ्रं"),
    ("anusvara drawn before a post-base consonant is read after it",
     ["bullet", "Ccedilla", "cent", "A"], "अग्नं"),
    # the detached reph is drawn after the cluster it precedes
    ("reph lands before the whole cluster, not inside it",
     ["trademark", "adieresis", "radical", "Ecircumflex", "cedilla"], "ऊर्ध्व"),
    ("reph before a single full letter",
     ["quotesinglbase", "lozenge", "logicalnot", "cedilla", "ydieresis",
      "Ecircumflex"], "समर्पया"),
    # Igrave is reph + pre-posed i in one glyph; the reph rides on the cluster
    # just closed, the i on the one that follows (2,164 of them in two books)
    ("reph + pre-posed i, one glyph",
     ["logicalnot", "Iacute", "Igrave", "Atilde"], "पूर्ति"),
    ("reph + pre-posed i after a self-stemmed letter",
     ["lozenge", "quotedblbase", "U", "Igrave", "periodcentered"], "महर्षि"),
    # pre-posed i: belongs after the whole cluster, not after the half form
    ("pre-posed i follows the cluster",
     ["lozenge", "Aacute", "Agrave", "guilsinglleft",
      "summation", "section", "Ecircumflex"], "मल्लिका"),
    ("a rakar binds ahead of the pre-posed i",
     ["Atilde", "Egrave", "periodcentered", "Ecircumflex", "fraction", "U",
      "Ecircumflex", "Aacute", "ordmasculine", "hungarumlaut"], "तुषाराद्रि"),
    # the reph is detached and precedes the consonant it belongs to
    ("detached reph is moved before its consonant",
     ["Aacute", "Ydieresis", "fl", "Ecircumflex", "cedilla", "aacute",
      "Ecircumflex", "M", "section", "logicalnot", "cent"], "निर्वाणरूपं"),
    ("the same hook after I spells II", ["germandbls", "cedilla"], "ई"),
    # spacers and CR line wraps occupy a slot but must not break the bar lookahead
    ("the bar is found past a dropped code",
     ["aacute", "?0D", "Ecircumflex", "lozenge"], "णम"),
    # an explicit virama on a full stem, not a bare half form
    ("explicit virama after stem + bar",
     ["guillemotleft", "Egrave", "summation", "section", "Icircumflex",
      "Udieresis", "Ecircumflex", "tilde"], "डुकृञ्"),
    ("candrabindu, not vocalic r",
     ["quotedblbase", "Iacute", "Ocircumflex", "degree"], "हूँ"),
]


@pytest.mark.parametrize("why,names,expected", CASES, ids=[c[0] for c in CASES])
def test_font_model(c2u, why, names, expected):
    assert c2u.decode(names) == expected


# Nalandatim / Nalandahel: a Roman transliteration face, not Devanagari.
ROMAN_CASES = [
    ("plain Latin names are themselves",
     ["t", "h", "e"], "the"),
    ("a-macron and i-macron",
     ["V", "aring", "l", "m", "partialdiff", "k", "i"], "V\u0101lm\u012bki"),
    ("dotted and accented letters",
     ["K", "ae", "paragraph", "florin", "a"], "K\u1e5b\u1e63\u1e47a"),
    ("a pre-posed dot goes under the NEXT letter",
     ["R", "Aring", "M", "Aring", "Y", "A", "degree", "N", "A"],
     "R\u0100M\u0100YA\u1e46A"),
    ("a pre-posed macron likewise",
     ["P", "mu", "u", "j", "aring"], "P\u016bj\u0101"),
    ("a mark whose letter is in the next run falls back to combining",
     ["degree", "degree"], "\u0323\u0323"),
    ("digits and punctuation by name",
     ["one", "nine", "three", "one", "period"], "1931."),
]


@pytest.mark.parametrize("why,names,expected", ROMAN_CASES,
                         ids=[c[0] for c in ROMAN_CASES])
def test_roman_font(c2u, why, names, expected):
    assert c2u.decode_roman(names) == expected


def test_families_are_explicit(c2u):
    """The one error that is not loud: the wrong table for a font."""
    assert c2u.family("/ABCDEF+Chanakya") == "chanakya"
    assert c2u.family("/ABCDEF+ChanakyaBold") == "chanakya"
    assert c2u.family("/ABCDEF+Balram") == "chanakya"
    assert c2u.family("/ABCDEF+Nalandatim") == "nalanda"
    assert c2u.family("/ABCDEF+Nalandahel") == "nalanda"
    assert c2u.family("/ABCDEF+DingbitsThree") == "ornament"
    assert c2u.family("/Whatever") == "other"


def test_one_run_switching_families(c2u):
    """A verse and its translation share a line; OE is 'da' in one font and
    'd-dot-under' in the other, so the split must be per glyph."""
    run = [("/A+Chanakya", "OE"), ("/A+Chanakya", "Ecircumflex"),
           ("/B+Nalandatim", "space"), ("/B+Nalandatim", "OE"),
           ("/C+DingbitsThree", "U")]
    assert c2u.decode_run(run) == "\u0926\u093e \u1e0d"


# ---- mulam.py: dropping everything but the root text ----

MULAM = Path(__file__).resolve().parent.parent / "helper-scripts" / "mulam.py"


@pytest.fixture(scope="module")
def mulam():
    pytest.importorskip("pypdf")
    spec = importlib.util.spec_from_file_location("mulam", MULAM)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_running_head_dropped_only_in_the_top_band(mulam):
    heads = {"स्तोत्ररत्नावली"}
    # in the top band: furniture
    assert mulam.is_furniture("स्तोत्ररत्नावली", 491.6, 491.6, heads)
    # the same words lower down are text, not a head
    assert not mulam.is_furniture("स्तोत्ररत्नावली", 454.2, 491.6, heads)


def test_page_numbers_dropped_in_either_script(mulam):
    assert mulam.is_furniture("४६", 491.6, 491.6, set())
    assert mulam.is_furniture("121", 659.7, 659.7, set())


def test_verse_and_heading_are_kept(mulam):
    heads = {"स्तोत्ररत्नावली"}
    # a heading carrying its number is not a page number
    assert not mulam.is_furniture("१५—श्रीरुद्राष्टकम्", 491.6, 491.6, heads)
    assert not mulam.is_furniture("चिदाकाशमाकाशवासं भजेऽहं॥१॥", 423.6, 491.6, heads)
    assert not mulam.is_furniture("", 491.6, 491.6, heads)


def test_no_unresolved_marker_for_known_glyphs(c2u):
    """An unmapped glyph is reported, never silently dropped."""
    assert c2u.decode(["definitely_not_a_glyph"]) == "⟨definitely_not_a_glyph⟩"


def test_codes_absent_from_differences(c2u):
    """Printable ASCII falls through; CR line wraps are dropped."""
    assert c2u.decode(["?31", "?36", "?32", "?39"]) == "1629"
    assert c2u.decode(["?0D"]) == ""


def test_merge_dangling_joins_a_line_broken_mid_cluster(c2u):
    """PageMaker can break a justified line between a pre-posed matra and its
    consonant; the two runs must be decoded as one."""
    runs = [[("/Chanakya", g) for g in ["lozenge", "Egrave", "Aacute", "cent"]],
            [("/Chanakya", g) for g in ["Adieresis", "Atilde"]]]
    merged = c2u.merge_dangling(runs)
    assert len(merged) == 1
    assert c2u.decode_run(merged[0]) == "मुक्तिं"
    assert "".join(c2u.decode_run(r) for r in runs) != "मुक्तिं"


def test_above_marks_are_derived_from_the_table(c2u):
    assert {c2u.POST[g] for g in c2u.ABOVE} <= {"\u0902", "\u0901"}
    assert "cent" in c2u.ABOVE


def test_merge_dangling_joins_a_run_opening_with_a_combining_mark(c2u):
    """The other half of the same break: श् ends a run and ्रु opens the next."""
    runs = [[("/Chanakya", g) for g in ["daggerdbl"]],
            [("/Chanakya", g) for g in ["hungarumlaut", "Egrave", "Atilde"]]]
    merged = c2u.merge_dangling(runs)
    assert len(merged) == 1
    assert c2u.decode_run(merged[0]).startswith("श्रुत")


# --- mulam.py: which Devanagari is the root text, and in what order ----------

def test_style_names_the_four_cuts(mulam):
    assert mulam.style("ABCDEF+ChanakyaBold") == "bold"
    assert mulam.style("ABCDEF+Chanakya") == "reg"
    assert mulam.style("ABCDEF+ChanakyaItalic") == "italic"
    assert mulam.style("ABCDEF+ChanakyaBoldItalic") == "italic"


def test_the_mulam_is_bold_at_the_verse_size_or_larger(c2u, mulam):
    """A Bhagavata page: verse 16pt bold, sarga heading larger, the Hindi
    speaker heading ("सूतजी कहते हैं—") bold but a point smaller, the Sanskrit
    speaker tag (सूत उवाच) italic, the commentary regular, the running head 13."""
    keep = lambda size, font: mulam.wanted_glyph(
        c2u, "AAAAAA+" + font, size, "mulam", 16.0, 15.0)
    assert keep(16.0, "ChanakyaBold")          # verse
    assert keep(20.0, "ChanakyaBold")          # sarga heading
    assert not keep(15.0, "ChanakyaBold")      # Hindi speaker heading
    assert not keep(13.0, "ChanakyaBold")      # running head
    assert keep(15.0, "ChanakyaItalic")        # Sanskrit speaker tag
    assert not keep(15.0, "Chanakya")          # Hindi commentary


def test_the_commentary_is_the_regular_size_with_its_bold_headings(c2u, mulam):
    keep = lambda size, font: mulam.wanted_glyph(
        c2u, "AAAAAA+" + font, size, "commentary", 16.0, 15.0)
    assert keep(15.0, "Chanakya") and keep(15.0, "ChanakyaBold")
    assert not keep(16.0, "ChanakyaBold")      # the verse itself
    assert not keep(13.0, "Chanakya")          # running head


def test_weight_any_keeps_every_devanagari_glyph(c2u, mulam):
    for font in ("Chanakya", "ChanakyaBold", "ChanakyaItalic"):
        assert mulam.wanted_glyph(c2u, "A+" + font, 9.0, "any", 16.0, 15.0)
    assert not mulam.wanted_glyph(c2u, "A+Nalandatim", 16.0, "any", 16.0, 15.0)


def test_two_columns_are_read_one_after_the_other(mulam):
    """Ayodhya p101: verses 1-4 at x=2.4, verses 5-8 at x=228 of a 444pt page.
    Sorted by height alone they interleave (1, 5, 2, 6, ...)."""
    left  = [(348.4, 2.4, "v1"), (250.6, 2.4, "v2"), (152.4, 2.4, "v3")]
    right = [(316.8, 228.0, "v5"), (233.2, 228.0, "v6"), (121.4, 228.0, "v7")]
    page = sorted(left + right, key=lambda r: (-r[0], r[1]))
    assert [t for _, _, t in page] == ["v1", "v5", "v2", "v6", "v3", "v7"]
    assert [t for _, _, t in mulam.columns(page, 222.0)] == \
        ["v1", "v2", "v3", "v5", "v6", "v7"]


def test_a_centred_heading_is_not_a_second_column(mulam):
    """One block down the page with a centred heading over it: left alone."""
    page = [(501.6, 176.3, "heading"), (348.4, 2.4, "v1"), (250.6, 2.4, "v2"),
            (152.4, 2.4, "v3")]
    assert mulam.columns(page, 222.0) == page


def test_front_matter_is_the_run_of_parenthesised_folios(mulam):
    """Gita Press folios the front matter "(४)" and the body with a bare number.
    The Bhagavata: folios on pages 3-30, and a stray "(१०२४)" on its last page."""
    folios = {3, 5, 6, 7, 8} | set(range(10, 31)) | {1023}
    assert mulam.front_pages(folios, 1023) == set(range(1, 31))
    # the Bala-kanda: no folio until p21, then every page to p57
    assert mulam.front_pages(set(range(21, 58)), 281) == set(range(1, 58))
    assert mulam.front_pages(set(), 281) == set()
    assert mulam.front_pages({150}, 281) == set()      # not near the front


def test_a_folio_is_a_number_in_parentheses(mulam):
    for t in ("(४)", "(41)", "( ११ )"):
        assert mulam.FOLIO.match(t)
    for t in ("41", "(19—22)", "(प्रथम-खण्ड)", "॥४१॥"):
        assert not mulam.FOLIO.match(t)
