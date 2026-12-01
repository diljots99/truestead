"""T059: payment references found in narrations."""

from __future__ import annotations

import pytest

from pfm.accounts.domain import references as r


def kinds(text: str) -> list[tuple[str, str]]:
    return [(x.kind, x.value) for x in r.extract(text)]


def test_a_upi_reference_is_twelve_digits_after_upi() -> None:
    assert kinds("UPI/412345678901/Transfer to savings") == [("upi_rrn", "412345678901")]
    assert kinds("upi-ref 412345678901") == [("upi_rrn", "412345678901")]


def test_an_imps_reference_is_twelve_digits_after_imps() -> None:
    assert kinds("IMPS/P2A/412345678901/HDFC") == [("imps_ref", "412345678901")]


def test_a_utr_is_a_bank_code_then_twelve_to_eighteen_characters() -> None:
    assert kinds("NEFT-HDFCN52026110512345-RAHUL") == [("utr", "HDFCN52026110512345")]
    assert kinds("RTGS UTR SBINR12026110500012345") == [("utr", "SBINR12026110500012345")]
    assert kinds("NEFT HDFC123") == []  # too short to be a UTR
    assert kinds("NEFT HDFCN520261105123456789012345") == []  # too long


def test_a_cheque_number_needs_the_word_chq_or_cheque() -> None:
    assert kinds("CHQ NO 004521 clearing") == [("cheque_no", "004521")]
    assert kinds("Cheque 004521") == [("cheque_no", "004521")]
    assert kinds("Paid 004521 to shop") == []  # a bare six digits is not a cheque number


def test_a_number_without_its_keyword_is_not_a_reference() -> None:
    assert kinds("Card ending 412345678901 purchase") == []
    assert kinds("") == []
    assert kinds("Salary for October") == []
    assert kinds("UPI/4123456789012/x") == []  # thirteen digits


def test_several_references_in_one_narration_are_all_found_once() -> None:
    found = kinds("UPI/412345678901/x then UPI/412345678901/y and CHQ 004521")
    assert found == [("upi_rrn", "412345678901"), ("cheque_no", "004521")]


@pytest.mark.parametrize(
    ("raw", "normal"),
    [("hdfc-n5 2026", "HDFCN52026"), (" ab 12/34 ", "AB1234"), ("é12", "12"), ("--", "")],
)
def test_normalising_gives_upper_case_without_separators(raw: str, normal: str) -> None:
    assert r.normalise(raw) == normal
