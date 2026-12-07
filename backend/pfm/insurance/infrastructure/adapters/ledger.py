"""Ledger adapter: the insurance LedgerPort over the ledger's public insurance_port."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.audit.application.services import SYSTEM
from pfm.insurance.application.ports import EntryView
from pfm.ledger.application import insurance_port as lp


def _view(info: lp.EntryInfo) -> EntryView:
    return EntryView(
        info.id, info.entry_date, info.description, info.amount, info.posted, info.kind
    )


class LedgerAdapter:
    def create_policy_asset_account(
        self, policy_id: uuid.UUID, name: str, holders: list[uuid.UUID]
    ) -> uuid.UUID:
        return lp.create_asset_account(name, policy_id, holders)

    def reclassify_to_policy_asset(self, entry_id: uuid.UUID, account_id: uuid.UUID) -> uuid.UUID:
        return lp.reclassify_expense_to_asset(entry_id, account_id, SYSTEM)

    def post_claim_receivable(self, claim_id: uuid.UUID, on: dt.date, amount: Decimal) -> uuid.UUID:
        return lp.post_claim("claim_receivable", on, "Claim filed with the insurer", amount, SYSTEM)

    def post_claim_settlement(
        self, claim_id: uuid.UUID, credit_entry_id: uuid.UUID, amount: Decimal, on: dt.date
    ) -> uuid.UUID:
        return lp.post_claim(
            "claim_settlement", on, "Claim settled by the insurer", amount, SYSTEM, credit_entry_id
        )

    def post_claim_writeback(self, claim_id: uuid.UUID, amount: Decimal, on: dt.date) -> uuid.UUID:
        return lp.post_claim("claim_writeback", on, "Part of a claim not paid", amount, SYSTEM)

    def post_policy_proceeds(
        self,
        policy_account_id: uuid.UUID,
        receiving_entry_id: uuid.UUID,
        cost: Decimal,
        proceeds: Decimal,
    ) -> list[uuid.UUID]:
        return lp.post_proceeds(policy_account_id, receiving_entry_id, cost, proceeds, SYSTEM)

    def get_entry(self, entry_id: uuid.UUID) -> EntryView | None:
        info = lp.entry_info(entry_id)
        return _view(info) if info else None

    def account_balance(self, account_id: uuid.UUID, as_of: dt.date) -> Decimal:
        return lp.account_balance(account_id, as_of)

    def candidate_entries(
        self, window: tuple[dt.date, dt.date], text: str, amount: Decimal, tolerance: Decimal
    ) -> list[EntryView]:
        found = []
        for info in lp.outgoing_candidates(*window):
            if abs(info.amount - amount) <= tolerance:
                found.append(_view(info))
        return found

    def close_account(self, account_id: uuid.UUID) -> None:
        lp.close_account(account_id)
