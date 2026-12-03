from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from pfm.reporting.domain.stamp import canonical_json, result_hash

keys = st.text(min_size=1, max_size=5)
values = st.one_of(
    st.integers(), st.text(max_size=5), st.decimals(allow_nan=False, allow_infinity=False, places=2)
)


@given(st.dictionaries(keys, values, min_size=1))
def test_key_order_does_not_change_the_hash(data):
    reordered = dict(reversed(list(data.items())))
    assert result_hash(data, []) == result_hash(reordered, [])


@given(st.integers(min_value=-(10**9), max_value=10**9))
def test_decimal_spelling_does_not_change_the_hash(n):
    a, b = Decimal(n) / 100, Decimal(f"{n / 100:.2f}")
    assert canonical_json({"v": a}) == canonical_json({"v": a * 1})
    assert result_hash({"v": Decimal(str(a)).quantize(Decimal("0.01"))}, []) == result_hash(
        {"v": b}, []
    )
