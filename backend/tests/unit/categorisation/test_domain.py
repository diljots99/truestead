"""F05 categorisation domain: normalisation, matching, confidence, splits, learning (T023-T026)."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from pfm.categorisation.domain import confidence, learning, matching, splits
from pfm.categorisation.domain import normalise as n
from pfm.categorisation.domain.matching import CompiledRule, Facts, InvalidConditions

CAT_A, CAT_B = uuid.uuid4(), uuid.uuid4()


def rule(conds, category=CAT_A, tier=1, pinned=None, **kw):  # type: ignore[no-untyped-def]
    return CompiledRule(
        uuid.uuid4(), "r", conds, category, tier, matching.specificity(conds), pinned, **kw
    )


def facts(**kw):  # type: ignore[no-untyped-def]
    base = {"amount": Decimal("100"), "direction": "debit"}
    base.update(kw)
    return Facts(**base)


def test_normalise_collapses_case_punctuation_and_suffixes() -> None:
    assert n.normalise("  Zomato,  Ltd. ") == "ZOMATO LTD"
    assert n.normalise_payee("Zomato Pvt Ltd 123") == "ZOMATO"
    assert n.normalise_vpa(" a@okhdfc ") == "A@OKHDFC"
    assert n.normalise("\uff41\uff42\uff43") == "ABC"
    assert n.normalise("shop@upi pay") == "SHOP@UPI PAY"


def test_whole_token_match_does_not_match_inside_a_longer_word() -> None:
    assert n.contains_tokens("PAID TO ZEPTO MARKET", "zepto")
    assert not n.contains_tokens("ZEPTOPAY", "zepto")
    assert not n.contains_tokens("anything", "")


def test_looks_like_vpa() -> None:
    assert n.looks_like_vpa("ravi@okaxis")
    assert not n.looks_like_vpa("ravi okaxis")


def test_specificity_scores() -> None:
    conds = [
        {"kind": "upi_id_equals", "value": "x@y"},
        {"kind": "payee_equals", "value": "A"},
        {"kind": "payee_contains", "value": "A"},
        {"kind": "narration_contains", "value": "two words"},
        {"kind": "account_is", "value": str(uuid.uuid4())},
        {"kind": "direction_is", "value": "debit"},
        {"kind": "amount_between", "min": "1", "max": "2"},
    ]
    assert matching.specificity(conds) == 100 + 80 + 50 + 32 + 15 + 5 + 25
    assert matching.specificity([{"kind": "amount_between", "min": "1", "max": None}]) == 15


@pytest.mark.parametrize(
    "bad",
    [
        None,
        [],
        [{"kind": "nope", "value": "x"}],
        [{"kind": "payee_equals", "value": "a"}, {"kind": "payee_equals", "value": "b"}],
        [{"kind": "payee_equals", "value": " "}],
        [{"kind": "direction_is", "value": "sideways"}],
        [{"kind": "amount_between"}],
        [{"kind": "amount_between", "min": "5", "max": "1"}],
    ],
)
def test_invalid_conditions_are_refused(bad) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InvalidConditions):
        matching.validate(bad)


def test_validate_normalises_amounts_and_allows_repeated_narration() -> None:
    out = matching.validate(
        [
            {"kind": "narration_contains", "value": "a"},
            {"kind": "narration_contains", "value": "b"},
            {"kind": "amount_between", "min": 1, "max": None},
        ]
    )
    assert out[2] == {"kind": "amount_between", "min": "1", "max": None}


def test_every_condition_kind_matches() -> None:
    acct = uuid.uuid4()
    f = facts(
        account_id=acct,
        narration="UPI TO ZEPTO",
        payee_names=("Zepto Pvt Ltd", "ZEPTO MARKET"),
        vpa="zepto@icici",
    )
    assert matching.condition_holds({"kind": "upi_id_equals", "value": "ZEPTO@ICICI"}, f)
    assert not matching.condition_holds({"kind": "upi_id_equals", "value": "x@y"}, facts())
    assert matching.condition_holds({"kind": "payee_equals", "value": "zepto"}, f)
    assert matching.condition_holds({"kind": "payee_contains", "value": "market"}, f)
    assert matching.condition_holds({"kind": "narration_contains", "value": "zepto"}, f)
    assert matching.condition_holds({"kind": "account_is", "value": str(acct)}, f)
    assert not matching.condition_holds({"kind": "account_is", "value": str(acct)}, facts())
    assert matching.condition_holds({"kind": "direction_is", "value": "debit"}, f)
    between = {"kind": "amount_between", "min": "50", "max": "150"}
    assert matching.condition_holds(between, f)
    assert not matching.condition_holds(between, facts(amount=Decimal("200")))
    assert not matching.condition_holds(between, facts(amount=Decimal("10")))
    assert matching.condition_holds({"kind": "amount_between", "min": None, "max": "150"}, f)


def test_owner_tier_beats_starter_even_when_starter_is_more_specific() -> None:
    owner = rule([{"kind": "direction_is", "value": "debit"}], CAT_A, tier=1)
    starter = rule([{"kind": "payee_equals", "value": "ZEPTO"}], CAT_B, tier=2)
    out = matching.resolve([starter, owner], facts(payee_names=("ZEPTO",)))
    assert out.winner is owner and not out.tied


def test_pinned_rank_beats_specificity_and_lower_rank_wins() -> None:
    specific = rule([{"kind": "payee_equals", "value": "A"}], CAT_A)
    pinned2 = rule([{"kind": "direction_is", "value": "debit"}], CAT_B, pinned=2)
    pinned1 = rule([{"kind": "direction_is", "value": "debit"}], CAT_A, pinned=1)
    f = facts(payee_names=("A",))
    assert matching.resolve([specific, pinned2], f).winner is pinned2
    assert matching.resolve([specific, pinned2, pinned1], f).winner is pinned1


def test_tie_with_different_categories_applies_nothing_and_lists_candidates() -> None:
    a = rule([{"kind": "payee_equals", "value": "A"}], CAT_A)
    b = rule([{"kind": "payee_equals", "value": "A"}], CAT_B)
    out = matching.resolve([a, b], facts(payee_names=("A",)))
    assert out.tied and out.winner is None and len(out.candidates) == 2


def test_tie_with_the_same_category_is_not_a_conflict_and_order_never_matters() -> None:
    a = rule([{"kind": "payee_equals", "value": "A"}], CAT_A)
    b = rule([{"kind": "payee_equals", "value": "A"}], CAT_A)
    f = facts(payee_names=("A",))
    first = matching.resolve([a, b], f).winner
    second = matching.resolve([b, a], f).winner
    assert first is second and first is not None


def test_no_match_resolves_to_nothing() -> None:
    out = matching.resolve([rule([{"kind": "payee_equals", "value": "A"}])], facts())
    assert out.winner is None and not out.tied


def test_confidence_mapping_is_fixed() -> None:
    assert {
        "high": Decimal("0.9500"),
        "medium": Decimal("0.7000"),
        "low": Decimal("0.4000"),
    } == confidence.NUMERIC
    assert confidence.numeric("high") == Decimal("0.9500")
    assert confidence.level_of(Decimal("0.96")) == "high"
    assert confidence.level_of(Decimal("0.7")) == "medium"
    assert confidence.level_of(Decimal("0.1")) == "low"
    assert confidence.cap_at_medium("high") == "medium"
    assert confidence.cap_at_medium("low") == "low"


def test_splits_by_percentage_amount_and_errors() -> None:
    parts = [{"category_id": "a", "percent": "60"}, {"category_id": "b", "percent": "40"}]
    out = splits.apply(parts, Decimal("100.01"))
    assert sum(Decimal(p["amount"]) for p in out) == Decimal("100.01")
    fixed = [{"category_id": "a", "amount": "30"}, {"category_id": "b", "amount": "70"}]
    assert [p["amount"] for p in splits.apply(fixed, Decimal("100"))] == ["30", "70"]
    with pytest.raises(splits.InvalidSplit):
        splits.apply(fixed, Decimal("99"))
    with pytest.raises(splits.InvalidSplit):
        splits.validate_parts(parts[:1])
    with pytest.raises(splits.InvalidSplit):
        splits.validate_parts(
            [{"category_id": "a", "percent": "50"}, {"category_id": "b", "amount": "5"}]
        )
    with pytest.raises(splits.InvalidSplit):
        splits.validate_parts([{"category_id": "a"}, {"category_id": "b"}])
    with pytest.raises(splits.InvalidSplit):
        splits.validate_parts(
            [{"category_id": "a", "percent": "50"}, {"category_id": "b", "percent": "40"}]
        )


H = learning.HistoryItem


def test_consistent_history_proposes_a_learned_rule() -> None:
    proposal, alts = learning.propose(CAT_A, Decimal(10), [H(CAT_A, Decimal(5))])
    assert proposal is not None and not proposal.conflict_flag and alts == []


def test_conflicting_history_offers_amount_band_and_majority_with_flag() -> None:
    history = [
        H(CAT_A, Decimal(10)),
        H(CAT_A, Decimal(12)),
        H(CAT_A, Decimal(13)),
        H(CAT_B, Decimal(500)),
    ]
    proposal, alts = learning.propose(CAT_B, Decimal(600), history)
    assert proposal is None
    assert any(a.amount_min == Decimal(500) and a.amount_max == Decimal(600) for a in alts)
    assert any(a.conflict_flag and a.category_id == CAT_A for a in alts)


def test_overlapping_bands_and_no_majority_offer_nothing() -> None:
    history = [H(CAT_A, Decimal(10)), H(CAT_A, Decimal(30)), H(CAT_B, Decimal(15))]
    proposal, alts = learning.propose(CAT_B, Decimal(25), history)
    assert proposal is None and alts == []
