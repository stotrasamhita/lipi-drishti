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
    # typed straight after the i it is hidden under the hook: a slip where the syllable has its nasal
    ("a dot under the i beside a nasal is dropped",
     ["Aacute", "cent", "Udieresis", "oslash", "Atilde", "tilde"], "ञ्चित्"),
    ("a dot under the i that the word needs is kept", ["divide", "Aacute", "cent", "Q"], "भक्तिं"),
    ("a dot under the i after an anusvara is dropped",
     ["daggerdbl", "Ecircumflex", "cent", "Aacute", "cent", "summation", "Atilde", "emdash"], "शंकितः"),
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
    # reph + i + anusvara is one glyph too, and not the same one as reph + i
    ("reph + pre-posed i + anusvara, one glyph",
     ["lozenge", "quotedblbase", "U", "Idieresis", "periodcentered"], "महर्षिं"),
    ("reph + i, then a conjunct",
     ["oslash", "Atilde", "Egrave", "Idieresis", "fl", "daggerdbl", "Ecircumflex"], "चतुर्विंश"),
    # signs are written in Unicode order whatever order they were typed in
    ("anusvara typed before the vowel sign",
     ["summation", "section", "Atilde", "cedilla", "cent", "Egrave"], "कर्तुं"),
    ("a rakar typed after i and u",
     ["Atilde", "edieresis", "questiondown", "Egrave", "hungarumlaut", "agrave", "fl",
      "Ecircumflex"], "तच्छ्रुत्वा"),
    ("a rakar typed after the consonant of a pre-posed i",
     ["edieresis", "Aacute", "questiondown", "hungarumlaut", "Atilde"], "च्छ्रित"),
    ("nukta typed after the vowel sign",
     ["quoteright", "guillemotleft", "apple", "product"], "बड़े"),
    ("reph goes before a joined ya", ["OE", "Ecircumflex", "ellipsis", "cedilla", "K", "cent"],
     "दार्ढ्यं"),
    ("e on E is AI", ["infinity", "apple", "quotesinglbase", "Ecircumflex"], "ऐसा"),
    ("anusvara and the II hook in one glyph", ["quotedblbase", "Egrave", "germandbls", "Z"], "हुईं"),
    ("a vowel sign struck twice is fake bold",
     ["caron", "Ecircumflex", "apple", "apple", "logicalnot"], "क्षेप"),
    ("vocalic r struck twice in one place is still short",
     ["o", "Icircumflex", "Icircumflex", "aacute", "Ecircumflex", "Egrave"], "शृणु"),
    ("a second hook set lower is long vocalic r",
     ["Atilde", "Icircumflex", "Icircumflex.low", "Ydieresis", "tilde"], "तॄन्"),
    ("candrabindu inside lla is the nasal l",
     ["fl", "Ecircumflex", "Agrave", "degree", "guilsinglleft", "Ugrave", "summation"],
     "वाँल्लोक"),
    ("candrabindu + virama with no letter is the Vedic sign",
     ["caron", "Ecircumflex", "space", "tilde", "tilde", "degree", "space"], "क्षꣳ "),
    # rare glyphs, each read off a word
    ("dbra", ["ydieresis", "mu", "r", "Ecircumflex"], "यद्ब्रह्म"),
    ("kva", ["grave", "section", "Aacute", "oslash", "Atilde", "tilde"], "क्वचित्"),
    ("kka", ["summation", "Egrave", "P", "Egrave", "approxequal"], "कुक्कुट"),
    ("chva", ["edieresis", "J", "logicalnot", "oslash", "cent"], "च्छ्वपचं"),
    ("na drawn under the letter twice is fake bold",
     ["lozenge", "Iacute", "Igrave", "oe", "A", "A"], "मूर्ध्नि"),
    ("half pha", ["S", "ccedilla", "ydieresis"], "स्फ्य"),
    ("la drawn under the letter", ["summation", "sterling", "apple", "daggerdbl", "Ecircumflex"],
     "क्लेश"),
    ("Marathi / Vedic lla", ["lozenge", "Edieresis", "guilsinglright", "apple"], "मीळे"),
    ("candra o", ["guillemotleft", "Ecircumflex", "Uacute", "zero"], "डॉ०"),
    ("single quotes, and a pair for a double one",
     ["quotedblleft", "bullet", "quotedblright", "quotedblleft", "quotedblleft", "bullet",
      "quotedblright", "quotedblright"], "‘अ’“अ”"),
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


