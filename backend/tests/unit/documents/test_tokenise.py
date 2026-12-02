# ruff: noqa: RUF001
"""T060: the tokeniser across the five scripts."""

from __future__ import annotations

import pytest

from pfm.documents.domain import tokenise as t


def words(text: str) -> list[str]:
    return [tok.text for tok in t.tokenise(text)]


def test_english_case_and_punctuation() -> None:
    assert words("Chai, SAMOSA & tea.") == ["chai", "samosa", "tea"]


def test_nfkc_and_zero_width_characters() -> None:
    assert words("ﬁle") == ["file"]  # ligature folded
    assert words("ab​cd") == ["abcd"]
    assert words("Ａｂｃ") == ["abc"]  # full-width


def test_arabic_script_folding() -> None:
    assert t.fold("كتاب") == t.fold("کتاب")  # Arabic Kaf = Urdu Kaf
    assert t.fold("يہ") == t.fold("یھ".replace("ھ", "ہ"))  # Yeh and Heh variants
    assert t.fold("ہ") == t.fold("ه") == t.fold("ھ")
    assert t.fold("رَسِيد") == t.fold("رسید")  # harakat removed and Yeh folded
    assert t.fold("رسـيد") == t.fold("رسید")  # tatweel removed


def test_digit_folding_from_every_script() -> None:
    assert t.fold("١٢٣") == "123"  # Arabic-Indic
    assert t.fold("۱۲۳") == "123"  # extended Arabic-Indic (Urdu, Pashto)
    assert t.fold("१२३") == "123"  # Devanagari
    assert t.fold("੧੨੩") == "123"  # Gurmukhi
    assert words("कुल १२०") == ["कुल", "120"]


def test_devanagari_nukta_and_danda() -> None:
    assert t.fold("क़") == t.fold("क")  # nukta dropped (precomposed and combining forms)
    assert t.fold("क़") == t.fold("क")
    assert words("चाय। समोसा") == ["चाय", "समोसा"]  # the danda breaks words
    assert words("ਚਾਹ ਅਤੇ ਸਮੋਸਾ") == ["ਚਾਹ", "ਅਤੇ", "ਸਮੋਸਾ"]  # combining vowel signs stay


def test_offsets_point_into_the_original_text() -> None:
    text = "Total ١٢٠ rupees"
    tokens = t.tokenise(text)
    assert [text[x.start : x.end] for x in tokens] == ["Total", "١٢٠", "rupees"]
    assert [x.position for x in tokens] == [1, 2, 3]


@pytest.mark.parametrize("text", ["Chai ١٢٠ क़ाफ़ी", "رَسِيد كتاب", "", "!!! ...", "a​b  C"])
def test_folding_is_idempotent(text: str) -> None:
    once = words(text)
    assert words(" ".join(once)) == once


def test_a_word_that_folds_to_nothing_is_dropped() -> None:
    assert words("ـً") == []  # only tatweel and a mark
    assert t.INDEX_VERSION == 1
