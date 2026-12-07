"""The ledger as the place rent, deposits and property lines are posted and read (F01)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.assets.application import valuations
from pfm.assets.infrastructure.models import Asset
from pfm.ledger.application import property_port as ledger
from pfm.properties.application import ports as p
from pfm.properties.application.audit import SYSTEM
from pfm.properties.application.errors import PortUnavailable
from pfm.properties.infrastructure import models as m


def _unit_property(tenancy_id: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID]:
    unit = m.Tenancy.objects.select_related("unit").get(id=tenancy_id).unit
    return unit.property_id, unit.id


class LedgerAdapter:
    def get_credit(self, entry_id: uuid.UUID) -> p.CreditRef | None:
        info = ledger.credit_info(entry_id)
        if info is None:
            return None
        return p.CreditRef(
            info.entry_id, info.line_id, info.account_id, info.amount, info.currency,
            info.narration, info.on,
        )  # fmt: skip

    def reclassify_credit(
        self,
        entry_id: uuid.UUID,
        template: str,
        property_id: uuid.UUID,
        unit_id: uuid.UUID,
        tenancy_id: uuid.UUID,
        parts: list[tuple[str, Decimal]],
    ) -> None:
        ledger.reclassify_credit(
            entry_id, template, property_id, unit_id, tenancy_id, parts, SYSTEM
        )

    def reverse_reclassification(self, entry_id: uuid.UUID) -> None:
        ledger.reverse_reclassification(entry_id, SYSTEM)

    def release_advance_rent(
        self, tenancy_id: uuid.UUID, amount: Decimal, on: dt.date
    ) -> uuid.UUID:
        property_id, unit_id = _unit_property(tenancy_id)
        return ledger.release_advance_rent(tenancy_id, property_id, unit_id, amount, on, SYSTEM)

    def post_deposit_received(
        self, tenancy_id: uuid.UUID, entry_id: uuid.UUID | None, amount: Decimal, on: dt.date
    ) -> uuid.UUID:
        if entry_id is None:
            raise PortUnavailable("Match the deposit to a posted credit first.")
        property_id, unit_id = _unit_property(tenancy_id)
        return ledger.post_deposit_received(entry_id, property_id, unit_id, tenancy_id, SYSTEM)

    def post_deposit_settlement(self, posting: p.SettlementPosting) -> uuid.UUID:
        return ledger.post_deposit_settlement(
            posting.tenancy_id, posting.property_id, posting.unit_id, posting.on,
            posting.currency, posting.cost_deductions, posting.arrears_deductions,
            posting.recharge_deductions, posting.refund, posting.shortfall,
            posting.refund_account_id, SYSTEM,
        )  # fmt: skip


class ReportingAdapter:
    def property_lines(
        self, property_id: uuid.UUID, start: dt.date, end: dt.date
    ) -> list[p.PropertyLine]:
        return [
            p.PropertyLine(x.entry_id, x.kind, x.category, x.amount, x.on, x.unit_id)
            for x in ledger.property_lines(property_id, start, end)
        ]

    def loan_interest(self, property_id: uuid.UUID, start: dt.date, end: dt.date) -> Decimal:
        return ledger.loan_interest(property_id, start, end)

    def valuation(self, asset_id: uuid.UUID, on: dt.date) -> p.Valuation:
        asset = Asset.objects.filter(id=asset_id).first()
        if asset is None:
            return p.Valuation(None, None, None, None)
        current = valuations.for_asset(asset, on)
        return p.Valuation(current.value, None, current.source, current.value_date)
