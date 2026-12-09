"""Candidate transfer sides: ledger lines on tracked accounts, ready for the matcher (R8)."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from pfm.accounts.application import balances, upi_ids
from pfm.accounts.domain import matching as m
from pfm.accounts.domain import references as refs
from pfm.accounts.infrastructure import repositories
from pfm.accounts.infrastructure.models import FinancialAccount
from pfm.ledger.application import accounts_port

CLASSIFICATION = {"transit": "one_sided_transfer", "income": "income", "expense": "expense"}


@dataclass(frozen=True)
class Loaded:
    """A candidate with the ledger and account facts the services need."""

    candidate: m.Candidate
    source: accounts_port.TransferCandidate
    account: FinancialAccount
    references: tuple[str, ...]


def _names(account: FinancialAccount) -> frozenset[str]:
    names = {account.nickname.lower()}
    if account.institution is not None:
        names |= {account.institution.short_name.lower(), account.institution.name.lower()}
    if account.last4:
        names.add(account.last4.lower())
    return frozenset(n for n in names if n)


def ensure_references(found: list[accounts_port.TransferCandidate]) -> None:
    """Store references found in narrations that have none recorded yet (idempotent)."""
    entry_ids = {c.line.entry_id for c in found}
    have = accounts_port.references_for(entry_ids)
    for c in found:
        if c.line.entry_id in have:
            continue
        for ref in refs.extract(c.line.description):
            accounts_port.add_reference(c.line.entry_id, ref.kind, ref.value, "extracted", "system")


def load(
    line_ids: Iterable[uuid.UUID] | None = None,
) -> tuple[list[Loaded], list[Loaded]]:
    """Every unlinked outflow and inflow on a tracked account (or just those `line_ids`)."""
    tracked = {a.ledger_account_id: a for a in repositories.accounts()}
    found = accounts_port.transfer_candidates(tracked, line_ids=line_ids)
    ensure_references(found)
    stored = accounts_port.references_for({c.line.entry_id for c in found})
    own = upi_ids.own_account_map()  # one query
    outflows: list[Loaded] = []
    inflows: list[Loaded] = []
    for c in found:
        account = tracked[c.line.ledger_account_id]
        values = tuple(sorted({value for _kind, value in stored.get(c.line.entry_id, [])}))
        candidate = m.Candidate(
            line_id=c.line.line_id,
            entry_id=c.line.entry_id,
            account_id=account.id,
            date=c.line.entry_date,
            amount=c.line.amount,
            references=frozenset(values),
            description=c.line.description,
            names=_names(account),
            upi_accounts=upi_ids.own_upi_accounts(c.line.description, own),
        )
        (outflows if c.is_outflow else inflows).append(Loaded(candidate, c, account, values))
    return outflows, inflows


def side_json(item: Loaded) -> dict[str, Any]:
    a = item.account
    return {
        "entry_id": str(item.candidate.entry_id),
        "journal_line_id": str(item.candidate.line_id),
        "account": {
            "id": str(a.id),
            "nickname": a.nickname,
            "type": a.type,
            "last4": a.last4,
        },
        "entry_date": item.candidate.date.isoformat(),
        "amount": balances.money_json(item.candidate.amount),
        "description": item.candidate.description,
        "reference": item.references[0] if item.references else None,
        "current_classification": CLASSIFICATION[item.source.other_side],
        "direction": "out" if item.source.is_outflow else "in",
    }


def side_json_for_entry(
    entry_id: uuid.UUID,
    account: FinancialAccount,
    direction: str,
    line: accounts_port.PostedLine | None,
    stored: list[tuple[str, str]],
) -> dict[str, Any]:
    """A side as it was when matched, for a link that no longer has a candidate behind it.

    The caller reads `line` (the entry's posted line on `account`) and `stored` (its references)
    for the whole page at once, so a list of links costs a fixed number of queries.
    """
    return {
        "entry_id": str(entry_id),
        "journal_line_id": str(line.line_id) if line else None,
        "account": {
            "id": str(account.id),
            "nickname": account.nickname,
            "type": account.type,
            "last4": account.last4,
        },
        "entry_date": line.entry_date.isoformat() if line else None,
        "amount": balances.money_json(line.amount) if line else None,
        "description": line.description if line else "",
        "reference": stored[0][1] if stored else None,
        "current_classification": "one_sided_transfer",
        "direction": direction,
    }
