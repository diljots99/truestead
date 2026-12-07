"""Matching, differences and reading-check properties (T020, T039, T056, T081)."""

from __future__ import annotations

import dataclasses
import datetime as dt
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from pfm.credit.domain.differences import SnapAccount, Snapshot, diff_reports
from pfm.credit.domain.matching import AccountFacts, Candidate, match_account
from pfm.credit.domain.reading_check import reading_check
from pfm.credit.domain.suggestions import SuggestionInputs, derive_suggestions
from pfm.credit.domain.utilisation import payment_to_threshold, utilisation
from tests.support.credit import sample_result

D = Decimal
last4 = st.text("0123456789", min_size=4, max_size=4)
day = st.dates(dt.date(2015, 1, 1), dt.date(2026, 1, 1))
amount = st.integers(10_000, 90_000_000).map(Decimal)
code = st.sampled_from(["HDFC", "ICICI", "SBI", "AXIS"])


def cand(i: int, c: str, k: str, l4: str, d: dt.date, a: Decimal) -> Candidate:
    return Candidate("loan", f"id-{i}", f"c{i}", c, k, l4, d, a)


@given(code, last4, day, amount)
def test_account_built_from_a_candidate_matches_it(c: str, l4: str, d: dt.date, a: Decimal) -> None:
    only = cand(1, c, "home_loan", l4, d, a)
    facts = AccountFacts(c, "home_loan", l4, d, a)
    result = match_account(facts, [only])
    assert result.state == "matched" and result.candidate == only


@given(code, last4, day, amount)
def test_no_candidate_is_never_matched(c: str, l4: str, d: dt.date, a: Decimal) -> None:
    assert match_account(AccountFacts(c, "home_loan", l4, d, a), []).state == "unknown"


@given(code, last4, day, amount, st.permutations([0, 1, 2]))
def test_a_tie_is_never_silent_and_order_does_not_matter(
    c: str, l4: str, d: dt.date, a: Decimal, order: list[int]
) -> None:
    twins = [cand(i, c, "home_loan", l4, d, a) for i in range(3)]
    facts = AccountFacts(c, "home_loan", l4, d, a)
    base = match_account(facts, twins)
    shuffled = match_account(facts, [twins[i] for i in order])
    assert base.state == "possible_match" and base.candidate is None
    assert shuffled == base


def test_weak_and_unresolved_evidence_cases() -> None:
    d = dt.date(2021, 3, 15)
    weak = cand(1, "HDFC", "home_loan", "1234", d + dt.timedelta(days=10), D("5000000"))
    facts = AccountFacts("HDFC", "home_loan", "1234", d, D("5050000"))
    assert match_account(facts, [weak]).state == "matched"  # last digits strong plus two weak
    other = cand(1, "HDFC", "home_loan", "9999", d + dt.timedelta(days=400), D("1"))
    assert match_account(facts, [other]).state == "unknown"
    masked = AccountFacts("HDFC", "home_loan", None, d, D("5000000"))
    full = cand(1, "HDFC", "home_loan", "1234", d, D("5000000"))
    assert match_account(masked, [full]).state == "matched"
    assert match_account(dataclasses.replace(masked, amount=None), [full]).state == "possible_match"
    unmapped = AccountFacts("HDFC", None, "1234", d, D("5000000"))
    assert match_account(unmapped, [full]).state == "possible_match"
    nameless = AccountFacts(None, "home_loan", "1234", d, D("5000000"))
    assert match_account(nameless, [full]).state == "possible_match"
    assert (
        match_account(dataclasses.replace(nameless, last4=None, open_date=None), [full]).state
        == "unknown"
    )
    far = cand(1, "HDFC", "home_loan", "1234", d + dt.timedelta(days=400), D("1"))
    assert match_account(facts, [far]).state == "possible_match"  # one strong point only


@given(st.integers(0, 2))
def test_a_dropped_account_is_always_caught(i: int) -> None:
    r = sample_result()
    kept = tuple(a for n, a in enumerate(r.accounts) if n != i)
    assert not reading_check(dataclasses.replace(r, accounts=kept)).passed


@given(st.integers(1, 9_000_000), st.integers(1, 9_000_000), st.integers(10, 90))
def test_payment_brings_utilisation_to_threshold_and_a_paisa_less_does_not(
    b: int, lim: int, pct: int
) -> None:
    balance, limit, threshold = D(b) / 100, D(lim) / 100, D(pct) / 100
    pay = payment_to_threshold(balance, limit, threshold)
    after = utilisation(balance - pay, limit)
    assert after is not None and after <= threshold
    if pay > 0:
        less = utilisation(balance - (pay - D("0.01")), limit)
        assert less is not None and less > threshold


def snap(keys: list[str], enq: set[str]) -> Snapshot:
    return Snapshot(
        700,
        tuple(SnapAccount(k, k, None, D(1), D(10), True, "normal", frozenset()) for k in keys),
        frozenset(enq),
        {e: e for e in enq},
    )