def test_a_roman_line_is_not_joined_to_the_one_above(c2u):
    F = "/A+Nalandahelvatica"
    runs = [[(F, "y"), (F, "period")], [(F, "A"), (F, "t")]]
    assert len(c2u.merge_dangling(runs)) == 2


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
    left  = [(348.4, 2.4, "verse one....."), (250.6, 2.4, "verse two....."),
             (152.4, 2.4, "verse three...")]
    right = [(316.8, 228.0, "verse five...."), (233.2, 228.0, "verse six....."),
             (121.4, 228.0, "verse seven...")]
    page = sorted(left + right, key=lambda r: (-r[0], r[1]))
    assert [t[6:9].strip() for _, _, t in page] == \
        ["one", "fiv", "two", "six", "thr", "sev"]
    assert [t[6:9].strip() for _, _, t in mulam.columns(page, 222.0)] == \
        ["one", "two", "thr", "fiv", "six", "sev"]


def test_a_centred_heading_is_not_a_second_column(mulam):
    """One block down the page with a centred heading over it: left alone."""
    page = [(501.6, 176.3, "a centred heading"), (348.4, 2.4, "verse one....."),
            (250.6, 2.4, "verse two....."), (152.4, 2.4, "verse three...")]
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


def test_a_justified_line_shown_in_two_runs_is_one_line(mulam):
    """Bala p60: the closing danda of a justified line is shown on its own, at
    the same height, further right."""
    page = [(142.0, 2.4, "स जगाम वनं वीरः प्रतिज्ञामनुपालयन्", 14.0),
            (142.0, 182.4, "।", 14.0),
            (125.4, 2.4, "पितुर्वचननिर्देशात् कैकेय्याः प्रियकारणात्॥२४॥", 14.0)]
    assert [t for _, _, t, _ in mulam.join_runs(page)] == [
        "स जगाम वनं वीरः प्रतिज्ञामनुपालयन्।",
        "पितुर्वचननिर्देशात् कैकेय्याः प्रियकारणात्॥२४॥"]


def test_runs_at_different_heights_are_not_joined(mulam):
    page = [(142.0, 2.4, "a", 14.0), (125.4, 182.4, "b", 14.0)]
    assert mulam.join_runs(page) == page


def test_a_plate_is_an_illustration_whose_every_line_is_bigger_than_the_verse(mulam):
    """Sundara p23: a full-page illustration, and the caption is its only text,
    bold at 16pt in a book whose verse is 14pt."""
    caption = [(286.4, 141.1, "ध्यानमग्न श्रीसीताजी", 16.0)]
    assert mulam.plate_page(caption, 14.0, True)
    assert not mulam.plate_page(caption, 14.0, False)    # no illustration: text
    assert not mulam.plate_page(caption, None, True)
    assert not mulam.plate_page([], 14.0, True)
    # Stotraratnavali sets whole stotras at 19pt against a modal verse of 17
    stotra = [(400.0, 2.0, "नागेन्द्रहाराय त्रिलोचनाय", 19.0),
              (380.0, 2.0, "भस्माङ्गरागाय महेश्वराय।", 19.0)]
    assert not mulam.plate_page(stotra, 17.0, False)
    # an illustration beside text leaves the verse at the verse size
    assert not mulam.plate_page(caption + [(200.0, 2.0, "ततो रावणनीतायाः", 14.0)],
                                14.0, True)


def test_a_line_holding_only_a_number_joins_the_line_above(mulam):
    body = ["क्वचिन्मिथो व्यवहरन् यत्किञ्चिद्धनमुपयाति वित्तशाठ्येन",
            "॥३५॥",
            "क्वचित्क्षीणधनः शय्यासनाशनाद्युपभोग-"]
    assert mulam.fold_numbers(body) == [
        "क्वचिन्मिथो व्यवहरन् यत्किञ्चिद्धनमुपयाति वित्तशाठ्येन॥३५॥",
        "क्वचित्क्षीणधनः शय्यासनाशनाद्युपभोग-"]
    # a superscript footnote marker, likewise
    assert mulam.fold_numbers(["सुरार्चितं किं हृतमम्ब सौभगम्॥२४", "१"]) == \
        ["सुरार्चितं किं हृतमम्ब सौभगम्॥२४१"]
    # nothing above it to join: left as it stands
    assert mulam.fold_numbers(["१", "पुत्रान्स्मरंस्ता"]) == ["१", "पुत्रान्स्मरंस्ता"]
    # a real line that begins with a number is not folded
    assert mulam.fold_numbers(["a", "१५—श्रीरुद्राष्टकम्"]) == ["a", "१५—श्रीरुद्राष्टकम्"]


