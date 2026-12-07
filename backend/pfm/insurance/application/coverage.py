"""The coverage view (US4, research R11, R12): facts, owner targets and differences. No advice."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.identity.application.membership import Actor
from pfm.insurance.application import access, settings, state
from pfm.insurance.application.ports import get_ports
from pfm.insurance.domain import coverage as rules
from pfm.insurance.domain.types import HEALTH_TYPES, LIFE_TYPES, SAVINGS_TYPES
from pfm.insurance.infrastructure.models import (
    CoverageRule,
    CoverageTarget,
    Policy,
    PolicyAsset,
    PolicyInsured,
)

TARGET_COVER = {
    "life": LIFE_TYPES | SAVINGS_TYPES,
    "health": HEALTH_TYPES,
    "critical_illness": frozenset({"critical_illness"}),
    "personal_accident": frozenset({"personal_accident"}),
}


def _money(v: Decimal | None) -> str | None:
    return None if v is None else f"{v:.2f}"


def cover_policies(policies: list[Policy], today: dt.date) -> list[rules.CoverPolicy]:
    out = []
    for p in policies:
        insured = tuple(str(i.person_id) for i in PolicyInsured.objects.filter(policy=p))
        assets = list(PolicyAsset.objects.filter(policy=p))
        out.append(
            rules.CoverPolicy(
                str(p.id),
                p.policy_type,
                p.provider_kind,
                p.sum_assured,
                p.deductible,
                state.is_active(state.policy_status(p, today)),
                insured,
                tuple(str(a.asset_id) for a in assets if a.asset_id),
                tuple(a.asset_label for a in assets if a.asset_label),
                p.term_end_date,
                p.condition_text,
                f"{p.insurer_name} {p.policy_type.replace('_', ' ')}",
            )
        )
    return out


def _line(line: rules.CoverLine) -> dict[str, Any]:
    return {
        "policy_id": line.policy_id,
        "label": line.label,
        "kind": line.kind,
        "sum_assured": _money(line.sum_assured),
        "sum_assured_status": "Unknown" if line.sum_assured is None else "Known",
        "note": line.note,
    }


def target_json(
    t: CoverageTarget,
    cover: Decimal | None,
    income: Decimal | None,
    loans: Decimal | None,
    people: int,
) -> dict[str, Any]:
    result = rules.target_amount(
        basis=t.basis,
        parameter=t.parameter,
        scope=t.scope,
        income=income,
        loans=loans,
        people=people,
        source=t.source,
    )
    diff = rules.difference(result.amount, cover)
    return {
        "id": str(t.id),
        "cover_type": t.cover_type,
        "scope": t.scope,
        "person_id": None if t.person_id is None else str(t.person_id),
        "basis": t.basis,
        "parameter": str(t.parameter),
        "source": t.source,
        "label": result.label,
        "rule_label": t.rule_label_snapshot,
        "target_amount": _money(result.amount),
        "target_status": "Unknown" if result.amount is None else "Known",
        "missing_inputs": list(result.missing),
        "cover": _money(cover),
        "difference": _money(diff),
        "adopted_at": t.adopted_at,
        "retired": t.retired_at is not None,
    }


def _cover_total(
    cover_type: str, policies: list[rules.CoverPolicy], people: list[str]
) -> Decimal | None:
    """Cover of the target's kind, counting each policy once and never summing across base,
    top-up and employer kinds: health uses base cover only."""
    kinds = TARGET_COVER[cover_type]
    chosen = [
        p
        for p in policies
        if p.active and p.policy_type in kinds and any(x in p.insured_person_ids for x in people)
    ]
    if cover_type == "health":
        chosen = [p for p in chosen if p.policy_type in ("health_individual", "health_floater")]
    if any(p.sum_assured is None for p in chosen):
        return None
    return sum((p.sum_assured for p in chosen if p.sum_assured is not None), Decimal(0))


def view(actor: Actor, today: dt.date) -> dict[str, Any]:
    ports = get_ports()
    cfg = settings.get()
    if not actor.is_owner and not cfg.share_coverage_view_with_members:
        policies = access.visible_policies(actor)
    else:
        policies = (
            list(Policy.objects.filter(void_reason=None).order_by("insurer_name", "id"))
            if actor.is_owner or cfg.share_coverage_view_with_members
            else []
        )
    cover = cover_policies(policies, today)
    people = [p for p in ports.people.list_people() if p.in_household]
    if not actor.is_owner and not cfg.share_coverage_view_with_members:
        people = [p for p in people if p.id == actor.person_id]
    per_person = []
    for person in people:
        pc = rules.person_cover(str(person.id), cover)
        per_person.append(
            {
                "person_id": str(person.id),
                "name": person.name,
                "life": [_line(item) for item in pc.life],
                "health": [_line(item) for item in pc.health],
                "personal_accident": [_line(item) for item in pc.personal_accident],
                "critical_illness": [_line(item) for item in pc.critical_illness],
                "no_health_cover": pc.no_health_cover,
                "no_health_cover_text": "No health cover recorded" if pc.no_health_cover else None,
            }
        )
    asset_rows = []
    for asset in ports.assets.list_assets():
        ac = rules.asset_cover(str(asset.id), asset.label, cover, today)
        asset_rows.append(
            {
                "asset_id": str(asset.id),
                "label": ac.label,
                "insured": ac.insured,
                "policy_ids": list(ac.policy_ids),
                "until": ac.until,
                "uninsured_since": ac.uninsured_since,
                "note": ac.note,
            }
        )
    for p in cover:
        for label in p.asset_labels:
            if not any(a["label"] == label for a in asset_rows):
                ac = rules.asset_cover("", label, cover, today)
                asset_rows.append(
                    {
                        "asset_id": None,
                        "label": label,
                        "insured": ac.insured,
                        "policy_ids": list(ac.policy_ids),
                        "until": ac.until,
                        "uninsured_since": ac.uninsured_since,
                        "note": ac.note,
                    }
                )
    targets = []
    if actor.is_owner:
        income = ports.income.annual_income(None, today)
        loans = ports.loans.outstanding_for_owner(today)
        everyone = [str(p.id) for p in people]
        for t in CoverageTarget.objects.filter(retired_at=None).order_by("adopted_at"):
            who = [str(t.person_id)] if t.scope == "person" and t.person_id else everyone
            person_income = (
                ports.income.annual_income(t.person_id, today) if t.scope == "person" else income
            )
            targets.append(
                target_json(
                    t, _cover_total(t.cover_type, cover, who), person_income, loans, len(people)
                )
            )
    return {
        "as_of": today,
        "people": per_person,
        "assets": asset_rows,
        "targets": targets,
        "excluded_policies": rules.excluded_note(cover),
        "excluded_note": "These policies have an unknown sum insured and are left out of totals."
        if rules.excluded_note(cover)
        else None,
        "offered_rules": [rule_json(r) for r in CoverageRule.objects.filter(active=True)]
        if actor.is_owner and not targets
        else [],
    }


def rule_json(r: CoverageRule) -> dict[str, Any]:
    return {
        "id": str(r.id),
        "cover_type": r.cover_type,
        "label": r.label,
        "basis": r.basis,
        "min_value": str(r.min_value),
        "max_value": str(r.max_value),
        "active": r.active,
    }
