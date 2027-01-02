"""The BRH Devanagari (Baraha) decoder, helper-scripts/brh2unicode.py.

Every expected reading here was taken from the rendered page of
श्रीविष्णुस्तुतिमञ्जरी part 1, not from the decoder's own output.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "helper-scripts"))

import brh2unicode as b


@pytest.mark.parametrize("raw, read", [
    ("´ÉÏÌuÉwhÉÑxiÉÑÌiÉqÉgeÉUÏ", "श्रीविष्णुस्तुतिमञ्जरी"),      # p1, the title
    ("mÉëjÉqÉÉå pÉÉaÉÈ", "प्रथमो भागः"),                # bar, then ा + े
    ("EmÉÌlÉwÉS¶É", "उपनिषदश्च"),                     # ि before its letter
    ("mÉÑÂwÉxÉÔ£üqÉç", "पुरुषसूक्तम्"),                  # रु in one glyph, a tail
    ("kÉqÉÉï", "धर्मा"),                              # repha after the syllable
    ("FkuÉïÇ", "ऊर्ध्वं"),
    ("MÑühPûpÉuÉ", "कुण्ठभव"),                        # the tail after the vowel sign
    ("kÉÉËUhÉÏ", "धारिणी"),                          # ि joined to र
    ("iÉcNíÓûhÉÑ", "तच्छ्रुणु"),                       # p7
    ("CirÉÑSÏrÉï xÉÑÍcÉUÇ", "इत्युदीर्य सुचिरं"),            # p793
    ("WûËUÈ xÉålSìÈ", "हरिः सेन्द्रः"),
    ("¤qêrÉÉæÇ", "क्ष्म्र्यौं"),                           # p56: no bar before ्र
    ("SÉËUŸÇ", "दारिद्र्यं"),                           # p185
    ("LåÇ", "ऐं"),
    ("¾ûÏÇ", "ह्रीं"),                                # p56
    ("mÉÌ•ûzÉÉrÉÑ", "पट्टिशायु"),                       # p874, byte 0x8F
])
def test_read_off_the_page(raw, read):
    assert b.decode(raw) == read


def test_dandas_and_digits():
    assert b.decode("|| 10 ||") == "॥ १० ॥"
    assert b.decode("lÉqÉÈ |") == "नमः ।"


def test_accents_come_last_in_the_syllable():
    assert b.decode("xÉýWûxÉëþzÉÏwÉÉï") == "स॒हस्र॑शीर्षा"           # p1
    assert b.decode("mÉÑÂþwÉÈ") == "पुरु॑षः"
    assert b.decode("xuýÉUÉOèû") == "स्व॒राट्"            # typed before the bar


def test_an_accent_typed_after_the_space_goes_back():
    assert b.decode("xÉuÉïqÉç ÿ |") == "सर्वम्᳚  ।"


def test_a_mark_struck_twice_is_one():
    """Zero width, so the second lies on the first."""
    assert b.decode("pÉÔÍqÉþþ") == "भूमि॑"
    assert b.decode("uÉÉUÇÇ") == "वारं"
    assert b.decode("xÉýWûýxÉëýëýzÉÏU") == "स॒ह॒स्र॒शीर"            # p2


def test_the_prints_own_slip_is_kept_and_reported():
    seen = []
    assert b.decode("mÉçÉhÉÉå", misfit=lambda why, at: seen.append(why)) == "प्ाणो"
    assert seen == ["virama and vowel sign"]


def test_an_unknown_code_is_passed_through_and_counted():
    import collections
    unknown = collections.Counter()
    assert b.decode("iÉ¼ñ", unknown) == "तह्मñ"
    assert unknown == {"ñ": 1}


def test_no_code_is_in_two_tables():
    tables = [b.STEM, b.WHOLE, b.WHOLE_VOWEL, b.VOWEL, b.PRE, b.SIGN, b.RA_BELOW,
              b.VIRAMA, b.DOT, b.ACCENT, b.OTHER, b.PASS, b.TAILS,
              {b.BAR, b.PRE_RA, b.REPHA, b.NUKTA}]
    codes = [c for t in tables for c in t]
    assert len(codes) == len(set(codes))
