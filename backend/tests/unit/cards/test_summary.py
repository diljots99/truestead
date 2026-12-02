from decimal import Decimal

from pfm.cards.domain import summary
from tests.unit.cards.conftest import figures


def test_identity_holds_when_figures_add_up():
    assert summary.check_identity(figures()) is None


def test_identity_fails_by_one_paisa():
    failure = summary.check_identity(figures(total_due="23460.01"))
    assert failure is not None
    assert failure.difference == Decimal("23460.01") - summary.computed_total(figures())
    assert failure.computed_total == summary.computed_total(figures())


def test_compare_lines_reports_only_differing_compared_kinds():
    mismatches = summary.compare_lines(
        {"fees": Decimal("100"), "taxes": Decimal("18"), "interest": Decimal("5")},
        {"fees": Decimal("100"), "taxes": Decimal("17.99")},
    )
    assert [(m.kind, m.summary_amount, m.lines_amount) for m in mismatches] == [
        ("taxes", Decimal("18"), Decimal("17.99"))
    ]
