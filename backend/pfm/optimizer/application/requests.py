"""Reads an evaluation request body into the domain request (contract `EvaluationRequest`)."""

from __future__ import annotations

import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from pfm.optimizer.application.errors import Invalid
from pfm.optimizer.domain.model import (
    DEFAULT_RANKING,
    EvaluationRequest,
    Override,
)

FIELDS = {
    "mode",
    "amount",
    "monthly_extra",
    "source_account_ids",
    "owner_order",
    "allocation_override",
    "objective_ranking",
    "objective_weights",
    "alternative_return",
    "rollover",
    "include_legal_view",
}


def dec(name: str, value: Any) -> Decimal:
    """A money or rate value: a decimal string or the `Money` object."""
    if isinstance(value, dict):
        value = value.get("amount")
    if isinstance(value, bool) or value is None or isinstance(value, float):
        raise Invalid(f"{name} must be a decimal string.")
    try:
        out = Decimal(str(value))
    except InvalidOperation as exc:
        raise Invalid(f"{name} must be a number.") from exc
    if not out.is_finite():
        raise Invalid(f"{name} must be a number.")
    return out


def uuid_str(name: str, value: Any) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except ValueError as exc:
        raise Invalid(f"{name} must be an id.") from exc


def id_list(name: str, value: Any) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise Invalid(f"{name} must be a list of ids.")
    return tuple(uuid_str(name, v) for v in value)


def parse(
    body: Any,
    *,
    ranking: tuple[str, ...] = DEFAULT_RANKING,
    weights: tuple[tuple[str, Decimal], ...] = (),
    alternative: Decimal | None = None,
    rollover: bool = True,
) -> tuple[EvaluationRequest, tuple[str, ...]]:
    """The request and the source account ids; settings supply what the body leaves out."""
    if not isinstance(body, dict):
        raise Invalid("Send a JSON object.")
    unknown = sorted(set(body) - FIELDS)
    if unknown:
        raise Invalid("Not a field of this request: " + ", ".join(unknown) + ".")
    if "mode" not in body:
        raise Invalid("mode is required.")
    overrides = []
    for o in body.get("allocation_override") or []:
        if not isinstance(o, dict) or "loan_id" not in o or "amount" not in o:
            raise Invalid("Each adjusted allocation needs a loan_id and an amount.")
        overrides.append(
            Override(uuid_str("loan_id", o["loan_id"]), dec("amount", o["amount"]), o.get("option"))
        )
    given_weights = body.get("objective_weights")
    request = EvaluationRequest(
        mode=str(body["mode"]),
        amount=dec("amount", body["amount"]) if body.get("amount") is not None else None,
        monthly_extra=dec("monthly_extra", body["monthly_extra"])
        if body.get("monthly_extra") is not None
        else None,
        owner_order=id_list("owner_order", body["owner_order"]) if "owner_order" in body else (),
        allocation_override=tuple(overrides),
        objective_ranking=tuple(body["objective_ranking"])
        if body.get("objective_ranking")
        else ranking,
        objective_weights=(
            tuple((str(k), dec(f"weight {k}", v)) for k, v in sorted(given_weights.items()))
            if given_weights
            else weights
        ),
        alternative_return=dec("alternative_return", body["alternative_return"])
        if body.get("alternative_return") is not None
        else alternative,
        rollover=bool(body["rollover"]) if "rollover" in body else rollover,
        include_legal_view=bool(body.get("include_legal_view", False)),
    )
    sources = (
        id_list("source_account_ids", body["source_account_ids"])
        if "source_account_ids" in body
        else ()
    )
    return request, sources
