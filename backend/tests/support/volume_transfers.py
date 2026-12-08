"""Bulk-built, invented transfer data for query-count and plan checks (no real data)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.accounts.infrastructure.models import FinancialAccount, TransferMatch, TransferProposal
from pfm.common.tenancy import current_tenant_id
from pfm.ledger.infrastructure.models import EntryLink, JournalEntry, JournalLine, LedgerAccount

START = dt.date(2024, 1, 1)


def _entries(count: int, kind: str, label: str, offset: int = 0) -> list[JournalEntry]:
    tenant = current_tenant_id()
    return [
        JournalEntry(
            entry_date=START + dt.timedelta(days=(offset + n) % 700),
            description=f"{label} {offset + n}",
            kind=kind,
            source_type="owner_entry",
            created_by="volume",
            state="draft",
            tenant_id=tenant,
        )
        for n in range(count)
    ]


def _lines(
    entries: list[JournalEntry], tracked: LedgerAccount, other: LedgerAccount, tracked_side: str
) -> list[JournalLine]:
    tenant = current_tenant_id()
    far = "D" if tracked_side == "C" else "C"
    out: list[JournalLine] = []
    for n, entry in enumerate(entries):
        amount = Decimal(100 + n % 900)
        for line_no, acct, side in ((1, tracked, tracked_side), (2, other, far)):
            out.append(
                JournalLine(
                    entry=entry,
                    line_no=line_no,
                    ledger_account=acct,
                    side=side,
                    amount=amount,
                    currency="INR",
                    tenant_id=tenant,
                )
            )
    return out


def seed_transfer_volume(
    out_account: FinancialAccount,
    in_account: FinancialAccount,
    *,
    matches: int,
    proposals: int,
    outside: int,
    spending: int,
) -> None:
    """Linked pairs, open proposals, one-sided transfers, and plain spending on the out account."""
    transit = LedgerAccount.objects.get(code="SYS-TRANSFER-IN-TRANSIT")
    expense = LedgerAccount.objects.get(code="SYS-HOUSEHOLD-EXPENSES")
    income = LedgerAccount.objects.get(code="SYS-HOUSEHOLD-INCOME")
    out_l = LedgerAccount.objects.get(id=out_account.ledger_account_id)
    in_l = LedgerAccount.objects.get(id=in_account.ledger_account_id)
    tenant = current_tenant_id()

    def make(
        kind: str, count: int, label: str, tracked: Any, other: Any, side: str, off: int
    ) -> list[JournalEntry]:
        entries = _entries(count, kind, label, off)
        JournalEntry.objects.bulk_create(entries)
        JournalLine.objects.bulk_create(_lines(entries, tracked, other, side))
        return entries

    m_out = make("transfer", matches, "match out", out_l, transit, "C", 0)
    m_in = make("transfer", matches, "match in", in_l, transit, "D", 0)
    links = [
        EntryLink(
            from_entry=o,
            to_entry=i,
            link_type="transfer_counterpart",
            created_by="volume",
            tenant_id=tenant,
        )
        for o, i in zip(m_out, m_in, strict=True)
    ]
    EntryLink.objects.bulk_create(links)
    TransferMatch.objects.bulk_create(
        TransferMatch(
            outflow_entry_id=o.id,
            inflow_entry_id=i.id,
            entry_link_id=link.id,
            method="auto",
            created_by="volume",
            tenant_id=tenant,
        )
        for o, i, link in zip(m_out, m_in, links, strict=True)
    )
    p_out = make("expense", proposals, "prop out", out_l, expense, "C", 1000)
    p_in = make("income", proposals, "prop in", in_l, income, "D", 1000)
    out_lines = dict(
        JournalLine.objects.filter(entry__in=p_out, line_no=1).values_list("entry_id", "id")
    )
    in_lines = dict(
        JournalLine.objects.filter(entry__in=p_in, line_no=1).values_list("entry_id", "id")
    )
    TransferProposal.objects.bulk_create(
        TransferProposal(
            outflow_line_id=out_lines[o.id],
            inflow_line_id=in_lines[i.id],
            outflow_account=out_account,
            inflow_account=in_account,
            reasons=[{"code": "same_amount", "value": "1"}],
            tenant_id=tenant,
        )
        for o, i in zip(p_out, p_in, strict=True)
    )
    make("transfer", outside, "outside", out_l, transit, "C", 2000)
    make("expense", spending, "spend", out_l, expense, "C", 3000)
    JournalEntry.objects.filter(created_by="volume").update(
        state="posted", posted_at=dt.datetime.now(dt.UTC)
    )


def seed_spending(ledger_account_id: Any, count: int, *, label: str = "card spend") -> None:
    """`count` posted expense entries charged to one liability account (a card), bulk-inserted."""
    expense = LedgerAccount.objects.get(code="SYS-HOUSEHOLD-EXPENSES")
    card = LedgerAccount.objects.get(id=ledger_account_id)
    entries = _entries(count, "expense", label, 5000)
    JournalEntry.objects.bulk_create(entries)
    JournalLine.objects.bulk_create(_lines(entries, card, expense, "C"))
    JournalEntry.objects.filter(id__in=[e.id for e in entries]).update(
        state="posted", posted_at=dt.datetime.now(dt.UTC)
    )
