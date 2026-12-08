"""The stateless use cases: capacity, loan costs and evaluation (research R4 to R10)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pfm.common.memo import read_scope
from pfm.identity.application.membership import Actor
from pfm.optimizer.application import ports as ports_mod
from pfm.optimizer.application import present
from pfm.optimizer.application import requests as rq
from pfm.optimizer.application import settings as settings_app
from pfm.optimizer.application import snapshot as snapshot_mod
from pfm.optimizer.application.errors import Invalid
from pfm.optimizer.domain import capacity as cap
from pfm.optimizer.domain import engine
from pfm.optimizer.domain.model import (
    DISCLAIMER,
    EvaluationRequest,
    InputSnapshot,
    InvalidRequest,
    Result,
    canonical,
)


def parse_request(body: Any) -> tuple[EvaluationRequest, tuple[str, ...]]:
    row = settings_app.get()
    request, sources = rq.parse(body, **settings_app.request_defaults(row))
    if not sources and row.default_source_account_ids:
        sources = tuple(str(i) for i in row.default_source_account_ids)
    return request, sources


def run(
    actor: Actor, request: EvaluationRequest, sources: tuple[str, ...]
) -> tuple[InputSnapshot, Result]:
    snap = snapshot_mod.build(
        actor, source_account_ids=sources, legal_view=request.include_legal_view
    )
    try:
        return snap, engine.evaluate(snap, request, ports_mod.get().simulator)
    except InvalidRequest as exc:
        raise Invalid(str(exc)) from exc


def evaluate_now(actor: Actor, body: Any) -> dict[str, Any]:
    request, sources = parse_request(body)
    _, result = run(actor, request, sources)
    return present.doc(canonical(result))


def capacity_now(actor: Actor, sources: tuple[str, ...], amount: Decimal | None) -> dict[str, Any]:
    with read_scope():  # read-only: each balance is read once, not once per figure
        snap = snapshot_mod.build(actor, source_account_ids=sources)
    result = cap.capacity(snap, amount)
    return present.doc(canonical(result))


def loan_costs(actor: Actor, legal_view: bool, alternative: Decimal | None) -> dict[str, Any]:
    with read_scope():
        snap = snapshot_mod.build(actor, legal_view=legal_view)
    if alternative is None:
        row = settings_app.get()
        alternative = row.default_alternative_return
    snap, profiles = engine.cost_profiles(snap, ports_mod.get().simulator, alternative)
    flags = []
    if any(p.data_status == "stale" for p in profiles):
        flags.append("stale_data")
    if any(p.tax_effect == "unknown" for p in profiles):
        flags.append("unknown_tax")
    body: dict[str, Any] = {
        "as_of": snap.as_of.isoformat(),
        "loan_costs": canonical(profiles),
        "flags": flags,
        "assumptions": canonical(engine.assumptions_for(snap, EvaluationRequest())),
        "disclaimer": DISCLAIMER,
    }
    if snap.alternative_default is not None:
        body["alternative_return"] = canonical(
            engine.alternative_of(snap, alternative_given=alternative is not None)
        )
    body["notes"] = list(snap.notes)
    return present.doc(body)


__all__ = ["capacity_now", "evaluate_now", "loan_costs", "parse_request", "run"]
