"""Remaining domain branches: masking, utilisation suggestions, closed-but-open."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal as D

from pfm.credit.domain import flags, masking
from pfm.credit.domain import suggestions as sg
from tests.unit.credit.test_domain import TODAY, _acct, _kinds


def test_masking_branches() -> None:
    assert masking.mask_detail("name", "Asha Rao") == "A*** R**"
    assert masking.mask_detail("dob", "not a date") == "**/**/****"
    out = masking.mask_for_external(
        "PERSONAL DETAILS\nName\nACCOUNTS\nPAN ABCDE1234F and ABCDE1234F again"
    )
    assert out.count("\u2039PAN-1\u203a") == 2


def test_closed_reported_open_branches() -> None:
    plat = lambda close: flags.PlatformView({"kind": "loan", "id": "1"}, D("0"), True, close)  # noqa: E731
    base = dict(match_state="matched")
    for close in (None, TODAY):
        got = _kinds(flags.ReportView(TODAY, None, (_acct(platform=plat(close), **base),)))
        assert "closed_reported_open" not in got
    closed = _acct(platform=plat(dt.date(2026, 1, 1)), close_date=dt.date(2026, 1, 2), **base)
    assert "closed_reported_open" not in _kinds(flags.ReportView(TODAY, None, (closed,)))


def card(key: str, bal: str, lim: str) -> sg.RevolvingAccount:
    return sg.RevolvingAccount(key, "ICICI", D(bal), D(lim), "report row")


def test_utilisation_suggestions() -> None:
    low = sg.SuggestionInputs(
        "cibil", TODAY, TODAY, "r", revolving=(card("a", "10", "100"), card("b", "20", "100"))
    )
    assert sg.derive_suggestions(low) == [] or all(
        s.rule_id != "high_utilisation" for s in sg.derive_suggestions(low)
    )
    mixed = sg.SuggestionInputs(
        "cibil", TODAY, TODAY, "r", revolving=(card("a", "90", "100"), card("b", "5", "1000"))
    )
    rules = [s.rule_id for s in sg.derive_suggestions(mixed)]
    assert "high_utilisation" in rules and "high_utilisation_overall" not in rules
