"""The spec's worked examples through the pure pipeline, with fake ports (T020-T022, T036-T041)."""

from decimal import Decimal

import pytest

from pfm.health.application import compute as comp
from pfm.health.domain import scoring
from pfm.health.domain.types import Key, Reason
from tests.unit.health.fakes import default_settings, ports_for, query, scenario

D = Decimal


def run(name: str = "spec-worked-example", settings=None, q=None, **changes):  # type: ignore[no-untyped-def]
    data = scenario(name, **changes)
    return comp.compute(q or query(), settings or default_settings(), ports_for(data))


def by_key(c: comp.Computed) -> dict[Key, object]:
    return {s.key: s for s in c.total.components}


def test_spec_worked_example() -> None:
    c = run()
    s = by_key(c)
    assert round(s[Key.SAVINGS].score, 1) == D("87.5")  # type: ignore[attr-defined]
    assert round(s[Key.DEBT].score, 1) == D("81.8")  # type: ignore[attr-defined]
    assert round(s[Key.LIQUIDITY].score, 1) == D("63.3")  # type: ignore[attr-defined]
    assert s[Key.INVESTMENTS].score == D(100)  # type: ignore[attr-defined]
    assert c.total.status == "complete" and c.total.score_display == 83
    assert not c.is_month_to_date
    shown = scoring.display_contributions(c.total)
    assert sum(shown.values()) == D("83.1")


def test_gaps_match_spec() -> None:
    c = run()
    assert c.gaps[Key.LIQUIDITY].change == D("300690.00")
    assert "₹3,00,690.00" in c.gaps[Key.LIQUIDITY].statement
    assert c.gaps[Key.DEBT].change == D("13115.00")
    assert Key.INVESTMENTS not in c.gaps


def test_investments_unknown_is_partial_not_zero() -> None:
    c = run("investments-unknown")
    inv = next(s for s in c.total.components if s.key is Key.INVESTMENTS)
    assert inv.status == "unknown" and inv.score is None and inv.contribution is None
    assert inv.outcome.unknown is Reason.NO_INVESTMENT_VALUATIONS
    assert c.total.status == "partial" and c.total.known_weight == D(75)
    assert c.total.score_display == 78


def test_three_unknown_gives_no_score() -> None:
    c = run("three-unknown")
    assert c.total.status == "none" and c.total.score is None and c.total.score_display is None
    known = [s for s in c.total.components if s.status == "known"]
    assert [s.key for s in known] == [Key.LIQUIDITY]
    assert scoring.display_contributions(c.total) == {}


def test_zero_income_makes_savings_and_debt_unknown() -> None:
    c = run("zero-income")
    s = {x.key: x for x in c.total.components}
    assert s[Key.SAVINGS].outcome.unknown is Reason.NO_INCOME
    assert s[Key.DEBT].outcome.unknown is Reason.NO_INCOME
    assert c.total.status == "partial"


def test_stale_account_labels_without_changing_score() -> None:
    fresh, stale = run(), run("stale-account")
    assert stale.total.score == fresh.total.score
    s = {x.key: x for x in stale.total.components}
    assert [a.name for a in s[Key.SAVINGS].outcome.stale] == ["Sample savings account"]
    assert not s[Key.INVESTMENTS].outcome.stale


def test_no_essential_marking_uses_all_expenses_and_says_so() -> None:
    c = run(essential_avg=None)
    liq = next(s for s in c.total.components if s.key is Key.LIQUIDITY)
    assert "all_expenses_used" in liq.outcome.notes
    spend = next(i for i in liq.outcome.inputs if i.key == "essential_spend_avg")
    assert spend.value == D(135000)


def test_unknown_loan_emi_makes_debt_and_liquidity_unknown() -> None:
    c = run(unknown_loans=1)
    s = {x.key: x for x in c.total.components}
    assert s[Key.DEBT].outcome.unknown is Reason.LOAN_EMI_UNKNOWN
    assert s[Key.LIQUIDITY].outcome.unknown is Reason.LOAN_EMI_UNKNOWN


def test_no_emis_is_zero_percent_debt() -> None:
    c = run(emi_monthly="0")
    debt = next(s for s in c.total.components if s.key is Key.DEBT)
    assert debt.outcome.metric == 0 and debt.score == D(100)


def test_negative_savings_scores_zero() -> None:
    c = run(
        months={m: {"income": "100", "expenses": "150"} for m in ("2026-09", "2026-10", "2026-11")}
    )
    sav = next(s for s in c.total.components if s.key is Key.SAVINGS)
    assert sav.outcome.metric < 0 and sav.score == 0 and sav.status == "known"


