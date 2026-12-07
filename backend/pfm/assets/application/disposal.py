"""Sell, gift, write off, return or replace an asset (US7).

Two figures are kept apart (OQ1, still open): the *ledger result against cost* (a fact: proceeds
less recorded cost, posted to the system "Asset disposals" account) and the *gain or loss against
carried value* (an estimate, unknown when no value was known). One transaction, fully audited."""

from __future__ import annotations

import datetime as dt
import functools
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.assets.application import audit as audit_log
from pfm.assets.application import core, valuations
from pfm.assets.domain import disposal as rules
from pfm.assets.infrastructure.models import Asset, AssetDisposal, AssetPurchaseLink
from pfm.audit.application.services import AuditActor
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import assets_port

ZERO = Decimal(0)


def _money(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        out = Decimal(str(value))
    except Exception as exc:
        raise Problem("The proceeds aren't a number.") from exc
    if out < 0:
        raise Problem("Proceeds can't be negative.")
    return out


def _check(asset: Asset, kind: str, on: dt.date) -> None:
    if kind not in rules.TYPES:
        raise Problem(f"A disposal is one of: {', '.join(rules.TYPES)}.")
    if asset.state != "active":
        raise Conflict("This asset is already closed.")
    if asset.purchase_date and on < asset.purchase_date:
        raise Problem("The disposal can't be before the purchase.")
    if on > core.today():
        raise Problem("The disposal date can't be in the future.")


def figures_for(
    asset: Asset, kind: str, on: dt.date, proceeds: Decimal | None
) -> rules.DisposalFigures:
    cost = core.cost(asset) if asset.capitalised else ZERO
    carried = valuations.for_asset(asset, on)
    amount = proceeds if (kind in ("sold", "returned") and proceeds is not None) else ZERO
    if kind == "returned":
        # a return puts the cost back where it came from: nothing is lost or gained in the books
        return rules.DisposalFigures(
            amount,
            cost,
            ZERO,
            carried.value,
            None if carried.value is None else amount - carried.value,
        )
    return rules.figures(amount, cost, carried.value)


def preview(actor: Actor, asset: Asset, data: dict[str, Any]) -> dict[str, Any]:
    kind, on = data.get("type"), data.get("disposal_date") or core.today()
    _check(asset, str(kind), on)
    f = figures_for(asset, str(kind), on, _money(data.get("proceeds")))
    return figures_json(f)


def figures_json(f: rules.DisposalFigures) -> dict[str, Any]:
    out = rules.labels(f)

    def m(v: Decimal | None) -> dict[str, str] | None:
        return None if v is None else {"amount": f"{v:.2f}", "currency": "INR"}

    return {
        "cost": m(f.cost),
        "proceeds": m(f.proceeds),
        "ledger_result": m(f.ledger_result),
        "carried_value": m(f.carried_value),
        "gain_loss": m(f.gain_loss),
        "gain_loss_known": f.gain_loss is not None,
        "labels": out,
    }


@transaction.atomic
def dispose(actor: Actor, audit: AuditActor, asset: Asset, data: dict[str, Any]) -> AssetDisposal:
    core.require_owner(actor)
    kind = str(data.get("type"))
    on = data.get("disposal_date") or core.today()
    _check(asset, kind, on)
    proceeds = _money(data.get("proceeds"))
    receipt_line = data.get("proceeds_line_id")
    carried = valuations.for_asset(asset, on)
    cost = core.cost(asset) if asset.capitalised else ZERO
    fields: dict[str, Any] = {
        "type": kind,
        "disposal_date": on,
        "state": "completed",
        "proceeds": None,
        "proceeds_entry_id": None,
        "proceeds_line_id": None,
        "recipient_person_id": data.get("recipient_person_id"),
        "recipient_text": data.get("recipient_text"),
        "replacement_asset_id": data.get("replacement_asset_id"),
        "carried_value": carried.value,
        "carried_value_method": carried.method if carried.known else None,
        "carried_value_date": carried.value_date,
        "ledger_result": ZERO,
        "gain_loss": None,
        "closing_entry_id": None,
        "reclass_entry_id": None,
        "insurance_claim_note": data.get("insurance_claim_note"),
        "created_by": audit.actor_id,
    }
    row = AssetDisposal.objects.filter(asset=asset, state="reversed").first()
    if row is None:  # a reversed disposal is reused, so the asset can be disposed of again
        row = AssetDisposal(asset=asset, **fields)
    else:
        for name, value in fields.items():
            setattr(row, name, value)
        row.created_at = core.now()
    if kind == "sold":
        if proceeds is None:
            raise Problem("Enter what the asset sold for.")
        if proceeds > 0 and receipt_line is None:
            row.state = "pending_proceeds"  # the money hasn't been recorded yet
            row.proceeds = proceeds
            asset.state = "closing"
    if kind in ("gifted", "written_off", "replaced"):
        proceeds = ZERO
    if kind == "replaced" and row.replacement_asset_id:
        replacement = Asset.objects.filter(id=row.replacement_asset_id).first()
        if replacement is None or replacement.id == asset.id:
            raise NotVisible("No such replacement asset.")
        asset.replaced_by_asset_id = replacement.id
    if row.state == "completed":
        _complete(
            actor, audit, asset, row, kind, on, cost, proceeds or ZERO, receipt_line, carried.value
        )
        asset.state = "closed"
    asset.save()
    row.save()
    audit_log.record(
        audit,
        "record",
        "asset_disposal",
        row.id,
        after={"type": kind, "state": row.state, "cost": str(cost)},
    )
    return row


def _complete(
    actor: Actor,
    audit: AuditActor,
    asset: Asset,
    row: AssetDisposal,
    kind: str,
    on: dt.date,
    cost: Decimal,
    proceeds: Decimal,
    receipt_line: uuid.UUID | None,
    carried: Decimal | None,
) -> None:
    if not asset.capitalised or cost == 0:
        row.proceeds, row.ledger_result = proceeds, proceeds - cost
        row.gain_loss = None if carried is None else proceeds - carried
        return
    assert asset.ledger_account_id is not None
    if kind == "returned":
        _return(actor, audit, asset, row, proceeds)
    else:
        entry_id = assets_port.post_disposal(
            on=on,
            asset_ledger_id=asset.ledger_account_id,
            cost=cost,
            proceeds=proceeds,
            receipt_line_id=receipt_line,
            description=f"Disposal of {asset.name} ({kind})",
            audit=audit,
        )
        row.closing_entry_id = entry_id
        row.proceeds = proceeds
        if receipt_line:
            info = assets_port.lines_by_ids([receipt_line]).get(receipt_line)
            row.proceeds_line_id = receipt_line
            row.proceeds_entry_id = info.entry_id if info else None
        f = rules.figures(proceeds, cost, carried)
        row.ledger_result, row.gain_loss = f.ledger_result, f.gain_loss
    assets_port.close_account(asset.ledger_account_id)


def _return(
    actor: Actor, audit: AuditActor, asset: Asset, row: AssetDisposal, refund: Decimal
) -> None:
    """Reverse each registration posting: the cost goes back to the spending it came from."""
    live = [
        link
        for link in core.purchase_links(asset)
        if link.kind in ("reclassification", "loan_clearing", "opening_balance")
    ]
    reversed_ids = {
        link.reverses_link_id for link in core.purchase_links(asset) if link.kind == "reversal"
    }
    for link in live:
        if link.id in reversed_ids:
            continue  # pragma: no cover
        rev = assets_port.reverse_entry(
            actor, link.posting_entry_id, f"Returned: {asset.name}", audit
        )
        AssetPurchaseLink.objects.create(
            asset=asset,
            kind="reversal",
            source_line_id=link.source_line_id,
            source_entry_id=link.source_entry_id,
            posting_entry_id=rev,
            amount=link.amount,
            reverses_link_id=link.id,
            created_by=audit.actor_id,
        )
        row.reclass_entry_id = rev
    row.proceeds = refund
    row.ledger_result = ZERO
    row.gain_loss = None


@transaction.atomic
def complete_proceeds(
    actor: Actor, audit: AuditActor, asset: Asset, receipt_line: uuid.UUID
) -> AssetDisposal:
    """Match the sale proceeds to the money that arrived; the books close the cost out now."""
    core.require_owner(actor)
    row = AssetDisposal.objects.filter(asset=asset, state="pending_proceeds").first()
    if row is None:
        raise Conflict("This asset has no sale waiting for its money.")
    proceeds = Decimal(row.proceeds or 0)
    cost = core.cost(asset)
    _complete(
        actor,
        audit,
        asset,
        row,
        "sold",
        row.disposal_date,
        cost,
        proceeds,
        receipt_line,
        row.carried_value,
    )
    row.state = "completed"
    row.save()
    asset.state = "closed"
    asset.save()
    audit_log.record(
        audit,
        "record",
        "asset_disposal",
        row.id,
        after={"state": "completed", "proceeds": str(proceeds)},
    )
    return row  # type: ignore[no-any-return]


@transaction.atomic
def reverse_disposal(actor: Actor, audit: AuditActor, asset: Asset) -> AssetDisposal:
    core.require_owner(actor)
    row = AssetDisposal.objects.filter(asset=asset).first()
    if row is None or row.state == "reversed":
        raise Conflict("There is no disposal to reverse.")
    if row.state == "pending_proceeds":
        row.state = "reversed"
    elif row.type == "returned":
        # the cost goes back into the asset: capitalise each source line again (or its opening)
        assert asset.ledger_account_id is not None
        assets_port.reopen_account(asset.ledger_account_id)
        links = core.purchase_links(asset)
        reinstated = {lk.reverses_link_id for lk in links if lk.kind != "reversal"}
        returned = [lk for lk in links if lk.kind == "reversal" and lk.id not in reinstated]
        for link in returned:
            if link.source_line_id is not None:
                entry_id = assets_port.capitalise_line(
                    actor,
                    audit,
                    link.source_line_id,
                    asset.ledger_account_id,
                    Decimal(link.amount),
                    f"Return undone: {asset.name}",
                    already_moved=functools.partial(core.linked_to_line, link.source_line_id),
                )
                kind = "reclassification"
            else:
                entry_id = assets_port.post_opening(
                    actor,
                    asset.ledger_account_id,
                    asset.purchase_date or core.today(),
                    Decimal(link.amount),
                    audit,
                )
                kind = "opening_balance"
            AssetPurchaseLink.objects.create(
                asset=asset,
                kind=kind,
                source_line_id=link.source_line_id,
                source_entry_id=link.source_entry_id,
                posting_entry_id=entry_id,
                amount=link.amount,
                reverses_link_id=link.id,  # re-instates that reversal
                created_by=audit.actor_id,
            )
        row.state = "reversed"
    else:
        if row.closing_entry_id:  # pragma: no branch
            assert asset.ledger_account_id is not None
            assets_port.reopen_account(asset.ledger_account_id)
            assets_port.reverse_entry(
                actor, row.closing_entry_id, f"Disposal undone: {asset.name}", audit
            )
        row.state = "reversed"
    row.save()
    asset.state = "active"
    asset.replaced_by_asset_id = None
    asset.save()
    audit_log.record(audit, "correct", "asset_disposal", row.id, after={"state": "reversed"})
    return row  # type: ignore[no-any-return]


def disposal_json(row: AssetDisposal | None) -> dict[str, Any] | None:
    if row is None:
        return None

    def m(v: Any) -> dict[str, str] | None:
        return None if v is None else {"amount": f"{Decimal(v):.2f}", "currency": "INR"}

    return {
        "type": row.type,
        "disposal_date": row.disposal_date.isoformat(),
        "state": row.state,
        "proceeds": m(row.proceeds),
        "carried_value": m(row.carried_value),
        "ledger_result": m(row.ledger_result),
        "gain_loss": m(row.gain_loss),
        "gain_loss_known": row.gain_loss is not None,
        "labels": rules.labels(
            rules.DisposalFigures(
                Decimal(row.proceeds or 0),
                ZERO,
                Decimal(row.ledger_result),
                None if row.carried_value is None else Decimal(row.carried_value),
                None if row.gain_loss is None else Decimal(row.gain_loss),
            )
        ),
    }
