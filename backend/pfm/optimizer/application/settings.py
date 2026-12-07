"""Optimizer settings and the interim tax inputs (data-model.md), with validation and audit."""

from __future__ import annotations

import datetime as dt
import re
import uuid
from decimal import Decimal
from typing import Any

from pfm.audit.application.services import AuditActor
from pfm.optimizer.application import audit as ae
from pfm.optimizer.application import ports as ports_mod
from pfm.optimizer.application import requests as rq
from pfm.optimizer.application.errors import Invalid, Superseded
from pfm.optimizer.domain.model import OBJECTIVES, ONE, ZERO
from pfm.optimizer.infrastructure.models import OptimizerSettings, OptimizerTaxInput

FIELDS = (
    "objective_ranking",
    "objective_weights",
    "default_source_account_ids",
    "default_alternative_return",
    "rollover_assumed",
)
YEAR = re.compile(r"^\d{4}-\d{2}$")


def get() -> OptimizerSettings:
    row: OptimizerSettings | None = OptimizerSettings.objects.first()
    return row if row is not None else OptimizerSettings.objects.create()


def as_dict(row: OptimizerSettings) -> dict[str, Any]:
    return {
        "objective_ranking": list(row.objective_ranking),
        "objective_weights": row.objective_weights,
        "default_source_account_ids": None
        if row.default_source_account_ids is None
        else [str(i) for i in row.default_source_account_ids],
        "default_alternative_return": None
        if row.default_alternative_return is None
        else format(row.default_alternative_return, "f"),
        "rollover_assumed": row.rollover_assumed,
    }


def validate_weights(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict) or set(raw) != set(OBJECTIVES):
        raise Invalid("Give a weight for each of the five objectives.")
    values = {k: rq.dec(f"weight {k}", v) for k, v in raw.items()}
    if any(v < 0 for v in values.values()) or sum(values.values(), start=ZERO) != ONE:
        raise Invalid("The weights must be zero or more and add up to 100%.")
    return {k: format(v, "f") for k, v in values.items()}


def update(data: dict[str, Any], audit_actor: AuditActor) -> OptimizerSettings:
    unknown = sorted(set(data) - set(FIELDS))
    if unknown:
        raise Invalid("Not a setting: " + ", ".join(unknown) + ".")
    row = get()
    before = as_dict(row)
    if "objective_ranking" in data:
        ranking = data["objective_ranking"]
        if not isinstance(ranking, list) or sorted(ranking) != sorted(OBJECTIVES):
            raise Invalid("Rank each of the five objectives exactly once.")
        row.objective_ranking = ranking
    if "objective_weights" in data:
        w = data["objective_weights"]
        row.objective_weights = None if w is None else validate_weights(w)
    if "default_source_account_ids" in data:
        ids = data["default_source_account_ids"]
        row.default_source_account_ids = (
            None
            if ids is None
            else [uuid.UUID(i) for i in rq.id_list("default_source_account_ids", ids)]
        )
    if "default_alternative_return" in data:
        v = data["default_alternative_return"]
        value = None if v is None else rq.dec("default_alternative_return", v)
        if value is not None and not ZERO <= value <= ONE:
            raise Invalid("The alternative return is a fraction from 0 to 1, like 0.065.")
        row.default_alternative_return = value
    if "rollover_assumed" in data:
        if not isinstance(data["rollover_assumed"], bool):
            raise Invalid("rollover_assumed must be true or false.")
        row.rollover_assumed = data["rollover_assumed"]
    row.save()
    ae.audit(audit_actor, ae.SETTINGS_CHANGED, "optimizer_settings", row.id, before, as_dict(row))
    return row


def request_defaults(row: OptimizerSettings) -> dict[str, Any]:
    weights = row.objective_weights
    return {
        "ranking": tuple(row.objective_ranking),
        "weights": tuple((k, Decimal(v)) for k, v in sorted(weights.items())) if weights else (),
        "alternative": row.default_alternative_return,
        "rollover": row.rollover_assumed,
    }


# ---------------------------------------------------------------- tax inputs (interim until F14)


def tax_json(row: OptimizerTaxInput, source: str = "owner_entered") -> dict[str, Any]:
    return {
        "person_id": str(row.person_id),
        "assessment_year": row.assessment_year,
        "regime": row.regime,
        "marginal_rate": None if row.marginal_rate is None else format(row.marginal_rate, "f"),
        "remaining_80c": None if row.remaining_80c is None else format(row.remaining_80c, "f"),
        "source": source,
    }


def tax_inputs(as_of: dt.date) -> list[dict[str, Any]]:
    tax = ports_mod.get().tax
    if tax.owns_inputs:
        return [
            {
                "person_id": p.person_id,
                "assessment_year": "",
                "regime": p.regime,
                "marginal_rate": None if p.marginal_rate is None else format(p.marginal_rate, "f"),
                "remaining_80c": None if p.remaining_80c is None else format(p.remaining_80c, "f"),
                "source": "f14",
            }
            for p in tax.tax(as_of).persons
        ]
    return [tax_json(r) for r in OptimizerTaxInput.objects.order_by("person_id", "assessment_year")]


def put_tax_input(data: dict[str, Any], audit_actor: AuditActor) -> dict[str, Any]:
    if ports_mod.get().tax.owns_inputs:
        raise Superseded("The Tax planner now owns these values; change them there.")
    unknown = sorted(
        set(data)
        - {"person_id", "assessment_year", "regime", "marginal_rate", "remaining_80c", "note"}
    )
    if unknown:
        raise Invalid("Not a field of a tax input: " + ", ".join(unknown) + ".")
    for name in ("person_id", "assessment_year", "regime"):
        if name not in data:
            raise Invalid(f"{name} is required.")
    person = uuid.UUID(rq.uuid_str("person_id", data["person_id"]))
    year = str(data["assessment_year"])
    if not YEAR.match(year):
        raise Invalid("assessment_year looks like 2027-28.")
    if data["regime"] not in ("old", "new"):
        raise Invalid("regime is old or new.")
    rate = (
        None
        if data.get("marginal_rate") is None
        else rq.dec("marginal_rate", data["marginal_rate"])
    )
    if rate is not None and not ZERO <= rate <= ONE:
        raise Invalid("The marginal rate is a fraction from 0 to 1, like 0.30.")
    room = (
        None
        if data.get("remaining_80c") is None
        else rq.dec("remaining_80c", data["remaining_80c"])
    )
    if room is not None and room < 0:
        raise Invalid("The remaining 80C room can't be negative.")
    note = str(data.get("note") or "")
    if len(note) > 500:
        raise Invalid("The note is at most 500 characters.")
    row = OptimizerTaxInput.objects.filter(person_id=person, assessment_year=year).first()
    before = tax_json(row) if row else None
    if row is None:
        row = OptimizerTaxInput(person_id=person, assessment_year=year)
    row.regime, row.marginal_rate, row.remaining_80c, row.note = data["regime"], rate, room, note
    row.save()
    after = tax_json(row)
    ae.audit(audit_actor, ae.TAX_INPUT_CHANGED, "optimizer_tax_input", row.id, before, after)
    return after