def test_notes_and_unvalued_items() -> None:
    months = {
        m: {"income": "100", "expenses": "50", "uncategorised": "5"}
        for m in ("2026-09", "2026-10", "2026-11")
    }
    c = run(months=months, unvalued_items=1, uncovered_types=["vehicles"], held_by_other=True)
    s = {x.key: x for x in c.total.components}
    assert "uncategorised_present" in s[Key.SAVINGS].outcome.notes
    assert "unvalued_items_left_out" in s[Key.LIQUIDITY].outcome.notes
    assert "asset_types_not_covered" in s[Key.INVESTMENTS].outcome.notes
    assert any(i.held_by_other for i in s[Key.INVESTMENTS].outcome.inputs)


def test_no_assets_and_zero_costs() -> None:
    c = run(total_assets="0", investments="0", essential_avg="0", emi_monthly="0", months={})
    s = {x.key: x for x in c.total.components}
    assert s[Key.INVESTMENTS].outcome.unknown is Reason.NO_ASSETS
    assert s[Key.LIQUIDITY].outcome.unknown is Reason.NO_INCOME


def test_optional_components_scored_when_weighted() -> None:
    weights = {
        "savings": 20,
        "debt": 20,
        "liquidity": 20,
        "investments": 20,
        "credit_utilisation": 20,
    }
    c = run(
        settings=default_settings(**weights),
        utilisation={"used": "20", "limit": "100"},
        insurance={"cover": "50", "target": "100"},
        credit_score={"score": "800", "report_date": "2026-10-01"},
        goals={"on_track": 1, "active": 2},
    )
    s = {x.key: x for x in c.total.components}
    assert s[Key.CREDIT_UTILISATION].score == D(85)
    assert s[Key.INSURANCE_COVER].status == "not_weighted"
    assert s[Key.CREDIT_SCORE].outcome.metric == D(800)
    assert s[Key.GOAL_PROGRESS].outcome.metric == D("0.5")
    assert c.gaps[Key.CREDIT_UTILISATION].change == D("10.00")


def test_optional_unknown_cases() -> None:
    c = run()
    s = {x.key: x for x in c.total.components}
    for k in (Key.CREDIT_UTILISATION, Key.INSURANCE_COVER, Key.CREDIT_SCORE, Key.GOAL_PROGRESS):
        assert s[k].status == "not_weighted"
        assert s[k].outcome.unknown is Reason.PROVIDER_NOT_AVAILABLE
    bad = run(
        utilisation={"used": "1", "limit": "0"},
        insurance={"cover": "1", "target": "0"},
        credit_score={"score": "5", "min": "10", "max": "10", "report_date": "2025-01-01"},
        goals={"on_track": 0, "active": 0},
    )
    s = {x.key: x for x in bad.total.components}
    assert s[Key.CREDIT_UTILISATION].outcome.unknown is Reason.NO_ASSETS
    assert s[Key.INSURANCE_COVER].outcome.unknown is Reason.NO_TARGETS_SET
    assert s[Key.CREDIT_SCORE].outcome.unknown is Reason.NO_CREDIT_REPORT
    assert s[Key.GOAL_PROGRESS].outcome.unknown is Reason.NO_ACTIVE_GOALS


def test_old_credit_report_noted() -> None:
    c = run(credit_score={"score": "700", "report_date": "2025-01-01"})
    cs = next(s for s in c.total.components if s.key is Key.CREDIT_SCORE)
    assert "report_older_than_12_months" in cs.outcome.notes


def test_month_to_date_window_excludes_current_month() -> None:
    import datetime as dt

    q = query(as_of=dt.date(2026, 11, 15))
    assert comp.window_months(q.as_of) == ["2026-08", "2026-09", "2026-10"]
    assert comp.window_months(dt.date(2026, 11, 30)) == ["2026-09", "2026-10", "2026-11"]
    assert comp.window_months(dt.date(2026, 1, 15)) == ["2025-10", "2025-11", "2025-12"]
    c = run(q=q)
    assert c.is_month_to_date and c.window == (dt.date(2026, 8, 1), dt.date(2026, 10, 31))


@pytest.mark.parametrize("name", ["investments-unknown", "stale-account", "twelve-months"])
def test_scenarios_compute(name: str) -> None:
    assert run(name).total.status in {"complete", "partial"}