def test_a_colophon_under_both_columns_is_read_after_them(mulam):
    """Kiṣkindhā p81: the colophon of sarga 5 is centred at the foot of the
    page, under both columns, so by height it ends the left column -- ahead of
    verses 29-31 in the right one.  The content stream has it last, after the
    whole right column, which is what says it is a footer."""
    page = sorted([(631.8, 228.0, "verse 29, pada a...", 14.0, 10),
                   (206.0, 228.0, "verse 31, pada d...", 14.0, 19),
                   (485.6, 2.4, "verse 24, pada a...", 14.0, 1),
                   (117.2, 2.4, "verse 28, pada d...", 14.0, 9),
                   (91.3, 59.6, "इत्यार्षे…पञ्चमः सर्गः॥५॥", 14.0, 25)],
                  key=lambda r: (-r[0], r[1]))
    body, foot = mulam.footer(page, 222.0)
    assert [r[2] for r in foot] == ["इत्यार्षे…पञ्चमः सर्गः॥५॥"]
    assert [r[2] for r in mulam.columns(body, 222.0)] + [r[2] for r in foot] == \
        ["verse 24, pada a...", "verse 28, pada d...", "verse 29, pada a...",
         "verse 31, pada d...", "इत्यार्षे…पञ्चमः सर्गः॥५॥"]


def test_a_page_with_no_footer_keeps_every_line(mulam):
    page = [(631.8, 2.4, "left line one..", 14.0, 1), (600.0, 2.4, "left line two..", 14.0, 2),
            (631.8, 228.0, "right line one.", 14.0, 3), (600.0, 228.0, "right line two.", 14.0, 4)]
    assert mulam.footer(page, 222.0) == (page, [])
    # one column: nothing to be a footer of
    single = [(631.8, 2.4, "left line one..", 14.0, 9), (600.0, 2.4, "left line two..", 14.0, 1)]
    assert mulam.footer(single, 222.0) == (single, [])


def test_a_heading_written_last_but_set_at_the_top_is_not_a_footer(mulam):
    """Kiṣkindhā p72: `तृतीयः सर्गः` is the last block in the content stream and
    starts left of the centre, but it is at the top of the page, not the foot."""
    page = sorted([(626.6, 184.9, "तृतीयः सर्गः", 20.0, 74),
                   (464.9, 2.4, "left line one..", 14.0, 12),
                   (94.0, 2.4, "left line two..", 14.0, 35),
                   (281.5, 228.0, "right line one.", 14.0, 55),
                   (79.7, 228.0, "right line two.", 14.0, 68)],
                  key=lambda r: (-r[0], r[1]))
    body, foot = mulam.footer(page, 222.0)
    assert foot == []
    assert [r[2] for r in mulam.columns(body, 222.0)] == \
        ["तृतीयः सर्गः", "left line one..", "left line two..",
         "right line one.", "right line two."]


def test_a_column_of_trailing_dandas_is_not_a_second_column(mulam):
    """Stotraratnāvalī p19 (288pt wide): every odd line of the verse has its
    closing danda shown on its own at x=254, the right-hand end of the one
    column.  Taken for a second column they all moved to the foot of the page
    and were glued together as "।।।।।।"."""
    page = [(369.7, 2.3, "रत्नैः कल्पितमासनं हिमजलैः स्नानं च दिव्याम्बरं", 17.0),
            (369.7, 254.0, "।", 17.0),
            (351.1, 2.3, "नानारत्नविभूषितं मृगमदामोदाङ्कितं चन्दनम्।", 17.0),
            (332.5, 2.3, "जातीचम्पकबिल्वपत्ररचितं पुष्पं च धूपं तथा", 17.0),
            (332.5, 254.0, "।", 17.0)]
    assert mulam.column_edge(page, 144.0) is None
    assert mulam.columns(page, 144.0) == page
    assert [t for _, _, t, _ in mulam.join_runs(page, None)] == [
        "रत्नैः कल्पितमासनं हिमजलैः स्नानं च दिव्याम्बरं।",
        "नानारत्नविभूषितं मृगमदामोदाङ्कितं चन्दनम्।",
        "जातीचम्पकबिल्वपत्ररचितं पुष्पं च धूपं तथा।"]


