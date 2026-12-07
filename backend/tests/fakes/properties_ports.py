"""In-memory fakes for the ports properties uses (F15 assets, ledger, F10 obligations)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from decimal import Decimal

from pfm.properties.application import ports


@dataclass
class Fakes:
    assets: dict[uuid.UUID, ports.AssetInfo] = field(default_factory=dict)
    credits: dict[uuid.UUID, ports.CreditRef] = field(default_factory=dict)
    reclassified: list[tuple[uuid.UUID, str, list[tuple[str, Decimal]]]] = field(
        default_factory=list
    )
    reversed: list[uuid.UUID] = field(default_factory=list)
    deposits: list[tuple[uuid.UUID, Decimal]] = field(default_factory=list)
    settlements: list[ports.SettlementPosting] = field(default_factory=list)
    refunds: list[tuple[uuid.UUID, Decimal]] = field(default_factory=list)
    fail_reclassify: bool = False
    releases: list[tuple[uuid.UUID, Decimal]] = field(default_factory=list)
    lines: list[ports.PropertyLine] = field(default_factory=list)
    interest: Decimal = Decimal("0")
    valuation_value: ports.Valuation = field(
        default_factory=lambda: ports.Valuation(None, None, None, None)
    )

    # asset port
    def get_property_asset(self, asset_id: uuid.UUID) -> ports.AssetInfo | None:
        return self.assets.get(asset_id)

    # ledger port
    def get_credit(self, entry_id: uuid.UUID) -> ports.CreditRef | None:
        return self.credits.get(entry_id)

    def reclassify_credit(
        self,
        entry_id: uuid.UUID,
        template: str,
        property_id: uuid.UUID,
        unit_id: uuid.UUID,
        tenancy_id: uuid.UUID,
        parts: list[tuple[str, Decimal]],
    ) -> None:
        if self.fail_reclassify:
            raise RuntimeError("ledger refused")
        self.reclassified.append((entry_id, template, parts))

    def reverse_reclassification(self, entry_id: uuid.UUID) -> None:
        self.reversed.append(entry_id)

    def release_advance_rent(
        self, tenancy_id: uuid.UUID, amount: Decimal, on: dt.date
    ) -> uuid.UUID:
        self.releases.append((tenancy_id, amount))
        return uuid.uuid4()

    def post_deposit_received(
        self, tenancy_id: uuid.UUID, entry_id: uuid.UUID | None, amount: Decimal, on: dt.date
    ) -> uuid.UUID:
        self.deposits.append((tenancy_id, amount))
        return entry_id or uuid.uuid4()

    def post_deposit_settlement(self, posting: ports.SettlementPosting) -> uuid.UUID:
        self.settlements.append(posting)
        return uuid.uuid4()

    # obligation port
    def create_refund_obligation(
        self, tenancy_id: uuid.UUID, amount: Decimal, due_on: dt.date, currency: str
    ) -> uuid.UUID:
        self.refunds.append((tenancy_id, amount))
        return uuid.uuid4()

    # reporting port
    def property_lines(
        self, property_id: uuid.UUID, start: dt.date, end: dt.date
    ) -> list[ports.PropertyLine]:
        return [x for x in self.lines if start <= x.on <= end]

    def loan_interest(self, property_id: uuid.UUID, start: dt.date, end: dt.date) -> Decimal:
        return self.interest

    def valuation(self, asset_id: uuid.UUID, on: dt.date) -> ports.Valuation:
        return self.valuation_value

    def add_credit(self, account_id: uuid.UUID, amount: str, on: dt.date) -> uuid.UUID:
        entry = uuid.uuid4()
        self.credits[entry] = ports.CreditRef(
            entry, uuid.uuid4(), account_id, Decimal(amount), "INR", "UPI", on
        )
        return entry


@contextmanager
def bound() -> Iterator[Fakes]:
    fakes = Fakes()
    before = {n: ports._bound.get(n) for n in ("asset", "ledger", "obligations", "reporting")}
    for name in before:
        ports.bind(name, fakes)
    try:
        yield fakes
    finally:
        for name, old in before.items():
            ports.bind(name, old)
