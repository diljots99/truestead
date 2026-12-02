"""T061: suggestion rules."""

from __future__ import annotations

import datetime as dt

from pfm.documents.domain import suggest as sg


def by_field(items: list[sg.Suggestion]) -> dict[str, sg.Suggestion]:
    return {s.field: s for s in items}


def test_type_from_the_file_name_and_from_keywords_in_each_language() -> None:
    assert by_field(sg.suggest("hdfc_bank-statement.pdf", ""))["doc_type"].source == "filename"
    cases = {
        "This is the Bank Statement for April": "bank_statement",
        "रसीद चाय": "receipt",
        "ਰਸੀਦ ਚਾਹ": "receipt",
        "رسید چائے": "receipt",
        "Passport number Z0000000": "identity_document",
    }
    for text, code in cases.items():
        found = by_field(sg.suggest("scan.pdf", text))["doc_type"]
        assert (found.value, found.source, found.confidence) == (code, "text:keyword", "medium")
    both = by_field(sg.suggest("receipt.pdf", "Receipt no 1"))["doc_type"]
    assert both.confidence == "high"


def test_dates_near_trigger_phrases() -> None:
    items = by_field(sg.suggest("a.pdf", "Statement date: 30/11/2026 and valid until 2027-03-31"))
    assert items["document_date"].value == dt.date(2026, 11, 30).isoformat()
    assert items["expires_on"].value == "2027-03-31"
    wordy = by_field(sg.suggest("a.pdf", "Issued on 5 Mar 2026"))["document_date"]
    assert wordy.value == "2026-03-05"
    assert "document_date" not in by_field(sg.suggest("a.pdf", "dated 31/02/2026"))  # no such day
    assert "document_date" not in by_field(sg.suggest("a.pdf", "dated 5 Foo 2026"))
    assert "document_date" not in by_field(sg.suggest("a.pdf", "no dates here"))
    assert "document_date" not in by_field(sg.suggest("a.pdf", "dated 2026-13-40"))


def test_issuer_from_the_known_list() -> None:
    found = by_field(sg.suggest("a.pdf", "Welcome to HDFC Bank net banking"))["issuer"]
    assert (found.value, found.source) == ("HDFC Bank", "text:known_issuer")
    assert by_field(sg.suggest("icici bank card.pdf", ""))["issuer"].value == "ICICI Bank"


def test_every_suggestion_carries_its_provenance_and_nothing_is_confirmed() -> None:
    for s in sg.suggest("receipt.pdf", "Statement date: 01/01/2026 HDFC Bank"):
        assert s.field and s.value and s.confidence in {"high", "medium", "low"}
        assert s.source and s.rules_version == sg.RULES_VERSION
    assert sg.suggest("x.bin", "") == []
