"""Fake channel providers and ports for tests (F08 plan T018)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from decimal import Decimal

from pfm.notifications.application import ports
from pfm.notifications.domain.provider import SendContext, SendResult
from pfm.obligations.application import ports as ob_ports


@dataclass
class FakeProvider:
    """Records every send. `fail` is a list of error classes to return, one per call, then ok."""

    sent: list[SendContext] = field(default_factory=list)
    fail: list[str] = field(default_factory=list)

    def send(self, ctx: SendContext) -> SendResult:
        self.sent.append(ctx)
        if self.fail:
            return SendResult(False, self.fail.pop(0))
        return SendResult(True)

    @property
    def bodies(self) -> list[str]:
        return [c.message.body for c in self.sent]

    def verification_code(self) -> str:
        """The code in the latest verification message (the only place it ever travels)."""
        body = next(c.message.body for c in reversed(self.sent) if c.purpose == "verification")
        return body.split("code is ")[1].split(".")[0]


@contextmanager
def providers(**fakes: FakeProvider) -> Iterator[dict[str, FakeProvider]]:
    """Swap the registered providers for fakes and restore them afterwards."""
    before = dict(ports._providers)
    for channel, fake in fakes.items():
        ports.register_provider(channel, fake)
    try:
        yield dict(fakes)
    finally:
        ports._providers.clear()
        ports._providers.update(before)


class FakeBalances:
    """AccountBalances port: balances set by the test."""

    def __init__(self) -> None:
        self.rows: dict[uuid.UUID, tuple[Decimal | None, dt.date | None]] = {}

    def set(self, account_id: uuid.UUID, balance: Decimal | None, as_of: dt.date | None) -> None:
        self.rows[account_id] = (balance, as_of)

    def balance_as_of(self, account_id: uuid.UUID, day: dt.date) -> ob_ports.BalanceInfo:
        balance, as_of = self.rows.get(account_id, (None, None))
        return ob_ports.BalanceInfo(balance, as_of)


@contextmanager
def balances(fake: FakeBalances) -> Iterator[FakeBalances]:
    previous = ob_ports.balances()
    ob_ports.set_balances(fake)
    try:
        yield fake
    finally:
        ob_ports.set_balances(previous)


class FakeProposals:
    """RecurringProposalFeed port: proposals set by the test."""

    def __init__(self, rows: list[ob_ports.RecurringProposal] | None = None) -> None:
        self.rows = {p.id: p for p in rows or []}

    def get(self, proposal_id: uuid.UUID) -> ob_ports.RecurringProposal | None:
        return self.rows.get(proposal_id)


@contextmanager
def proposals(fake: FakeProposals) -> Iterator[FakeProposals]:
    previous = ob_ports.proposals()
    ob_ports.set_proposals(fake)
    try:
        yield fake
    finally:
        ob_ports.set_proposals(previous)
