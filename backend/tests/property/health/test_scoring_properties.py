"""Hypothesis properties for the health scoring maths (T007, T036, T052, R14)."""

from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pfm.health.domain import attribution, bands, scoring
from pfm.health.domain.defaults import DEFAULT_BANDS
from pfm.health.domain.types import ALL_KEYS, LOWER_IS_BETTER, BandPoint, Key, Outcome
from tests.unit.health.fakes import default_settings

pytestmark = pytest.mark.property
metric = st.decimals(min_value=Decimal(-5), max_value=Decimal(2000), places=4)
key = st.sampled_from(list(ALL_KEYS))


@given(key, metric)
def test_score_is_within_0_100(k: Key, m: Decimal) -> None:
    assert 0 <= bands.score_for(DEFAULT_BANDS[k], m) <= 100


@given(key, metric, metric)
def test_monotonic_in_the_metric(k: Key, a: Decimal, b: Decimal) -> None:
    lo, hi = sorted((a, b))
    s_lo, s_hi = bands.score_for(DEFAULT_BANDS[k], lo), bands.score_for(DEFAULT_BANDS[k], hi)
    assert (s_lo >= s_hi) if k in LOWER_IS_BETTER else (s_lo <= s_hi)


@given(key)
def test_clamped_outside_and_exact_on_a_threshold(k: Key) -> None:
    pts = DEFAULT_BANDS[k]
    assert bands.score_for(pts, pts[0].threshold - 1) == pts[0].score
    assert bands.score_for(pts, pts[-1].threshold + 1) == pts[-1].score
    for p in pts:
        assert bands.score_for(pts, p.threshold) == p.score


@given(
    st.lists(
        st.tuples(st.decimals(0, 1000, places=2), st.decimals(0, 100, places=2)),
        min_size=2,
        max_size=6,
    )
)
def test_validated_random_bands_stay_in_range(raw: list[tuple[Decimal, Decimal]]) -> None:
    thresholds = sorted({t for t, _ in raw})
    if len(thresholds) < 2:
        return
    scores = sorted(s for _, s in raw)[: len(thresholds)]
    if len(scores) < len(thresholds):
        return
    pts = [BandPoint(t, s) for t, s in zip(thresholds, scores, strict=True)]
    bands.validate(Key.SAVINGS, pts)
    assert all(0 <= bands.score_for(pts, t + Decimal("0.5")) <= 100 for t in thresholds)


known_metrics = st.lists(st.one_of(st.none(), st.decimals(0, 10, places=3)), min_size=4, max_size=4)


@given(known_metrics)
def test_unknown_never_scores_zero_and_partial_keeps_proportions(ms: list[Decimal | None]) -> None:
    outs = [Outcome(k, ms[i] if i < 4 else None, "ratio") for i, k in enumerate(ALL_KEYS)]
    total = scoring.score(outs, default_settings())
    known = [s for s in total.components if s.status == "known"]
    for s in total.components:
        if s.outcome.metric is None and s.weight > 0:
            assert s.status == "unknown" and s.score is None and s.contribution is None
    assert total.known_weight == sum((s.weight for s in known), Decimal(0))
    if total.known_weight < 50:
        assert total.score is None and total.status == "none"
    else:
        assert total.score is not None
        assert abs(sum((s.effective_weight or 0 for s in known), Decimal(0)) - 100) < Decimal(
            "1e-20"
        )
        for a in known:
            for b in known:
                assert abs(
                    a.weight * (b.effective_weight or 0) - b.weight * (a.effective_weight or 0)
                ) < Decimal("1e-20")


@given(known_metrics)
def test_recomputation_with_equal_inputs_is_identical(ms: list[Decimal | None]) -> None:
    outs = [Outcome(k, ms[i] if i < 4 else None, "ratio") for i, k in enumerate(ALL_KEYS)]
    assert scoring.score(outs, default_settings()) == scoring.score(outs, default_settings())


@given(
    st.dictionaries(st.sampled_from(list("abcdefgh")), st.decimals(-30, 30, places=4), min_size=1),
    st.integers(-1, 1),
)
def test_change_attribution_sums_exactly(deltas: dict[str, Decimal], nudge: int) -> None:
    total = sum(deltas.values(), Decimal(0))
    change = int(total.to_integral_value(rounding="ROUND_FLOOR")) + (1 if total % 1 else 0) * (
        1 if nudge > 0 else 0
    )
    parts = attribution.split_change(deltas, change)
    assert sum(parts.values()) == change
