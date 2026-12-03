"""T044: duplicate scoring."""

from __future__ import annotations

from decimal import Decimal as Dec

from pfm.obligations.domain.duplicates import Facts, is_probable, score, similarity, tokens


def facts(**over):
    base = dict(
        kind="bill",
        payee="City Power",
        amount=Dec(100),
        linked=None,
        watched_sender=None,
        consumer_index=None,
    )
    base.update(over)
    return Facts(**base)


def test_same_consumer_number_alone_is_probable_with_same_kind() -> None:
    a = facts(consumer_index=b"x", payee="Other")
    b = facts(consumer_index=b"x", payee="Different", amount=None)
    total, reasons = score(a, b)
    assert is_probable(total) and "Same consumer number" in reasons


def test_similar_name_kind_and_amount() -> None:
    _total, reasons = score(facts(), facts(payee="city power ltd"))
    assert "Similar payee name" in reasons and "Same amount" in reasons
    assert not is_probable(score(facts(), facts(payee="Water Board", amount=Dec(5)))[0])


def test_link_and_sender_signals_and_cap() -> None:
    a = facts(linked=("loan", "1"), watched_sender="Bills@x.in", consumer_index=b"z")
    total, reasons = score(a, a)
    assert total == Dec(1) and len(reasons) >= 5
    assert "Same sender of bill emails" in reasons and "Linked to the same record" in reasons


def test_similarity_edges() -> None:
    assert similarity("", "x") == 0
    assert tokens("A-b c") == {"a", "b", "c"}
