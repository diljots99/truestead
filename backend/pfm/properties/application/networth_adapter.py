"""Tenant security deposits as a net-worth contributor (F07 research R2; F19 FR-009).

A deposit held is money owed back to the tenant: a liability, never income. It is what was
received by the date less what was deducted, refunded or applied to arrears by then. The property
itself is the asset register's item, so it is not reported here.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from decimal import Decimal

from django.db.models import Sum

from pfm.common.networth_contract import (
    ChangeRef,
    CoverageDeclaration,
    Kind,
    UnknownReason,
    ValuedItem,
)
from pfm.common.networth_items import valued_item
from pfm.common.shares import Share
from pfm.properties.application import deposits, ports
from pfm.properties.infrastructure import models as m

ZERO = Decimal(0)
HUNDRED = Decimal(100)


def _shares(prop: m.ManagedProperty, day: dt.date) -> tuple[Share, ...]:
    """Legal holders from the asset register; who bears it from the property's income shares."""
    info = ports.asset().get_property_asset(prop.asset_id)
    legal = {h.person_id: h.percent for h in info.legal_holders} if info else {}
    found = (
        m.PropertyShareSet.objects.filter(property=prop, kind="income", effective_from__lte=day)
        .order_by("-effective_from")
        .first()
    )
    bears = (
        {uuid.UUID(s["person_id"]): Decimal(s["percent"]) for s in found.shares} if found else {}
    )
    bears = bears or legal or {prop.person_in_charge_id: HUNDRED}
    legal = legal or bears
    people = sorted(set(legal) | set(bears), key=str)
    return tuple(Share(p, legal.get(p, ZERO), bears.get(p, ZERO)) for p in people)


def _movements() -> dict[uuid.UUID, list[tuple[dt.date, Decimal]]]:
    """Per tenancy, the deposit money in (positive) and released (negative) by date."""
    found: dict[uuid.UUID, list[tuple[dt.date, Decimal]]] = {}
    events = (
        m.DepositEvent.objects.values("tenancy_id", "kind", "occurred_on")
        .annotate(total=Sum("amount"))
        .order_by()
    )
    for event in events:
        if event["kind"] == "received":
            signed = event["total"]
        elif event["kind"] in deposits.OUT_KINDS:
            signed = -event["total"]
        else:
            continue
        found.setdefault(event["tenancy_id"], []).append((event["occurred_on"], signed))
    return found


class PropertiesContributor:
    module = "properties"

    def positions(
        self,
        as_of_dates: Sequence[dt.date],
        scope_people: Sequence[uuid.UUID] | None,
        acting_person: uuid.UUID | None,
    ) -> dict[dt.date, list[ValuedItem]]:
        result: dict[dt.date, list[ValuedItem]] = {d: [] for d in as_of_dates}
        held = _movements()
        if not held or not as_of_dates:
            return result
        tenancies = m.Tenancy.objects.filter(id__in=list(held)).select_related("unit__property")
        for tenancy in tenancies.order_by("start_date", "id"):
            prop = tenancy.unit.property
            foreign = tenancy.currency != "INR"
            for day in as_of_dates:
                amount = sum((a for when, a in held[tenancy.id] if when <= day), ZERO)
                if amount <= 0:
                    continue
                split = _shares(prop, day)
                if acting_person is not None and not any(
                    s.person_id == acting_person for s in split
                ):
                    continue
                result[day].append(
                    valued_item(
                        module=self.module,
                        record_kind="tenancy_deposit",
                        record_id=tenancy.id,
                        kind=Kind.OTHER_PAYABLE,
                        label=f"Security deposit, {prop.name} {tenancy.unit.name}",
                        day=day,
                        value=None if foreign else amount,
                        unknown_reason=UnknownReason.NO_EXCHANGE_RATE if foreign else None,
                        shares=split,
                        viewer=acting_person,
                        valuation_source="deposit records",
                        fix_link="/property/deposits",
                    )
                )
        return result

    def changed_since(self, as_of: dt.date, since: dt.datetime) -> list[ChangeRef]:
        rows = m.DepositEvent.objects.filter(created_at__gt=since, occurred_on__lte=as_of)
        return [
            ChangeRef("deposit_event", str(e.id), e.occurred_on, e.created_at)
            for e in rows.order_by("created_at", "id")
        ]

    def coverage(self) -> CoverageDeclaration:
        return CoverageDeclaration(self.module, frozenset({Kind.OTHER_PAYABLE}))
