"""Corporate actions across all holdings of an instrument (FR-010): split, bonus, merger, name
change and rights. Units and cost per unit change; total cost and lot dates do not."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.identity.application.membership import Actor
from pfm.investments.application import transactions as txns
from pfm.investments.application.errors import InvalidTransaction
from pfm.investments.infrastructure.models import CorporateAction, Holding, Instrument

KINDS = ("split", "bonus", "merger", "name_change", "rights")


@transaction.atomic
def apply(
    actor: Actor,
    audit: AuditActor,
    *,
    instrument_id: uuid.UUID,
    kind: str,
    effective_date: dt.date,
    ratio_num: int,
    ratio_den: int,
    new_instrument_id: uuid.UUID | None = None,
    source_note: str = "",
    rights_price: Decimal | None = None,
) -> CorporateAction:
    if kind not in KINDS:
        raise InvalidTransaction(f"A corporate action is one of {', '.join(KINDS)}.")
    if ratio_num <= 0 or ratio_den <= 0:
        raise InvalidTransaction("Both parts of the ratio must be above zero.")
    if not Instrument.objects.filter(id=instrument_id).exists():
        raise InvalidTransaction("No such instrument.")
    if kind in {"merger", "name_change"} and new_instrument_id is None:
        raise InvalidTransaction("Say which instrument it became.")
    action = CorporateAction.objects.create(
        instrument_id=instrument_id,
        kind=kind,
        effective_date=effective_date,
        ratio_num=ratio_num,
        ratio_den=ratio_den,
        new_instrument_id=new_instrument_id,
        source_note=source_note,
        created_by=audit.actor_id,
    )
    for holding in Holding.objects.filter(instrument_id=instrument_id, state="active"):
        units = txns.holding_position(holding).quantity
        if units <= 0:
            continue
        if kind in {"split", "merger"}:
            inp = txns.TxnInput(
                "split" if kind == "split" else "merger",
                effective_date,
                ratio_num=ratio_num,
                ratio_den=ratio_den,
                natural_key=f"action:{action.id}",
                corporate_action_id=action.id,
            )
        elif kind == "bonus":
            added = units * Decimal(ratio_num) / Decimal(ratio_den)
            inp = txns.TxnInput(
                "bonus",
                effective_date,
                quantity=added,
                natural_key=f"action:{action.id}",
                corporate_action_id=action.id,
            )
        elif kind == "rights":
            added = units * Decimal(ratio_num) / Decimal(ratio_den)
            if rights_price is None:
                raise InvalidTransaction("Give the rights issue price.")
            inp = txns.TxnInput(
                "rights",
                effective_date,
                quantity=added,
                price=rights_price,
                natural_key=f"action:{action.id}",
                corporate_action_id=action.id,
            )
        else:  # name change: no unit change; the instrument link moves with a version row
            continue
        txns.record(actor, audit, holding, inp)
    record_audit(
        audit,
        "corporate_action",
        "investment_instrument",
        instrument_id,
        after={
            "kind": kind,
            "effective": effective_date.isoformat(),
            "ratio": f"{ratio_num}:{ratio_den}",
        },
    )
    return action  # type: ignore[no-any-return]
