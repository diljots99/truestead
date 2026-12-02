"""T101: any sequence of supersede and unsupersede leaves every chain acyclic."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pfm.documents.domain import versions as v


@given(
    ops=st.lists(st.tuples(st.integers(0, 6), st.one_of(st.none(), st.integers(0, 6))), max_size=40)
)
@pytest.mark.property
def test_any_sequence_of_supersede_and_unsupersede_leaves_chains_acyclic(
    ops: list[tuple[int, int | None]],
) -> None:
    supersedes: dict[int, int | None] = {}
    for newer, older in ops:
        if older is None:
            supersedes.pop(newer, None)
            continue
        current = {**supersedes, newer: None}
        taken = any(o == older for n, o in supersedes.items() if n != newer)
        if not v.would_cycle(newer, older, current) and not taken:
            supersedes[newer] = older
    for start in range(7):
        seen = set()
        node: int | None = start
        while node is not None:
            assert node not in seen  # acyclic
            seen.add(node)
            node = supersedes.get(node)
    assert len(set(supersedes.values()) - {None}) == len(
        [x for x in supersedes.values() if x is not None]
    )
