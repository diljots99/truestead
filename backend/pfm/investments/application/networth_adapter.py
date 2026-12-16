"""Investments as a net-worth contributor (F07 research R2; F06).

Each holding at its valuation on the date, by the same rule the portfolio screen uses. A holding
with no price or stated value is Unknown, never zero and never its cost (except the kinds the
module itself values at cost).
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from typing import Any

from pfm.common.networth_contract import (
    INVESTMENT_KINDS,
    ChangeRef,
    CoverageDeclaration,
    FactStatus,
    Kind,
    UnknownReason,
    ValuedItem,
)
from pfm.common.networth_items import inr, valued_item
from pfm.common.shares import ShareVersion, shares_on
from pfm.identity.application.membership import reader_for
from pfm.investments.application import holdings as holdings_service
from pfm.investments.application import metals as metals_service
from pfm.investments.application import portfolio, ports, shares
from pfm.investments.infrastructure.models import (
    Holding,
    Instrument,
    InvestmentTransaction,
    MetalItem,
    StatedValue,
)

KIND_OF_HOLDING = {
    "mutual_fund": Kind.MUTUAL_FUND,
    "stock": Kind.STOCK,
    "etf": Kind.ETF,
    "sgb": Kind.SGB,
    "crypto": Kind.CRYPTO,
    "foreign_stock_etf": Kind.FOREIGN_HOLDING,
    "p2p": Kind.P2P_LENDING,
    "epf": Kind.EPF,
    "ppf": Kind.PPF,
    "nps": Kind.NPS,
    "digital_metal": Kind.GOLD_DIGITAL,
    "physical_metal": Kind.GOLD_PHYSICAL,
}
# kinds whose missing value is a missing price rather than a missing valuation
PRICED = {"mutual_fund", "stock", "etf", "sgb", "digital_metal", "crypto", "foreign_stock_etf"}
EVERY_KIND = frozenset(KIND_OF_HOLDING.values()) | {Kind.LIQUID_FUND, Kind.SILVER, Kind.OTHER_ASSET}


def _kind(holding: Holding, asset_class: str, category: str) -> Kind:
    if asset_class == "silver" and holding.kind in ("physical_metal", "digital_metal"):
        return Kind.SILVER
    if holding.kind == "mutual_fund" and "liquid" in category.lower():
        return Kind.LIQUID_FUND
    return KIND_OF_HOLDING.get(holding.kind, Kind.OTHER_ASSET)


def _first_recorded(rows: Sequence[Holding]) -> dict[uuid.UUID, dt.date]:
    """The first date anything is recorded about each holding, so earlier dates cost no reads."""
    found: dict[uuid.UUID, dt.date] = {}
    ids = [h.id for h in rows]
    dated = (
        InvestmentTransaction.objects.filter(holding_id__in=ids).values_list(
            "holding_id", "trade_date"
        ),
        StatedValue.objects.filter(holding_id__in=ids).values_list("holding_id", "as_of"),
        MetalItem.objects.filter(holding_id__in=ids).values_list("holding_id", "purchase_date"),
    )
    for source in dated:
        for holding_id, day in source:
            if day is not None and day < found.get(holding_id, dt.date.max):
                found[holding_id] = day
    return found


class InvestmentsContributor:
    module = "investments"

    def positions(
        self,
        as_of_dates: Sequence[dt.date],
        scope_people: Sequence[uuid.UUID] | None,
        acting_person: uuid.UUID | None,
    ) -> dict[dt.date, list[ValuedItem]]:
        result: dict[dt.date, list[ValuedItem]] = {d: [] for d in as_of_dates}
        rows = holdings_service.visible_holdings(reader_for(acting_person))
        if not rows or not as_of_dates:
            return result
        recorded = _first_recorded(rows)
        stale_after = portfolio.settings_for_tenant().stale_working_days
        instruments = {
            i.id: i
            for i in Instrument.objects.filter(
                id__in=[h.instrument_id for h in rows if h.instrument_id]
            )
        }
        for holding in rows:
            versions = shares.versions_of(holding)
            starts = [v.effective_from for v in versions]
            if holding.id in recorded:
                starts.append(recorded[holding.id])
            instrument = instruments.get(holding.instrument_id) if holding.instrument_id else None
            for day in as_of_dates:
                if starts and day < min(starts):
                    continue
                item = self._item(holding, instrument, versions, day, stale_after, acting_person)
                if item is not None:
                    result[day].append(item)
        return result

    def _item(
        self,
        holding: Holding,
        instrument: Instrument | None,
        versions: Sequence[ShareVersion],
        day: dt.date,
        stale_after: int,
        viewer: uuid.UUID | None,
    ) -> ValuedItem | None:
        metal = MetalItem.objects.filter(holding=holding).first()
        if metal is not None:
            if metal.sold_at is not None and metal.sold_at <= day:
                return None
            if metal.purchase_date is not None and metal.purchase_date > day:
                return None
        view = portfolio.view_of(holding, day, stale_after=stale_after)
        if view.quantity == 0:
            return None  # sold out, or not bought yet
        found = view.valuation
        value, reason = view.value_inr, None
        if holding.state == "closed" and not value:
            return None
        if found.amount is None:
            reason = (
                UnknownReason.NO_PUBLISHED_PRICE
                if holding.kind in PRICED
                else UnknownReason.NO_VALUATION
            )
            value = None
        elif value is None:
            reason = UnknownReason.NO_EXCHANGE_RATE
        category = (instrument.official_category or "") if instrument else ""
        kind = _kind(holding, view.asset_class, category)
        extra: dict[str, Any] = {}
        if value is not None:
            extra["fact_status"] = FactStatus(found.status)
            if holding.currency != "INR":
                extra["native_value"] = found.amount
                extra["native_currency"] = holding.currency
                extra["fx_rate"] = ports.fx_rates().rate_on(holding.currency, day)
                extra["fx_rate_date"] = day
        if kind in INVESTMENT_KINDS and view.cost_inr is not None:
            extra["cost_inr"] = inr(view.cost_inr)
        if holding.kind == "sgb" and instrument is not None:
            extra["maturity_date"] = instrument.maturity_date
        version = shares_on(versions, day) or (versions[0] if versions else None)
        name, last4 = holding.display_name, holding.account_ref_last4
        return valued_item(
            module=self.module,
            record_kind="holding",
            record_id=holding.id,
            kind=kind,
            label=f"{name} ····{last4}" if last4 else name,
            day=day,
            value=value,
            unknown_reason=reason,
            shares=version.shares if version else (),
            viewer=viewer,
            valuation_date=found.value_date,
            valuation_source=found.source or "",
            estimated=found.source == "owner estimate",
            pledged=metal is not None and metals_service.is_pledged(metal),
            fix_link=f"/investments/holdings/{holding.id}",
            **extra,
        )

    def changed_since(self, as_of: dt.date, since: dt.datetime) -> list[ChangeRef]:
        rows = StatedValue.objects.filter(created_at__gt=since, as_of__lte=as_of)
        return [
            ChangeRef("stated_value", str(s.id), s.as_of, s.created_at)
            for s in rows.order_by("created_at", "id")
        ]

    def coverage(self) -> CoverageDeclaration:
        return CoverageDeclaration(self.module, EVERY_KIND)
