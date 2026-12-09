"""T058: pairing own-account transfers (research R8)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.accounts.domain import matching as m
from pfm.common.money import Money

D = dt.date
SETTINGS = m.MatchSettings(
    window_days=3, fee_tolerance_amount=Decimal("500"), fee_tolerance_pct=Decimal("1")
)
A, B, C = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()


def cand(
    account: uuid.UUID,
    day: int,
    amount: str,
    refs: tuple[str, ...] = (),
    desc: str = "",
    names: tuple[str, ...] = (),
    currency: str = "INR",
) -> m.Candidate:
    return m.Candidate(
        uuid.uuid4(),
        uuid.uuid4(),
        account,
        D(2026, 11, day),
        Money(amount, currency),
        frozenset(refs),
        desc,
        frozenset(names),
    )


def codes(p: m.Pairing) -> list[str]:
    return [r.code for r in p.reasons]


def test_equal_amounts_within_the_window_are_paired_with_their_reasons() -> None:
    p = m.pair(cand(A, 5, "10000"), cand(B, 6, "10000"), SETTINGS)
    assert p is not None and p.fee_difference is None
    assert codes(p) == ["same_amount", "days_apart"]
    assert p.reasons[1].value == "1"


def test_the_date_window_is_inclusive_and_works_in_either_direction() -> None:
    assert m.pair(cand(A, 5, "100"), cand(B, 8, "100"), SETTINGS) is not None
    assert m.pair(cand(A, 5, "100"), cand(B, 9, "100"), SETTINGS) is None
    assert m.pair(cand(A, 8, "100"), cand(B, 5, "100"), SETTINGS) is not None
    assert m.pair(cand(A, 5, "100"), cand(B, 5, "100"), m.MatchSettings(window_days=0)) is not None
    assert m.pair(cand(A, 5, "100"), cand(B, 6, "100"), m.MatchSettings(window_days=0)) is None


def test_the_same_account_or_a_different_currency_never_pairs() -> None:
    assert m.pair(cand(A, 5, "100"), cand(A, 5, "100"), SETTINGS) is None
    assert m.pair(cand(A, 5, "100"), cand(B, 5, "100", currency="USD"), SETTINGS) is None


def test_a_fee_is_allowed_up_to_the_lower_of_the_amount_and_percentage_limits() -> None:
    assert m.fee_limit(Money("10000"), SETTINGS) == Decimal("100")  # 1% is lower than 500
    assert m.fee_limit(Money("100000"), SETTINGS) == Decimal("500")  # 500 is lower than 1%
    near = m.pair(cand(A, 5, "10000"), cand(B, 5, "9900"), SETTINGS)
    assert near is not None and near.fee_difference == Money("100")
    assert codes(near)[0] == "fee_difference" and near.reasons[0].value == "100.00"
    assert m.pair(cand(A, 5, "10000"), cand(B, 5, "9899.99"), SETTINGS) is None
    assert m.pair(cand(A, 5, "100000"), cand(B, 5, "99500"), SETTINGS) is not None
    assert m.pair(cand(A, 5, "100000"), cand(B, 5, "99499"), SETTINGS) is None


def test_more_arriving_than_leaving_is_not_a_transfer() -> None:
    assert m.pair(cand(A, 5, "100"), cand(B, 5, "100.01"), SETTINGS) is None


def test_a_shared_reference_and_a_narration_naming_the_other_account_are_reasons() -> None:
    out = cand(A, 5, "500", refs=("X1", "412345678901"), desc="To HDFC Salary account")
    inflow = cand(B, 5, "500", refs=("412345678901",), names=("hdfc salary",))
    p = m.pair(out, inflow, SETTINGS)
    assert p is not None and codes(p) == [
        "same_amount",
        "days_apart",
        "same_reference",
        "narration_match",
    ]
    assert p.reasons[2].value == "412345678901" and p.reasons[3].value == "hdfc salary"
    back = m.pair(
        cand(A, 5, "500", names=("icici",)), cand(B, 5, "500", desc="from ICICI 1234"), SETTINGS
    )
    assert back is not None and "narration_match" in codes(back)
    assert m.narration_hit("paid to somebody", frozenset({"hdfc"})) is None
    assert m.narration_hit("anything", frozenset()) is None


def test_competing_candidates_are_all_reported_and_none_is_auto_linked() -> None:
    out = cand(A, 5, "5000", refs=("R1",))
    first, second = cand(B, 5, "5000", refs=("R1",)), cand(C, 6, "5000", refs=("R1",))
    decisions = m.decide(m.pair_all([out], [first, second], SETTINGS))
    assert len(decisions) == 2
    assert all(not d.auto_link and d.outflow_choices == 2 for d in decisions)
    assert all("sole_candidate" not in codes(d.pairing) for d in decisions)


def test_a_sole_pair_with_equal_amounts_and_the_same_reference_is_auto_linked() -> None:
    out, inflow = cand(A, 5, "5000", refs=("R1",)), cand(B, 6, "5000", refs=("R1", "R2"))
    [d] = m.decide(m.pair_all([out], [inflow], SETTINGS))
    assert d.auto_link and codes(d.pairing)[-1] == "sole_candidate"


def test_each_auto_link_condition_is_needed() -> None:
    same = m.pair_all([cand(A, 5, "5000", refs=("R1",))], [cand(B, 5, "5000")], SETTINGS)
    assert not m.decide(same)[0].auto_link  # no shared reference
    fee = m.pair_all(
        [cand(A, 5, "5000", refs=("R1",))], [cand(B, 5, "4990", refs=("R1",))], SETTINGS
    )
    assert not m.decide(fee)[0].auto_link  # amounts differ
    both = m.pair_all(
        [cand(A, 5, "5000", refs=("R1",)), cand(C, 5, "5000", refs=("R1",))],
        [cand(B, 5, "5000", refs=("R1",))],
        SETTINGS,
    )
    assert not any(d.auto_link for d in m.decide(both))  # the inflow has two possible senders
    assert m.auto_link_allowed(both[0], 1, 1)  # the same pair, if each side had no other choice


def test_pairings_come_back_in_a_stable_order() -> None:
    outs = [cand(A, 7, "100"), cand(A, 5, "100")]
    ins = [cand(B, 6, "100")]
    first = m.pair_all(outs, ins, SETTINGS)
    assert [p.outflow.date.day for p in first] == [5, 7]
    assert m.pair_all(list(reversed(outs)), ins, SETTINGS) == first


def test_a_upi_id_of_the_other_account_is_its_own_reason() -> None:
    out = cand(A, 5, "100")
    inn = cand(B, 5, "100")
    with_upi = m.Candidate(**{**out.__dict__, "upi_accounts": frozenset({B})})
    assert codes(m.pair(with_upi, inn, SETTINGS)) == ["same_amount", "days_apart", "own_upi_id"]  # type: ignore[arg-type]
    receiving = m.Candidate(**{**inn.__dict__, "upi_accounts": frozenset({A})})
    assert "own_upi_id" in codes(m.pair(out, receiving, SETTINGS))  # type: ignore[arg-type]
    unrelated = m.Candidate(**{**out.__dict__, "upi_accounts": frozenset({C})})
    assert "own_upi_id" not in codes(m.pair(unrelated, inn, SETTINGS))  # type: ignore[arg-type]
