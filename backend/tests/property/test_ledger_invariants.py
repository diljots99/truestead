"""T019: property-based ledger invariants (SC-002).

A Hypothesis state machine posts random balanced entries (including multi-part splits and
multi-currency entries), reverses and corrects them, and checks after every step that the ledger
balances per currency and that reversals restore prior balances. Floats are always refused.

Profiles: `ci` (200 examples) by default; `nightly` (>= 10,000 examples) with
`--hypothesis-profile=nightly`.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from decimal import Decimal

import pytest
from hypothesis import HealthCheck, settings
from hypothesis import strategies as st
from hypothesis.stateful import Bundle, RuleBasedStateMachine, invariant, rule

from pfm.common.money import Money
from pfm.ledger.domain.allocator import allocate
from pfm.ledger.domain.entries import EntryDraft, Line, Side, Unbalanced, reversal_lines

settings.register_profile(
    "ci", max_examples=200, stateful_step_count=30, suppress_health_check=[HealthCheck.too_slow]
)
settings.register_profile(
    "nightly",
    max_examples=10_000,
    stateful_step_count=50,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile("ci")

pytestmark = pytest.mark.property
ACCOUNTS = {cur: [uuid.uuid4() for _ in range(4)] for cur in ("INR", "USD")}
amounts = st.decimals(min_value=Decimal("0.01"), max_value=Decimal("9999999.99"), places=2)


class Ledger(RuleBasedStateMachine):
    entries = Bundle("entries")

    def __init__(self) -> None:
        super().__init__()
        self.balances: dict[tuple[uuid.UUID, str], Decimal] = defaultdict(Decimal)
        self.reversed: set[int] = set()
        self.posted: list[tuple[Line, ...]] = []

    def _apply(self, lines: tuple[Line, ...]) -> None:
        draft = EntryDraft(dt.date(2026, 11, 30), "x", "journal", lines)
        draft.validate()
        for line in lines:
            sign = 1 if line.side is Side.DEBIT else -1
            self.balances[(line.account_id, line.amount.currency)] += sign * line.amount.amount

    @rule(
        target=entries,
        amount=amounts,
        currency=st.sampled_from(["INR", "USD"]),
        parts=st.integers(min_value=1, max_value=5),
        data=st.data(),
    )
    def post_split(self, amount: Decimal, currency: str, parts: int, data: st.DataObject) -> int:
        accs = ACCOUNTS[currency]
        weights = data.draw(st.lists(st.integers(1, 100), min_size=parts, max_size=parts))
        split = allocate(Money(amount, currency), [Decimal(w) for w in weights])
        lines = [Line(accs[0], Side.CREDIT, Money(amount, currency), currency)]
        lines += [
            Line(accs[1 + i % 3], Side.DEBIT, p, currency)
            for i, p in enumerate(split.parts)
            if p.is_positive()
        ]
        if len(lines) < 2:
            lines.append(Line(accs[1], Side.DEBIT, Money(0, currency), currency))
            return -1  # an all-zero split is not postable; skip it
        self._apply(tuple(lines))
        self.posted.append(tuple(lines))
        return len(self.posted) - 1

    @rule(index=entries)
    def reverse(self, index: int) -> None:
        if index < 0 or index in self.reversed:
            return
        before = dict(self.balances)
        self._apply(reversal_lines(self.posted[index]))
        self._apply(self.posted[index])
        assert dict(self.balances) == before  # reversal then re-post restores balances
        self._apply(reversal_lines(self.posted[index]))
        self.reversed.add(index)

    @rule(amount=amounts, delta=amounts)
    def unbalanced_is_always_refused(self, amount: Decimal, delta: Decimal) -> None:
        accs = ACCOUNTS["INR"]
        lines = (
            Line(accs[0], Side.DEBIT, Money(amount + delta), "INR"),
            Line(accs[1], Side.CREDIT, Money(amount), "INR"),
        )
        with pytest.raises(Unbalanced):
            EntryDraft(dt.date(2026, 11, 30), "x", "journal", lines).validate()

    @rule(value=st.floats(allow_nan=True, allow_infinity=True))
    def floats_are_refused(self, value: float) -> None:
        with pytest.raises(TypeError):
            Money(value)

    @invariant()
    def ledger_balances_per_currency(self) -> None:
        for currency in ("INR", "USD"):
            total = sum((v for (_, cur), v in self.balances.items() if cur == currency), Decimal(0))
            assert total == 0


TestLedgerInvariants = Ledger.TestCase
