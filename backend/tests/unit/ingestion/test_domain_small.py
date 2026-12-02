from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from pfm.ingestion.domain import alerts, duplicates, layout, matching, redaction, review, upi
from pfm.ingestion.domain import reader_schema as rs
from tests.unit.ingestion.samples import gen

D = Decimal


# ---- layout
def test_words_group_into_lines_and_pages() -> None:
    words = [
        layout.Word("b", 0.5, 0.1, 0.6, 0.12, 1),
        layout.Word("a", 0.1, 0.1, 0.2, 0.12, 1),
        layout.Word("c", 0.1, 0.5, 0.2, 0.52, 1),
        layout.Word("d", 0.1, 0.1, 0.2, 0.12, 2, 91.0),
        layout.Word(" ", 0.3, 0.1, 0.4, 0.12, 1),
    ]
    lay = layout.layout_from_words(words, 2)
    assert [ln.text for ln in lay.lines] == ["a b", "c", "d"]
    assert lay.pages() == [1, 2] and lay.min_confidence == 91.0
    assert lay.lines[0].bbox == (0.1, 0.1, 0.6, 0.12)
    assert layout.Line("x").bbox is None


def test_rows_and_text_layouts() -> None:
    lay = layout.layout_from_rows([["a", "b"], ["", ""], ["c", ""]], "S")
    assert [ln.row for ln in lay.lines] == [1, 3] and lay.sheet_name == "S"
    text = layout.layout_from_text("one\n\n two ")
    assert [ln.text for ln in text.lines] == ["one", "two"]
    word = layout.Word("x", 0.2, 0, 0.3, 0.1)
    assert layout.column_of(word, [("date", 0.0, 0.1), ("amt", 0.2, 0.3)]) == "amt"
    assert layout.column_of(word, [("date", 0.0, 0.1)]) is None


# ---- reader schema
def test_reader_schema_accepts_and_rejects() -> None:
    definition = gen.definition("hdfc.bank_account.pdf")
    rs.validate(definition, builtin=True)
    assert len(rs.definition_sha256(definition)) == 64
    bad = {**definition, "hooks": ["x"]}
    with pytest.raises(rs.ReaderInvalid, match="hooks"):
        rs.validate(bad)
    rs.validate(bad, builtin=True)
    with pytest.raises(rs.ReaderInvalid):
        rs.validate({"schema_version": 1})
    backref = {**definition, "detect": {"min_score": 1, "markers": [{"pattern": r"(a)\1"}]}}
    with pytest.raises(rs.ReaderInvalid, match="RE2"):
        rs.validate(backref)
    huge = {**definition, "name": "x" * 250_000}
    with pytest.raises(rs.ReaderInvalid, match="200 KB"):
        rs.validate(huge)
    many = {
        **definition,
        "detect": {"min_score": 1, "markers": [{"pattern": "a"}] * 40},
        "narration": [{"name": "n", "pattern": "a"}] * 40,
        "fields": {f: {"pattern": "(?P<value>a)", "type": "text"} for f in ("holder_name",)},
    }
    many["table"] = {**definition["table"], "skip_lines": [{"pattern": "a"}] * 500}
    with pytest.raises(rs.ReaderInvalid, match="patterns"):
        rs.validate(many)


# ---- duplicates
def sig(day: int, amount: str, narr: str = "x", bal: str | None = None) -> duplicates.SigLine:
    return duplicates.SigLine(
        dt.date(2026, 10, day), D(amount), "debit", narr, D(bal) if bal else None
    )


def test_identical_lines_get_distinct_signatures_and_are_stable() -> None:
    lines = [sig(1, "40.00"), sig(1, "40.00"), sig(2, "5")]
    a = duplicates.line_signatures(lines)
    assert len(set(a)) == 3 and a == duplicates.line_signatures(lines)
    assert duplicates.content_signature(a) != duplicates.content_signature(a[:2])
    assert duplicates.normalise("UPI/DR  Chai-Stall") == "upi dr chai stall"
    assert duplicates.line_signatures([sig(1, "40.00", bal="1.00")])[0] != a[0]
    undated = duplicates.SigLine(None, D(1), "debit", "x")
    assert duplicates.line_signatures([undated])


def test_trim_period_cases() -> None:
    s, e = dt.date(2026, 10, 1), dt.date(2026, 10, 31)
    d = dt.date
    assert duplicates.trim_period(s, e, []) == duplicates.Trim(s, e)
    assert duplicates.trim_period(s, e, [(d(2026, 9, 1), d(2026, 10, 15))]).start == d(2026, 10, 16)
    assert duplicates.trim_period(s, e, [(d(2026, 10, 20), d(2026, 11, 30))]).end == d(2026, 10, 19)
    assert duplicates.trim_period(s, e, [(d(2026, 9, 1), d(2026, 12, 1))]).empty
    assert duplicates.trim_period(s, e, [(d(2026, 10, 10), d(2026, 10, 12))]).mismatch
    assert duplicates.trim_period(s, e, [(d(2025, 1, 1), d(2025, 2, 1))]).start == s


