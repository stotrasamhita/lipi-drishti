"""The Vedic Literature Collection decoder (helper-scripts/vlc2unicode.py).

Every expected reading here was taken from the printed page of
Agni_Puranam.pdf, not from the decoder's own output.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "helper-scripts"))

import vlc2unicode as v


def d(s):
    return v.decode(s)


def test_a_plain_word():
    assert d("pur;,m(") == "पुराणम्"


def test_the_vowel_sign_i_is_written_before_its_consonant():
    assert d("îit") == "इति"
    assert d("i≈y'") == "श्रियं"


def test_the_five_widths_of_that_vowel_sign_are_the_same_sign():
    assert d("muin…."), "मुनिभि"
    assert d("h·r") == "हरि"
    assert d("v;≤ln'") == "वालिनं"
    assert d("k;l;…¶") == "कालाग्नि"


def test_the_vowel_sign_follows_a_post_base_consonant():
    assert d("ip[y") == "प्रिय"          # written i p [ y


def test_repha_is_written_after_the_syllable_it_is_read_before():
    assert d("sg;Rid") == "सर्गादि"
    assert d("v,Rnm(") == "वर्णनम्"
    assert d("sVvRDTv'") == "सर्व्वज्ञत्वं"


def test_one_glyph_carries_both_repha_and_anusvara():
    assert d("ikmq|") == "किमर्थं"
    assert d("yTsv|") == "यत्सर्वं"


def test_a_ligature_that_takes_two_codes():
    assert d("ai¶noˇ_'") == "अग्निनोक्तं"
    assert d("mhˇÊvm(") == "महत्तत्त्वम्"      # the same first code, alone


def test_the_half_gha_has_a_slot_of_its_own():
    """`~` is घ्, not the conjunct घ्य: it is drawn only before य and व."""
    assert d("a~y|") == "अर्घ्यं"          # p. 49, read off the page
    assert d("l~v;h;ro") == "लघ्वाहारो"   # p. 291
    assert d("Xl;~y\"") == "श्लाघ्यः"      # p. 570


def test_a_mark_may_stand_inside_that_pair():
    assert d("xiˇ'_") == "शक्तिं"


def test_a_followed_by_a_vowel_sign_is_one_letter():
    assert d("a;¶eye") == "आग्नेये"
    assert d("a;≈meWu") == "आश्रमेषु"


def test_the_font_writes_o_as_two_signs():
    assert d("s;r;e") == "सारो"


def test_digits_are_devanagari():
    assert d("10") == "१०"


def test_the_opening_verse_of_the_agni_purana():
    assert d("i≈y' srSvtI' g*rI' g,ex' SkNdmIêrm(") == (
        "श्रियं सरस्वतीं गौरीं गणेशं स्कन्दमीश्वरम्")


def test_a_line_of_the_narasimha_mantra():
    assert d(".=y .=y .Ut;n( ];ys ];ys Ù' f$( sudxRn;y nm"
             '"  )') == (
        "भक्षय भक्षय भूतान् त्रायस त्रायस हूं फट् सुदर्शनाय नमः  ।")


def test_a_kerning_piece_is_drawn_as_nothing():
    assert d("a;yu„m;ÆHx…b") == "आयुष्माञ्शिबि"


def test_the_wide_ai_sign():
    """p430 तद्भैक्ष्यभुक्, p402 स्पृष्ट्वैवापो: a second, wider ऐ-sign."""
    assert d("t∫Ÿ+y.uk™") == "तद्भैक्ष्यभुक्"
    assert d("SpOÇŸv;po") == "स्पृष्ट्वैवापो"
    assert d("p[Â!Ÿ\"") == "प्ररूढैः"


def test_the_second_post_base_ra():
    """p798, the Kubjika mantra: स्फ्रौं, not स्फौं."""
    assert d("Sfâ*'") == "स्फ्रौं"
    assert d("Sfâ'") == "स्फ्रं"


def test_the_two_visarga_allophones():
    """p868 कᳵ खनेत् … कᳶ पठेत्: jihvamuliya before क/ख, upadhmaniya before प/फ."""
    assert d("kã%net(") == "क\u1cf5खनेत्"
    assert d("k\u1cf6p#πt(") == "क\u1cf6पठेत्"      # from the second subset


def test_long_i_is_written_as_short_i_plus_the_repha_hook():
    """p99 ईशाद्यान्: र्इ is never a word; the hook is ई's own."""
    assert d("îRx;¥;n(") == "ईशाद्यान्"
    assert d("îRêr;t(") == "ईश्वरात्"


