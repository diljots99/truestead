"""T062: blind-token search is complete and sound; the tokeniser is stable."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pfm.documents.application import indexing
from pfm.documents.application.search import parse_query
from pfm.documents.domain import tokenise as t

pytestmark = pytest.mark.property
SETTINGS = settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])
WORD = st.text(
    alphabet=st.characters(categories=["Ll", "Lu", "Lo", "Nd", "Mn", "Mc"]), min_size=1, max_size=8
)


@given(words=st.lists(WORD, min_size=1, max_size=6))
@SETTINGS
def test_folding_is_idempotent_and_stable(words: list[str]) -> None:
    text = " ".join(words)
    once = [x.text for x in t.tokenise(text)]
    assert [x.text for x in t.tokenise(" ".join(once))] == once


@given(base=st.text(alphabet="0123456789", min_size=1, max_size=6))
@SETTINGS
def test_digit_variants_fold_together(base: str) -> None:
    for start in (0x0660, 0x06F0, 0x0966, 0x0A66):
        assert t.fold("".join(chr(start + int(d)) for d in base)) == base


@given(present=st.lists(WORD, min_size=1, max_size=5), absent=WORD, data=st.data())
@SETTINGS
def test_a_term_matches_a_vector_iff_its_word_is_in_the_text(
    present: list[str], absent: str, data: Any
) -> None:
    tenant = uuid.UUID(int=7)
    literal = indexing.build_literal(tenant, [], " ".join(present))
    folded = {x.text for x in t.tokenise(" ".join(present))}
    chosen = data.draw(st.sampled_from(sorted(folded))) if folded else None
    if chosen:
        assert f"'{indexing.blind(tenant, chosen)}'" in literal  # complete
    for word in {x.text for x in t.tokenise(absent)} - folded:
        assert f"'{indexing.blind(tenant, word)}'" not in literal  # sound


def test_phrase_queries_require_adjacency_in_the_query_shape() -> None:
    tenant = uuid.UUID(int=7)
    query = parse_query('"green tea" cup')
    assert query.terms == ["cup"] and query.phrases == [["green", "tea"]]
    text = query.tsquery(tenant)
    assert " <-> " in text and " & " in text


def test_a_different_tenant_key_gives_different_tokens() -> None:
    a, b = uuid.UUID(int=1), uuid.UUID(int=2)
    assert indexing.blind(a, "chai") != indexing.blind(b, "chai")
    assert indexing.build_literal(a, [], "chai") != indexing.build_literal(b, [], "chai")
