"""T053: where it went; difference causes never plugged into another line."""

from __future__ import annotations

from decimal import Decimal

from pfm.networth.domain.where_it_went import where_it_went

D = Decimal


def test_parts_and_difference() -> None:
    use = where_it_went(D("30000"), D("20000"), D("5000"), D("4000"), [])
    assert (use.net_invested, use.loan_principal_repaid, use.change_in_cash) == (
        D(20000),
        D(5000),
        D(4000),
    )
    assert use.difference == D("1000") and use.not_explained == D("1000")


def test_causes_reduce_what_is_not_explained_but_not_other_lines() -> None:
    use = where_it_went(
        D("30000"), D("20000"), None, D("4000"), [("EPF and NPS contributions", D("500"))]
    )
    assert use.difference == D("6000") and use.not_explained == D("5500")
    assert use.loan_principal_repaid is None
    assert use.change_in_cash == D(4000) and use.net_invested == D(20000)


def test_nothing_known_leaves_everything_as_difference() -> None:
    use = where_it_went(D("-100"), None, None, None, [])
    assert use.difference == D("-100") and use.not_explained == D("-100")
