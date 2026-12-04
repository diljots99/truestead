"""Portfolio and holding read services: cost, value, gain, unvalued and stale (FR-012..FR-018).

Cost and value are always two separate figures. A holding with no usable value is listed as
unvalued and left out of every value and gain total; nothing is shown as zero. Everything is
computed on read from the transactions, the price store and the stated values.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from pfm.common.shares import Share, my_pct
from pfm.identity.application.membership import Actor
from pfm.investments.application import holdings as holdings_service
from pfm.investments.application import ports, prices, shares
from pfm.investments.application import transactions as txns
from pfm.investments.domain import metals
from pfm.investments.domain import valuation as val
from pfm.investments.domain import valuation_rules as rules
from pfm.investments.domain.lots import Position, money4
from pfm.investments.domain.replay import replay
from pfm.investments.domain.valuation import UNVALUED, Valuation, money2
from pfm.investments.infrastructure.models import (
    AllocationSplit,
    AssetClassMap,
    Holding,
    Instrument,
    InvestmentSettings,
    InvestmentTransaction,
    MetalItem,
    StatedValue,
)
from pfm.ledger.application import investments_port as ledger

UNIT_KINDS = {
    "mutual_fund",
    "stock",
    "etf",
    "sgb",
    "digital_metal",
    "nps",
    "bond",
    "reit_invit",
    "crypto",
    "foreign_stock_etf",
}
KIND_CLASS = {
    "stock": "equity",
    "etf": "equity",
    "foreign_stock_etf": "equity",
    "sgb": "gold",
    "epf": "retirement",
    "ppf": "retirement",
    "nps": "retirement",
    "bond": "debt",
    "reit_invit": "reit_invit",
    "crypto": "crypto",
    "p2p": "debt",
    "post_office": "debt",
    "unlisted_share": "equity",
    "other_manual": "other",
}


@dataclass
class HoldingView:
    holding: Holding
    quantity: Decimal | None
    cost: Decimal | None
    valuation: Valuation
    asset_class: str
    class_note: str = ""
    value_inr: Decimal | None = None
    cost_inr: Decimal | None = None
    pledged: bool = False
    extras: dict[str, Any] = field(default_factory=dict)

    @property
    def gain(self) -> Decimal | None:
        if self.valuation.amount is None or self.cost is None:
            return None
        return self.valuation.amount - self.cost


def settings_for_tenant() -> InvestmentSettings:
    row = InvestmentSettings.objects.first()
    return row or InvestmentSettings.objects.create()  # type: ignore[no-any-return]


def asset_class(
    holding: Holding, instrument: Instrument | None, metal: MetalItem | None
) -> tuple[str, str]:
    """(class, note). A hybrid fund stays hybrid until the owner splits it; an unmapped category
    goes to other with a note rather than a guess (R9)."""
    if holding.kind == "physical_metal":
        return (metal.metal if metal else "gold"), ""
    if holding.kind == "digital_metal":
        name = (instrument.official_category or instrument.name).lower() if instrument else ""
        return ("silver" if "silver" in name else "gold"), ""
    if instrument is not None and instrument.official_category:
        mapped = AssetClassMap.objects.filter(
            official_category=instrument.official_category
        ).first()
        if mapped is not None:
            return mapped.asset_class, ""
        if holding.kind in {"mutual_fund", "etf"}:
            return "other", "category not mapped"
    if holding.kind == "mutual_fund":
        return "other", "category not mapped"
    return KIND_CLASS.get(holding.kind, "other"), ""


def _cost(holding: Holding, position: Position, metal: MetalItem | None) -> Decimal | None:
    if holding.kind == "physical_metal":
        return metal.cost if metal else None
    if holding.kind in UNIT_KINDS:
        return position.cost
    return ledger.entry_account_balance(holding.ledger_account_id, None).amount


def _stated(holding: Holding, as_of: dt.date) -> list[val.StatedPoint]:
    return [
        val.StatedPoint(s.as_of, s.amount, s.source_kind, s.basis_note)
        for s in StatedValue.objects.filter(holding=holding, as_of__lte=as_of)
    ]


def _value(
    holding: Holding,
    position: Position,
    instrument: Instrument | None,
    metal: MetalItem | None,
    cost: Decimal | None,
    as_of: dt.date,
    stale_after: int,
    knowledge: dt.datetime | None,
) -> Valuation:
    calendar = prices.is_working_day_fn(as_of - dt.timedelta(days=60), as_of)
    stated = _stated(holding, as_of)
    kind = holding.kind
    if holding.state == "closed" and position.quantity == 0 and kind in UNIT_KINDS:
        return Valuation(Decimal("0.00"), val.DERIVED, "closed", as_of)
    if kind == "physical_metal":
        if metal is None or (metal.sold_at is not None and metal.sold_at <= as_of):
            return UNVALUED
        rates, newest = prices.bullion_rates(metal.metal, as_of)
        result = metals.metal_value(metal.weight_grams, metal.purity, rates, metal.purity_per_mille)
        if result.amount is None:
            return Valuation(None, val.UNKNOWN, note=result.note)
        return Valuation(
            money2(result.amount),
            val.DERIVED,
            "bullion rate",
            newest,
            note=result.note,
            stale=bool(newest and val.working_days_between(newest, as_of, calendar) > stale_after),
        )
    quantity = position.quantity if kind in UNIT_KINDS else None
    points = (
        prices.points_for(holding.instrument_id, as_of, knowledge) if kind in UNIT_KINDS else []
    )
    found = val.valuation(quantity, points, stated, as_of, calendar, stale_after)
    if found.known:
        return found
    if kind == "sgb" and quantity:
        rates, newest = prices.bullion_rates("gold", as_of)
        if "24K" in rates and newest:
            return Valuation(
                money2(quantity * rates["24K"]),
                val.DERIVED,
                "gold rate (24K)",
                newest,
                note="No traded price; valued on the gold rate for 24K.",
            )
    if kind == "digital_metal" and quantity:
        metal_name = (
            "silver"
            if (instrument and "silver" in (instrument.official_category or "").lower())
            else "gold"
        )
        rates, newest = prices.bullion_rates(metal_name, as_of)
        base = rates.get("24K") or rates.get("999")
        if base and newest:
            return Valuation(money2(quantity * base), val.DERIVED, "bullion rate", newest)
    if (
        kind == "bond"
        and instrument
        and instrument.face_value
        and instrument.interest_rate_pct
        and quantity
    ):
        last = instrument.issue_date or as_of
        return rules.bond_value(
            instrument.face_value, quantity, instrument.interest_rate_pct, last, as_of
        )
    if kind in {"unlisted_share", "other_manual"}:
        return rules.at_cost(cost, as_of)
    return found


def view_of(
    holding: Holding,
    as_of: dt.date,
    *,
    knowledge: dt.datetime | None = None,
    stale_after: int | None = None,
) -> HoldingView:
    instrument = (
        Instrument.objects.filter(id=holding.instrument_id).first()
        if holding.instrument_id
        else None
    )
    metal = MetalItem.objects.filter(holding=holding).first()
    rows = [r for r in InvestmentTransaction.objects.filter(holding=holding, trade_date__lte=as_of)]
    position = replay([txns.to_txn(r) for r in rows])
    cost = _cost(holding, position, metal)
    limit = stale_after if stale_after is not None else settings_for_tenant().stale_working_days
    valuation = _value(holding, position, instrument, metal, cost, as_of, limit, knowledge)
    cls, note = asset_class(holding, instrument, metal)
    view = HoldingView(
        holding,
        position.quantity if holding.kind in UNIT_KINDS else None,
        cost,
        valuation,
        cls,
        note,
    )
    if holding.currency != "INR":
        view.value_inr, view.cost_inr = _inr(holding, position, valuation, cost, as_of)
    else:
        view.value_inr, view.cost_inr = valuation.amount, cost
    return view


def _inr(
    holding: Holding, position: Position, valuation: Valuation, cost: Decimal | None, as_of: dt.date
) -> tuple[Decimal | None, Decimal | None]:
    port = ports.fx_rates()
    now_rate = port.rate_on(holding.currency, as_of)
    value = (
        None
        if valuation.amount is None or now_rate is None
        else money4(valuation.amount * now_rate)
    )
    total = Decimal(0)
    for lot in position.lots:
        rate = port.rate_on(holding.currency, lot.acquired_on)
        if rate is None:
            return value, None
        total += lot.cost * rate
    return value, money4(total)


def money_json(amount: Decimal | None, currency: str) -> dict[str, str] | None:
    return None if amount is None else {"amount": f"{amount:f}", "currency": currency}


def _metal(h: Holding) -> dict[str, Any]:
    """A physical metal holding's item id and whether it is pledged to a loan."""
    from pfm.investments.application import metals as metals_service
    from pfm.investments.infrastructure.models import MetalItem

    item = MetalItem.objects.filter(holding=h).first()
    if item is None:
        return {"metal_item_id": None, "pledged": False}
    return {"metal_item_id": str(item.id), "pledged": metals_service.is_pledged(item)}


