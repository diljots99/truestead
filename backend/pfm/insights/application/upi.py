"""UPI views: money in and out by payee, UPI ID, category and account (R20, FR-033, FR-034)."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from pfm.categorisation.application import public
from pfm.common.money import Money
from pfm.identity.application.membership import Actor
from pfm.ingestion.application.facts import line_facts
from pfm.insights.domain import upi as domain
from pfm.ledger.application import queries
from pfm.ledger.application.entries import visible_entries
from pfm.ledger.infrastructure.models import CategoryTag, JournalEntry, JournalLine

CHUNK = 500


def collect(actor: Actor, start: dt.date, end: dt.date) -> list[domain.UpiTxn]:
    entries = list(
        visible_entries(actor)
        .filter(state="posted", entry_date__gte=start, entry_date__lte=end)
        .exclude(kind="reversal")
    )
    ids = [e.id for e in entries]
    facts: dict[uuid.UUID, Any] = {}
    flows: dict[uuid.UUID, Any] = {}
    for i in range(0, len(ids), CHUNK):
        facts.update(line_facts(ids[i : i + CHUNK]))
        flows.update(queries.entry_cash_flow(ids[i : i + CHUNK]))
    payees = public.payees_of_entries(ids)
    funding = {
        ln.entry_id: ln.ledger_account_id
        for ln in JournalLine.objects.filter(entry_id__in=ids, ledger_account__type="asset")
    }
    category: dict[uuid.UUID, uuid.UUID | None] = {}
    line_entry: dict[uuid.UUID, uuid.UUID] = {}
    for line_id, entry_id in JournalLine.objects.filter(
        entry_id__in=ids, ledger_account__type__in=["income", "expense"]
    ).values_list("id", "entry_id"):
        line_entry[line_id] = entry_id
        category[entry_id] = None
    for line_id, category_id in (
        CategoryTag.objects.filter(line_id__in=list(line_entry))
        .order_by("version")
        .values_list("line_id", "category_id")
    ):
        category[line_entry[line_id]] = category_id
    out: list[domain.UpiTxn] = []
    for e in entries:
        f = facts.get(e.id)
        if f is None or f.upi_status != "parsed" or e.id not in flows:
            continue
        payee = payees.get(e.id)
        out.append(
            domain.UpiTxn(
                e.id,
                flows[e.id],
                payee.id if payee else None,
                payee.name if payee else (f.payee or ""),
                f.vpa or "",
                category.get(e.id),
                funding.get(e.id),
                bool(payee and payee.is_person),
                own_transfer=e.kind == JournalEntry.Kind.TRANSFER,
            )
        )
    return out


def summary(actor: Actor, start: dt.date, end: dt.date) -> dict[str, str]:
    t = domain.totals(collect(actor, start, end))
    return {k: Money(v, "INR").as_string() for k, v in t.items()}


def breakdown(actor: Actor, start: dt.date, end: dt.date, by: str) -> list[dict[str, object]]:
    return domain.breakdown(collect(actor, start, end), by)


def transactions(actor: Actor, start: dt.date, end: dt.date) -> list[dict[str, Any]]:
    return [
        {
            "entry_id": str(t.entry_id),
            "amount": Money(t.amount, "INR").as_string(),
            "payee": t.payee_name,
            "vpa": t.vpa,
            "own_transfer": t.own_transfer,
        }
        for t in collect(actor, start, end)
    ]