def test_two_columns_are_never_joined_across_even_unsplit(mulam):
    """Sundara p147: the two columns share heights to within 0.1pt, and the
    band test does not call the page two-column, so the lines stay interleaved.
    They must still not be glued into each other."""
    page = [(533.0, 2.0, "आयच्छत् कपिराज्यं तु सुग्रीवाय महात्मने।", 14.0),
            (516.5, 2.0, "सुग्रीवेणाभिसंदिष्टा हरयः कामरूपिणः॥१३॥", 14.0),
            (516.4, 228.0, "जानकी चापि तच्छ्रुत्वा विस्मयं परमं गता।", 14.0),
            (499.9, 228.0, "ततः सा वक्रकेशान्ता सुकेशी केशसंवृतम्।", 14.0)]
    edge = mulam.column_edge(page, 222.0)
    assert edge == 228.0
    assert mulam.columns(page, 222.0) == page        # the band test declines
    assert mulam.join_runs(page, edge) == page


def test_an_ornament_of_dandas_is_not_folded_into_the_line_above(mulam):
    assert mulam.fold_numbers(["पूजां गृहाण प्रभो॥३॥", "।।।।।।"]) == \
        ["पूजां गृहाण प्रभो॥३॥", "।।।।।।"]
    assert mulam.fold_numbers(["प्रतिज्ञामनुपालयन्", "।"]) == ["प्रतिज्ञामनुपालयन्।"]
    assert mulam.fold_numbers(["वित्तशाठ्येन", "॥३५॥"]) == ["वित्तशाठ्येन॥३५॥"]


def test_an_italic_colophon_is_kept_whatever_the_verse_size(c2u, mulam):
    """Stotraratnāvalī p131: the colophon that closes a stotra ("इति
    श्रीमद्भागवते … प्रह्लादकृतनृसिंहस्तोत्रं सम्पूर्णम्।") is italic at 14pt in a book
    whose verse is 17, so measuring italic against the verse size dropped it."""
    keep = lambda size, verse: mulam.wanted_glyph(
        c2u, "AAAAAA+ChanakyaItalic", size, "mulam", verse, 14.0)
    assert keep(14.0, 17.0)        # Stotraratnāvalī: colophon
    assert keep(14.0, 14.0)        # the Rāmāyaṇa's colophon, at the verse size
    assert keep(15.0, 16.0)        # the Bhāgavata's speaker tag
    assert not keep(12.2, 16.0)    # a footnote marker
    # the floor stays relative to the verse below 14, so the Bhāgavata's Hindi
    # italic (a Braj quotation, 13pt against a 16pt verse) stays out
    assert not keep(13.0, 16.0)


def test_a_lowered_hook_is_told_from_fake_bold(c2u, mulam, monkeypatch):
    """Long vocalic r is two short hooks, the second set a little lower."""
    F = "/A+ChanakyaBold"
    r = lambda *names: [(F, g, 14.0) for g in names]
    raw = [(10.0, 483.5, r("lozenge", "Ecircumflex", "Atilde", "Icircumflex", "space")),
           (37.2, 483.5, r("space")),
           (45.0, 481.4, r("Icircumflex")),
           (44.6, 483.5, r("aacute", "Ecircumflex", "Ecircumflex", "cent")),
           (10.0, 467.0, r("Atilde", "Icircumflex", "Icircumflex", "Ydieresis"))]
    monkeypatch.setattr(mulam, "raw_runs", lambda c, pg: pg)
    text = ["".join(c2u.decode_run([(f, g) for f, g, z in run]))
            for x, y, run in mulam.placed_runs(c2u, raw)]
    assert text == ["मातॄ", "णां", "तृन"]


def test_a_footnote_number_does_not_part_a_sign_from_its_letter(c2u):
    F = "/A+ChanakyaBold"
    runs = [[(F, "divide")], [(F, "two")], [(F, "Ecircumflex"), (F, "fl")]]
    assert [c2u.decode_run(r) for r in c2u.merge_dangling(runs)] == ["भाव", "२"]


