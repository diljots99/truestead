from decimal import Decimal

from pfm.health.domain import scoring, summary
from pfm.health.domain.types import ALL_KEYS, Key, Outcome
from tests.unit.health.fakes import default_settings

D = Decimal


def outcomes(**metrics: str | None) -> list[Outcome]:
    return [
        Outcome(k, None if metrics.get(k.value) is None else D(metrics[k.value]), "ratio")  # type: ignore[arg-type]
        for k in ALL_KEYS
    ]


def test_total_from_unrounded_values() -> None:
    total = scoring.score(
        outcomes(savings="0.25", debt="0.2728", liquidity="3.2445", investments="0.73"),
        default_settings(),
    )
    assert total.status == "complete" and total.score_display == 83


def test_exactly_half_known_shows_a_score() -> None:
    total = scoring.score(outcomes(savings="0.25", debt="0.2"), default_settings())
    assert total.status == "partial" and total.known_weight == D(50) and total.score is not None


def test_just_under_half_has_no_score() -> None:
    total = scoring.score(outcomes(savings="0.25"), default_settings())
    assert total.status == "none" and total.score is None


def test_zero_weight_is_not_weighted_not_unknown() -> None:
    total = scoring.score(
        outcomes(savings="0.3", debt="0.2", liquidity="6", investments="1"), default_settings()
    )
    assert [s.status for s in total.components[4:]] == ["not_weighted"] * 4


def test_weakest_and_labels() -> None:
    total = scoring.score(
        outcomes(savings="0.3", debt="0.2", liquidity="1", investments="1"), default_settings()
    )
    assert summary.weakest(total) is Key.LIQUIDITY
    assert summary.completeness_label(total) is None
    partial = scoring.score(outcomes(savings="0.3", debt="0.2", liquidity="1"), default_settings())
    assert summary.completeness_label(partial) == "Partial — 75% of weight known"
    none = scoring.score(outcomes(), default_settings())
    assert summary.weakest(none) is None
    assert summary.completeness_label(none) == "No score — only 0% of weight known"


def test_display_contributions_sum_to_total_rounding() -> None:
    total = scoring.score(
        outcomes(savings="0.2501", debt="0.2728", liquidity="3.2445", investments="0.73"),
        default_settings(),
    )
    shown = scoring.display_contributions(total)
    assert sum(shown.values()) == scoring.round_half_up(total.score, 1)  # type: ignore[arg-type]