@given(st.sets(st.sampled_from("abcde")), st.sets(st.sampled_from("vwxyz")))
def test_diff_of_a_report_with_itself_is_empty(keys: set[str], enq: set[str]) -> None:
    s = snap(sorted(keys), enq)
    assert diff_reports(s, s) == []


@given(st.sets(st.sampled_from("abcde")), st.sets(st.sampled_from("abcde")))
def test_opened_and_closed_are_mirror_images(a: set[str], b: set[str]) -> None:
    fwd = diff_reports(snap(sorted(a), set()), snap(sorted(b), set()))
    back = diff_reports(snap(sorted(b), set()), snap(sorted(a), set()))
    assert {i.description for i in fwd if i.kind == "account_opened"} == {
        i.description.replace("no longer appears", "appears")
        for i in back
        if i.kind == "account_closed"
    } or len([i for i in fwd if i.kind == "account_opened"]) == len(
        [i for i in back if i.kind == "account_closed"]
    )


def test_diff_covers_every_change_kind_and_has_no_cause_field() -> None:
    old = Snapshot(
        700,
        (
            SnapAccount("a", "A", None, D(100), D(1000), True, "normal", frozenset()),
            SnapAccount("gone", "G", None, None, None, False, "normal", frozenset()),
        ),
        frozenset({"e1"}),
        {"e1": "Old Enq"},
    )
    new = Snapshot(
        720,
        (
            SnapAccount("a", "A", None, D(500), D(2000), True, "adverse", frozenset({"2026-10"})),
            SnapAccount("fresh", "F", None, None, None, False, "normal", frozenset()),
        ),
        frozenset({"e2"}),
        {"e2": "New Enq"},
    )
    kinds = {i.kind for i in diff_reports(old, new)}
    assert kinds == {
        "score_changed",
        "account_opened",
        "account_closed",
        "balance_changed",
        "limit_changed",
        "utilisation_changed",
        "new_late_payment",
        "new_adverse_status",
        "enquiry_added",
        "enquiry_dropped",
    }
    fields = {f.name for f in dataclasses.fields(diff_reports(old, new)[0])}
    assert not fields & {"cause", "reason", "because"}


def test_banned_content_never_appears_in_any_suggestion() -> None:
    import re

    from pfm.credit.domain import reference
    from pfm.credit.domain.suggestions import FlagFact, OpenDispute, RevolvingAccount

    inputs = SuggestionInputs(
        "cibil",
        dt.date(2020, 1, 1),
        dt.date(2026, 11, 30),
        "r1",
        revolving=(
            RevolvingAccount("k1", "Some Bank", D("90"), D("100"), "row 1"),
            RevolvingAccount("k2", "Other Bank", D("80"), D("100"), "row 2", dt.date(2026, 12, 5)),
        ),
        flags=(
            FlagFact(
                "1",
                "unknown_account",
                "k",
                {"lender": "L", "account_type": "T", "open_date": None},
                "open",
            ),
            FlagFact(
                "2",
                "unrecognised_enquiry",
                "e",
                {"lender": "L", "enquiry_date": "2026-01-01"},
                "open",
            ),
            FlagFact(
                "3",
                "late_payment",
                "k:2026-10",
                {"lender": "L", "month": "2026-10", "days_past_due": 30},
                "open",
            ),
            FlagFact("4", "adverse_status", "k", {"lender": "L", "status": "Settled"}, "open"),
            FlagFact("5", "overdue_amount", "k", {"lender": "L", "overdue": "50"}, "open"),
            FlagFact(
                "6",
                "balance_difference",
                "k",
                {
                    "lender": "L",
                    "report_balance": "10",
                    "platform_balance": "20",
                    "difference": "-10",
                },
                "open",
            ),
            FlagFact(
                "7",
                "balance_difference",
                "k2",
                {
                    "lender": "L",
                    "report_balance": "30",
                    "platform_balance": "20",
                    "difference": "10",
                },
                "open",
            ),
            FlagFact("8", "unknown_account", "k3", {"lender": "L"}, "cleared"),
        ),
        disputes=(
            OpenDispute("d1", "cibil", dt.date(2026, 1, 1), dt.date(2026, 1, 1)),
            OpenDispute("d2", "cibil", dt.date(2026, 11, 1), dt.date(2026, 11, 1)),
        ),
    )
    specs = derive_suggestions(inputs)
    assert {s.rule_id for s in specs} == set(reference.templates())
    banned = re.compile(
        r"will rise|boost|improve your score|increase your score|\bscore (?:by|of) \d", re.I
    )
    for s in specs:
        assert not banned.search(s.text)
    off = dataclasses.replace(inputs, rule_switches={"high_utilisation": False})
    assert not [s for s in derive_suggestions(off) if s.rule_id.startswith("high_utilisation")]
    assert (
        derive_suggestions(
            dataclasses.replace(
                inputs, revolving=(), flags=(), disputes=(), report_date=dt.date(2026, 11, 1)
            )
        )
        == []
    )
