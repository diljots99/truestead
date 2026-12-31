"""Cards as a net-worth contributor (F07 research R2; F19).

What is owed on each card, from the same reading the card screens use: billed, unbilled and EMI
principal not yet billed. A card in credit is money owed to the household, not a negative debt.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from decimal import Decimal

from pfm.accounts.application import card_port
from pfm.cards.application import owed
from pfm.cards.infrastructure.models import CardProfile
from pfm.common.networth_contract import (
    ChangeRef,
    CoverageDeclaration,
    FactStatus,
    Kind,
    UnknownReason,
    ValuedItem,
)
from pfm.common.networth_items import valued_item
from pfm.identity.application.membership import reader_for
from pfm.ledger.application import accounts_port

ZERO = Decimal(0)
# part -> (kind, label after the card's name)
PARTS = {
    "billed": (Kind.CARD_BILLED, "billed"),
    "unbilled": (Kind.CARD_UNBILLED, "unbilled"),
    "emi": (Kind.CARD_EMI_PRINCIPAL, "EMI principal"),
    "credit": (Kind.CARD_CREDIT_BALANCE, "credit balance"),
}
# (part, rupees or None when unknown, inferred)
Part = tuple[str, Decimal | None, bool]


class CardsContributor:
    module = "cards"

    def positions(
        self,
        as_of_dates: Sequence[dt.date],
        scope_people: Sequence[uuid.UUID] | None,
        acting_person: uuid.UUID | None,
    ) -> dict[dt.date, list[ValuedItem]]:
        result: dict[dt.date, list[ValuedItem]] = {d: [] for d in as_of_dates}
        cards = card_port.every_card()
        if acting_person is not None:
            actor = reader_for(acting_person)
            visible = {c.id for c in card_port.list_cards(actor, include_closed=True)}
            cards = [c for c in cards if c.id in visible]
        if not cards or not as_of_dates:
            return result
        profiles = {p.account_id: p for p in CardProfile.objects.all()}
        shares = card_port.shares_over([c.id for c in cards], as_of_dates)
        for card in cards:
            days = [
                d
                for d in as_of_dates
                if card.open_date <= d and (card.close_date is None or d <= card.close_date)
            ]
            if not days:
                continue
            amounts = self._amounts(card, profiles.get(card.id), days)
            name = f"{card.nickname} ····{card.last4}" if card.last4 else card.nickname
            for day in days:
                for part, value, inferred in amounts[day]:
                    kind, suffix = PARTS[part]
                    reason = None
                    if value is None:
                        reason = UnknownReason.UNKNOWN_OPENING_BALANCE
                    elif card.currency != "INR":
                        value, reason = None, UnknownReason.NO_EXCHANGE_RATE
                    result[day].append(
                        valued_item(
                            module=self.module,
                            record_kind="card",
                            record_id=card.id,
                            part=part,
                            kind=kind,
                            label=f"{name} ({suffix})",
                            day=day,
                            value=value,
                            unknown_reason=reason,
                            shares=shares.get((card.id, day), ()),
                            viewer=acting_person,
                            fact_status=FactStatus.INFERRED if inferred else FactStatus.DERIVED,
                            valuation_source="card ledger balance",
                            fix_link=f"/cards/{card.id}",
                        )
                    )
        return result

    @staticmethod
    def _amounts(
        card: card_port.CardAccount, profile: CardProfile | None, days: Sequence[dt.date]
    ) -> dict[dt.date, list[Part]]:
        """Per day, the non-zero parts of what is owed."""
        if not card.opening_balance_known:
            return {d: [("unbilled", None, False)] for d in days}
        # day -> (billed, unbilled, EMI principal, EMI is from plan memo)
        series: dict[dt.date, tuple[Decimal, Decimal, Decimal, bool]] = {}
        if profile is None:  # no card profile yet: the ledger balance is all there is
            balances = accounts_port.balance_series(card.ledger_account_id, days)
            series = {d: (ZERO, balances[d].amount, ZERO, False) for d in days}
        else:
            for day, o in owed.owed_series(profile, card, days).items():
                series[day] = (o.billed, o.unbilled, o.emi_unbilled, o.emi_derived)
        out: dict[dt.date, list[Part]] = {}
        for day, (billed, unbilled, emi, derived) in series.items():
            balance = billed + unbilled
            parts: list[Part] = []
            if balance < 0:
                parts.append(("credit", -balance, False))
            else:
                if billed > 0:
                    parts.append(("billed", billed, False))
                if unbilled > 0:
                    parts.append(("unbilled", unbilled, False))
            if emi > 0:
                parts.append(("emi", emi, derived))
            out[day] = parts
        return out

    def changed_since(self, as_of: dt.date, since: dt.datetime) -> list[ChangeRef]:
        return []  # card figures move only with ledger entries, which the dashboard already watches

    def coverage(self) -> CoverageDeclaration:
        return CoverageDeclaration(self.module, frozenset(kind for kind, _ in PARTS.values()))