def test_a_word_space_made_by_moving_the_pen(c2u):
    enc = {1: "oslash", 2: "oe", 3: "ae", 4: "tilde", 5: "lozenge", 6: "H", 7: "one", 8: "cedilla",
           9: "section", 10: "summation"}
    F = "/A+Chanakya"
    read = lambda op: c2u.decode(c2u.shown(op, F, enc))
    assert read(rb"[(\001)-253.9(\002)]TJ") == "च ध"
    assert read(rb"[(\003\004)-201(\005)]TJ") == "ङ्म"        # a tightened pair
    assert read(rb"[(\001)205(\010)-246(\005)]TJ") == "र्चम"    # there and back for the reph
    assert read(rb"[(\010)-321(\005)]TJ") == "र्म"              # a sign placed on its own
    assert read(rb"[(\012)205(\011\010)-246(\005)]TJ") == "र्कम"   # the hook of क too
    assert read(rb"[(\003\004)-246(\005)]TJ") == "ङ्म"
    assert read(rb"[(\006)-255(\007)]TJ") == "॥१"             # not before a number


def test_what_does_not_fit_is_reported(c2u):
    odd = []
    assert c2u.decode(["H", "yen"], odd) == "॥ं"
    assert [why for i, why in odd] == ["signs without a letter"]


def test_a_first_letter_in_the_wrong_weight_is_kept_on_a_verse_line(c2u, mulam):
    ru = (228.0, 334.9, [("/R+Chanakya", "L", 14.0)])
    rest = (231.0, 334.9, [("/B+ChanakyaBold", "Aacute", 14.0), ("/B+ChanakyaBold", "oe", 14.0)])
    hindi = (2.4, 100.0, [("/R+Chanakya", "L", 14.0)])
    small = (240.0, 334.9, [("/R+Chanakya", "L", 11.0)])
    kept = mulam.verse_glyphs(c2u, [ru, rest, hindi, small], "mulam", 14.0, None)
    assert [len(k) for k in kept] == [1, 2, 0, 0]


def test_a_letter_in_the_wrong_weight_keeps_its_sign(c2u, mulam):
    run = [("/R+Chanakya", "udieresis", 14.0), ("/B+ChanakyaBold", "Ecircumflex", 14.0),
           ("/B+ChanakyaBold", "Egrave", 14.0)]
    kept, = mulam.verse_glyphs(c2u, [(0, 0, run)], "mulam", 14.0, None)
    assert c2u.decode_run([(f, g) for f, g, z in kept]) == "श्रु"


# --- mulam.py: a word space set at the height of a footnote mark -------------

def _run(x, y, names, size=16.0):
    return (x, y, [("ABCDEF+ChanakyaBold", g, size) for g in names])


def test_raised_space_goes_back_on_the_line(mulam):
    # Bhāgavata 2.9.14, "मुख्यैः परिसेवितं": the space is a run of its own, 6pt up
    runs = [_run(38, 91, ["U", "emdash"]), _run(105.2, 97, ["space"], 14.0), _run(108.8, 91, ["U"])]
    out = mulam.raised_spaces(runs)
    assert [g for f, g, z in out[0][2]] == ["U", "emdash", "space"] and out[0][2][-1][2] == 16.0
    assert out[1:] == runs[1:]
    runs[1] = _run(105.2, 97, ["one", "space"], 12.0)      # the mark and its space
    assert mulam.raised_spaces(runs)[0][2][-1][1] == "space"


def test_a_mark_inside_a_word_gives_no_space(mulam):
    runs = [_run(38, 91, ["U"]), _run(92.5, 97, ["two"], 12.0), _run(97.6, 91, ["U"])]      # गृ|२|णन्ति
    assert mulam.raised_spaces(runs) == runs
    runs = [_run(38, 91, ["U"]), _run(155, 97, ["space"], 9.3), _run(187, 91, ["H"])]       # before a danda
    assert mulam.raised_spaces(runs) == runs
    runs = [_run(38, 91, ["U"]), _run(40, 65, ["space"]), _run(60, 65, ["U"])]              # another line
    assert mulam.raised_spaces(runs) == runs