def holding_json(view: HoldingView, as_of: dt.date) -> dict[str, Any]:
    h = view.holding
    v = view.valuation
    return {
        **(_metal(h) if h.kind == "physical_metal" else {"metal_item_id": None, "pledged": False}),
        "id": str(h.id),
        "kind": h.kind,
        "display_name": h.display_name,
        "state": h.state,
        "currency": h.currency,
        "instrument_id": str(h.instrument_id) if h.instrument_id else None,
        "last4": h.account_ref_last4,
        "foreign_asset": h.foreign_asset,
        "asset_class": view.asset_class,
        "asset_class_note": view.class_note,
        "quantity": None if view.quantity is None else f"{view.quantity.normalize():f}",
        "cost": money_json(view.cost, h.currency),
        "value": money_json(v.amount, h.currency),
        "gain": money_json(view.gain, h.currency),
        "value_status": v.status,
        "value_source": v.source,
        "value_date": v.value_date.isoformat() if v.value_date else None,
        "value_note": v.note,
        "stale": v.stale,
        "unvalued": v.amount is None,
        "value_inr": money_json(view.value_inr, "INR") if h.currency != "INR" else None,
        "cost_inr": money_json(view.cost_inr, "INR") if h.currency != "INR" else None,
        "as_of": as_of.isoformat(),
    }


