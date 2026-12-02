"""T100/T101: version-chain rules (pure) and chain properties."""

from __future__ import annotations

from pfm.documents.domain import versions as v


def test_cycles_and_self_replacement_are_refused() -> None:
    chain = {"b": "a", "c": "b", "a": None}
    assert v.would_cycle("a", "a", chain)
    assert v.would_cycle("a", "c", chain)  # the oldest cannot replace the newest
    assert v.would_cycle("b", "c", chain)
    assert not v.would_cycle("d", "c", chain)
    assert not v.would_cycle("x", "y", {})


def test_chains_are_ordered_and_binned_members_skipped() -> None:
    chain = {"b": "a", "c": "b"}
    assert v.chain_containing("b", chain) == ["a", "b", "c"]
    assert v.chain_containing("a", chain) == ["a", "b", "c"]
    assert v.chain_containing("c", chain, frozenset({"b"})) == ["a", "c"]
    assert v.chain_containing("solo", chain) == ["solo"]
    assert v.head("a", chain) == "c" and v.successor_of("c", chain) is None


def test_bridging_on_purge_keeps_the_chain_linear() -> None:
    chain = {"b": "a", "c": "b"}
    bridged = v.bridge_on_purge("b", chain)
    assert bridged == {"c": "a"} and v.chain_containing("c", bridged) == ["a", "c"]
    assert v.bridge_on_purge("c", chain) == {"b": "a"}
    assert v.bridge_on_purge("a", chain) == {"b": None, "c": "b"} or v.bridge_on_purge(
        "a", chain
    ) == {"c": "b", "b": None}
    assert v.bridge_on_purge("zzz", chain) == chain
