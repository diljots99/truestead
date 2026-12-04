import datetime as dt
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pfm.health.application.snapshots import facts_hash
from pfm.health.domain.types import Input, Key, Outcome

pytestmark = pytest.mark.property


def outcome(values: list[Decimal]) -> list[Outcome]:
    inputs = tuple(
        Input(f"k{i}", "x", v, "inr", as_of=dt.date(2026, 1, 1)) for i, v in enumerate(values)
    )
    return [
        Outcome(
            Key.SAVINGS,
            Decimal(1),
            "ratio",
            inputs=inputs,
            window=(dt.date(2026, 1, 1), dt.date(2026, 3, 31)),
        )
    ]


@given(st.lists(st.decimals(0, 1000000, places=2), min_size=1, max_size=5))
def test_hash_is_stable_and_changes_with_a_value(values: list[Decimal]) -> None:
    assert facts_hash(outcome(values)) == facts_hash(outcome(list(values)))
    changed = [values[0] + 1, *values[1:]]
    assert facts_hash(outcome(values)) != facts_hash(outcome(changed))
    assert facts_hash(outcome([values[0], *values[1:]])) == facts_hash(outcome(values))


def test_unknown_reason_is_part_of_the_hash() -> None:
    from pfm.health.domain.types import Reason

    a = [Outcome(Key.DEBT, None, "ratio", unknown=Reason.NO_INCOME)]
    b = [Outcome(Key.DEBT, None, "ratio", unknown=Reason.LOAN_EMI_UNKNOWN)]
    assert facts_hash(a) != facts_hash(b)