def portfolio_summary(
    actor: Actor,
    as_of: dt.date,
    *,
    view: str = "responsibility",
    knowledge: dt.datetime | None = None,
) -> dict[str, Any]:
    """Totals in INR over valued holdings; cost and value stay separate; unvalued are listed."""
    views = [
        view_of(h, as_of, knowledge=knowledge) for h in holdings_service.visible_holdings(actor)
    ]
    valued = [v for v in views if v.valuation.amount is not None and v.value_inr is not None]
    unvalued = [v for v in views if v not in valued and v.holding.state == "active"]
    cost = sum((v.cost_inr for v in valued if v.cost_inr is not None), Decimal(0))
    value = sum((v.value_inr for v in valued if v.value_inr is not None), Decimal(0))
    comparable = [v for v in valued if v.cost_inr is not None]
    gain = sum(
        (
            v.value_inr - v.cost_inr
            for v in comparable
            if v.value_inr is not None and v.cost_inr is not None
        ),
        Decimal(0),
    )
    return {
        "as_of": as_of.isoformat(),
        "view": view,
        "holdings": [holding_json(v, as_of) for v in views],
        "total_cost": money_json(cost, "INR"),
        "total_value": money_json(value, "INR"),
        "total_gain": money_json(gain, "INR"),
        "valued_count": len(valued),
        "unvalued_count": len(unvalued),
        "unvalued": [
            {"id": str(v.holding.id), "display_name": v.holding.display_name} for v in unvalued
        ],
        "stale_count": sum(1 for v in views if v.valuation.stale),
        "calendar_last_updated": (u.isoformat() if (u := prices.calendar_last_updated()) else None),
        "label": (
            "Cost and value are separate figures. "
            "Value is computed from published prices and statements."
        ),
    }


def my_share(holding: Holding, viewer: uuid.UUID | None, basis: str, as_of: dt.date) -> Decimal:
    current: tuple[Share, ...] = shares.shares_for(holding, as_of)
    return my_pct(current, viewer, basis)


def splits_for(holding: Holding, as_of: dt.date) -> dict[str, Decimal]:
    rows = AllocationSplit.objects.filter(holding=holding, effective_from__lte=as_of)
    latest = max((r.effective_from for r in rows), default=None)
    return {r.asset_class: r.percent for r in rows if r.effective_from == latest}


def lots_json(holding: Holding, as_of: dt.date) -> list[dict[str, Any]]:
    rows = InvestmentTransaction.objects.filter(holding=holding, trade_date__lte=as_of)
    position = replay([txns.to_txn(r) for r in rows])
    return [
        {
            "origin_id": str(lot.origin_id),
            "acquired_on": lot.acquired_on.isoformat(),
            "original_units": f"{lot.original_units.normalize():f}",
            "remaining_units": f"{lot.units.normalize():f}",
            "cost": f"{lot.cost:f}",
            "unit_cost": f"{money4(lot.unit_cost):f}" if lot.units else None,
            "bonus": lot.bonus,
            "holding_period_days": lot.holding_period_days(as_of),
        }
        for lot in position.lots
    ]
