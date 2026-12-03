import dataclasses
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pfm.cards.domain import summary
from tests.unit.cards.conftest import figures

pytestmark = pytest.mark.property
paisa = st.integers(min_value=1, max_value=10**9).map(lambda n: f"{n // 100}.{n % 100:02d}")
FIELDS = ["opening", "purchases", "emis_billed", "interest", "fees", "taxes", "payments_credits"]


@given(a=paisa, b=paisa, c=paisa, field=st.sampled_from(FIELDS), delta=st.integers(1, 10**6))
def test_any_single_field_change_breaks_the_identity(a, b, c, field, delta):
    good = figures(opening=a, purchases=b, fees=c)
    assert summary.check_identity(good) is None
    changed = dataclasses.replace(good, **{field: getattr(good, field) + Decimal(delta) / 100})
    failure = summary.check_identity(changed)
    assert failure is not None and failure.difference != 0