def test_a_mark_struck_twice_is_one_mark():
    """p99 पिलिपिञ्जं: the anusvara is drawn twice, at width 0."""
    assert d("ipilipÔ''") == "पिलिपिञ्जं"


def test_the_long_u_under_a_conjunct_is_two_pieces():
    """p107 ह्लू, in the weapon mantra."""
    assert d("ÓuU") == "ह्लू"


def test_the_virama_belongs_to_its_consonant():
    """p947 विवर्जितम्ं: the print's own stray anusvara, kept, but after ्."""
    assert d("ivv…jRtm'(") == "विवर्जितम्ं"


def test_an_unknown_code_is_passed_through_and_counted():
    import collections
    seen = collections.Counter()
    assert d("k") == "क"
    v.decode("k\u00ffk", seen)
    assert seen == {"\u00ff": 1}


# --- the content stream ---------------------------------------------------
def test_a_bracket_inside_a_TJ_array_does_not_swallow_the_text():
    """`]` is त्र, so it turns up inside the strings of a TJ array."""
    stream = rb"[( ];ys ];ys \331)]TJ"
    found = [m.group(0) for m in v.TOK.finditer(stream)]
    assert found == [stream]


def test_the_devanagari_font_is_the_one_carrying_the_whole_8_bit_page():
    class Font(dict):
        pass

    class Enc(dict):
        def get_object(self):
            return self

    big = Font({"/Encoding": Enc({"/Differences": [0] + ["/a"] * 200})})
    small = Font({"/Encoding": Enc({"/Differences": [0] + ["/a"] * 20})})
    assert v.is_devanagari(big)
    assert not v.is_devanagari(small)
    assert not v.is_devanagari(Font({}))


def test_a_small_subset_is_told_by_its_metrics():
    """The Devanagari face needs a second subset; its /Differences is tiny.

    p868 is the only page in the Agni Purana that uses one.  Widths are in em
    units, so the same typeface at another size still gives the same numbers;
    the filler widths of codes the subset does not draw are left out.
    """
    class Font(dict):
        pass

    main = {102: 515, 108: 511, 116: 361, 230: 205}
    second = Font({"/FirstChar": 102,
                   "/Widths": [515] + [721] * 5 + [511] + [721] * 7 + [361]
                              + [721] * 113 + [452]})
    roman = Font({"/FirstChar": 101, "/Widths": [498] * 20})
    chars = {102: "f", 108: "l", 116: "t", 230: "\u00e6"}
    assert v.same_typeface(second, chars, main)
    assert not v.same_typeface(roman, {101: "e", 108: "l", 116: "t"}, main)
    # and the one code it re-encodes is the upadhmaniya, not the ि it is in
    # the main subset
    assert v.EXTRA[(230, 452)] == "\u1cf6"
    assert v.font_widths(second)[230] == 452


def test_the_roman_face_is_a_transliteration_font():
    assert v.decode_roman("[Agni Pur\u0152na]") == "[Agni Pur\u0101na]"
    assert v.decode_roman("\u00cdr\u00a5 J\u00a5v\u00e5nanda") == "Śrī Jīvānanda"


def test_an_explicit_virama_does_not_end_the_i_cluster():
    """A virama drawn as a mark: the sign still waits for the last consonant."""
    assert d("i$(t") == "ट्ति"
    assert d("id(d") == "द्दि"


def test_e_followed_by_a_vowel_sign_is_ai():
    sign = [k for k, x in v.POST.items() if x == "े"][0]
    assert d("E" + sign) == "ऐ"


def test_an_anusvara_typed_before_the_vowel_sign():
    """p226 शिशुं, p341 सैंहिकः: the dot is written first."""
    assert d("ixx'u") == "शिशुं"


def test_a_repha_struck_twice_is_one_repha():
    """p351 गन्धर्वा: the hook is drawn twice in one place."""
    assert d("vRR;") == "र्वा"