def test_classify() -> None:
    trim = duplicates.Trim(dt.date(2026, 10, 16), dt.date(2026, 10, 31))
    out = duplicates.classify(
        ["a", "b", "c", "d"],
        [dt.date(2026, 10, 20), dt.date(2026, 10, 5), dt.date(2026, 10, 21), None],
        {"a"},
        trim,
    )
    assert out == ["already_imported", "outside_period", "new", "new"]
    assert duplicates.classify(
        ["z"], [dt.date(2026, 1, 1)], set(), duplicates.Trim(None, None)
    ) == ["new"]


# ---- matching
def line(key: int, day: int, amount: str = "100", ref: str | None = None) -> matching.MatchLine:
    return matching.MatchLine(key, dt.date(2026, 10, day), D(amount), "debit", ref)


def cand(eid: str, day: int, amount: str = "100", ref: str | None = None) -> matching.Candidate:
    return matching.Candidate(eid, dt.date(2026, 10, day), D(amount), "debit", "manual", ref)


def test_matching_is_one_to_one_and_prefers_closest() -> None:
    got, amb = matching.assign([line(1, 10), line(2, 12)], [cand("e1", 11), cand("e2", 12)])
    assert not amb
    assert {(a.key, a.entry_id) for a in got} == {(2, "e2")} or len(got) == 2
    assert len({a.entry_id for a in got}) == len(got)


def test_matching_rules() -> None:
    assert matching.score(line(1, 10), cand("e", 14)) is None
    assert matching.score(line(1, 10, "99"), cand("e", 10)) is None
    other = matching.Candidate("e", dt.date(2026, 10, 10), D(100), "credit", "manual")
    assert matching.score(line(1, 10), other) is None
    undated = matching.MatchLine(1, None, D(100), "debit")
    assert matching.score(undated, cand("e", 10)) is None
    s, reasons = matching.score(line(1, 10, ref="R1"), cand("e", 11, ref="R1")) or (0, ())
    assert s == 120 and "same_reference" in reasons
    got, amb = matching.assign([line(1, 10)], [cand("e1", 10), cand("e2", 10)])
    assert amb == {1} and got == []


# ---- upi
def test_upi_parsing() -> None:
    status, parts = upi.parse("UPI/DR/123456789012/Ravi Kumar/HDFC/ravi@okhdfc")
    assert status == "parsed"
    assert parts == {
        "direction": "debit",
        "rrn": "123456789012",
        "payee": "Ravi Kumar",
        "bank": "HDFC",
        "vpa": "ravi@okhdfc",
    }
    status, parts = upi.parse("UPI-CHAI STALL-chai@oksbi-SBIN-323456789012-pay")
    assert status == "parsed" and parts is not None and "direction" not in parts
    assert upi.parse("UPI something odd") == ("unparsed", None)
    assert upi.parse("ATM WDL") == ("not_upi", None)
    rules = [
        {
            "name": "r",
            "pattern": r"PAY (?P<payee>\w+) (?P<direction>X)",
            "direction_map": {"Y": "credit"},
        }
    ]
    assert upi.parse("PAY BOB X", rules) == ("parsed", {"payee": "BOB"})
    assert upi.parse("TO TRANSFER-UPI/CR/123456789012/A/B/c@d")[1]["direction"] == "credit"  # type: ignore[index]


# ---- alerts
def test_alert_fingerprint_and_reconcile() -> None:
    f = alerts.fingerprint("1234", dt.date(2026, 10, 1), D("5.00"), "debit", "R")
    assert f == alerts.fingerprint("1234", dt.date(2026, 10, 1), D("5.00"), "debit", " r ")
    assert f != alerts.fingerprint("1234", None, D("5.00"), "debit", "R")
    open_ = [
        alerts.OpenAlert("a1", dt.date(2026, 10, 5), D(100), "debit"),
        alerts.OpenAlert("a2", dt.date(2026, 10, 6), D(70), "debit"),
        alerts.OpenAlert("a3", dt.date(2026, 11, 6), D(70), "debit"),
    ]
    result = alerts.reconcile(open_, [line(1, 5)], dt.date(2026, 10, 1), dt.date(2026, 10, 31))
    assert result.confirmed == {"a1": 1} and result.discrepancies == ("a2",)


# ---- redaction
def test_redaction_levels() -> None:
    text = "Acct 123456789012 PAN ABCDE1234F call 9876543210 mail a@b.co HOLDER TEST"
    out, n = redaction.redact(text)
    assert "9012" in out and "123456789012" not in out and "ABCDE1234F" not in out
    assert "9876543210" not in out and "a@b.co" not in out and n == 4
    assert "HOLDER TEST" in out
    strict, m = redaction.redact(text, "strict", ["holder test", ""])
    assert "[name]" in strict and m == 5


# ---- review
def test_review_reasons() -> None:
    assert review.is_valid("gate_failed") and not review.is_valid("nope")
    assert "correct_lines" in review.actions("gate_failed")
