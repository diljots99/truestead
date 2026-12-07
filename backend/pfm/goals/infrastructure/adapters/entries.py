"""Posted expense entries, for linking a spent goal to what was bought (US4, FR-017)."""

from __future__ import annotations

import uuid
from decimal import Decimal

from pfm.goals.application import ports as p
from pfm.identity.application.membership import owner_actor
from pfm.ledger.application import entries


class EntryLookup:
    def get_expenses(self, entry_ids: list[uuid.UUID]) -> dict[uuid.UUID, p.ExpenseEntry]:
        actor = owner_actor()
        if actor is None:
            return {}
        out: dict[uuid.UUID, p.ExpenseEntry] = {}
        found = entries.visible_entries(actor).filter(
            id__in=entry_ids, kind="expense", state="posted"
        )
        for entry in found:
            total = sum(
                (ln.amount for ln in entry.lines.all() if ln.side == "D" and _is_expense(ln)),
                Decimal(0),
            )
            out[entry.id] = p.ExpenseEntry(entry.id, total, entry.entry_date)
        return out


def _is_expense(line: object) -> bool:
    return getattr(line.ledger_account, "type", "") == "expense"  # type: ignore[attr-defined]
