"""Savings and unit-linked policies as a net-worth contributor (F07 research R2; F16 research).

A policy is worth its latest stated (surrender or fund) value on or before the date. With none it is
Unknown: premiums paid and the insurer's illustration are not its value. Matured, surrendered and
cancelled policies stop counting from that day.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from decimal import Decimal

from pfm.common.networth_contract import (
    ChangeRef,
    CoverageDeclaration,
    Kind,
    UnknownReason,
    ValuedItem,
)
from pfm.common.networth_items import valued_item
from pfm.common.shares import Share
from pfm.identity.application.membership import reader_for
from pfm.insurance.application import access, values
from pfm.insurance.domain import values as value_rules
from pfm.insurance.infrastructure.models import PolicyEvent, PolicyValue

ENDED = ("matured", "surrendered", "cancelled")
HUNDRED = Decimal(100)


class InsuranceContributor:
    module = "insurance"

    def positions(
        self,
        as_of_dates: Sequence[dt.date],
        scope_people: Sequence[uuid.UUID] | None,
        acting_person: uuid.UUID | None,
    ) -> dict[dt.date, list[ValuedItem]]:
        result: dict[dt.date, list[ValuedItem]] = {d: [] for d in as_of_dates}
        actor = reader_for(acting_person)
        shown = access.visibility_map(actor)  # a value is a detail: a narrower grant hides it
        policies = [
            p
            for p in access.visible_policies(actor)
            if p.treatment == "savings" and shown[p.id].can("details")
        ]
        if not policies or not as_of_dates:
            return result
        ended: dict[uuid.UUID, dt.date] = dict(
            PolicyEvent.objects.filter(policy__in=policies, kind__in=ENDED).values_list(
                "policy_id", "occurred_on"
            )
        )
        for policy in policies:
            holder = (Share(policy.proposer_person_id, HUNDRED, HUNDRED),)  # the proposer owns it
            stated = values.stated(policy)
            end = ended.get(policy.id)
            for day in as_of_dates:
                if policy.original_start_date > day or (end is not None and day >= end):
                    continue
                latest = value_rules.latest(stated, day)
                result[day].append(
                    valued_item(
                        module=self.module,
                        record_kind="policy",
                        record_id=policy.id,
                        kind=Kind.OTHER_ASSET,
                        label=f"{policy.insurer_name} {policy.plan_name or 'policy'}",
                        day=day,
                        value=None if latest is None else latest.amount,
                        unknown_reason=UnknownReason.NO_VALUATION if latest is None else None,
                        shares=holder,
                        viewer=acting_person,
                        valuation_date=None if latest is None else latest.as_of_date,
                        valuation_source="" if latest is None else latest.source,
                        fix_link=f"/insurance/{policy.id}",
                    )
                )
        return result

    def changed_since(self, as_of: dt.date, since: dt.datetime) -> list[ChangeRef]:
        rows = PolicyValue.objects.filter(created_at__gt=since, as_of_date__lte=as_of)
        return [
            ChangeRef("policy_value", str(v.id), v.as_of_date, v.created_at)
            for v in rows.order_by("created_at", "id")
        ]

    def coverage(self) -> CoverageDeclaration:
        return CoverageDeclaration(self.module, frozenset({Kind.OTHER_ASSET}))
