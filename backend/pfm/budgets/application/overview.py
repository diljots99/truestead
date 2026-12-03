"""Budget versus actual (research R13, FR-019 to FR-023). One `category_actuals` call per view."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pfm.budgets.application import budgets as svc
from pfm.budgets.application import rollover
from pfm.budgets.domain import periods as p
from pfm.budgets.domain import rollup
from pfm.budgets.domain.rollup import Node
from pfm.budgets.infrastructure.models import Budget
from pfm.common.money import Money
from pfm.identity.application.membership import Actor
from pfm.ledger.application import queries
from pfm.ledger.application.entries import visible_entries
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import Category, CategoryTag, JournalLine


def _m(value: Decimal) -> str:
    return Money(value, "INR").as_string()


def funding_for(budget_scope: str, person_id: uuid.UUID | None) -> set[uuid.UUID] | None:
    """None means every account (household scope); a person's budget uses their own accounts."""
    if budget_scope == "household":
        return None
    assert person_id is not None
    return set(repositories.account_ids_for_person(person_id))


def actuals_for(budget: Budget) -> dict[uuid.UUID, Decimal]:
    return queries.category_actuals(
        budget.period_start,
        p.period_end(budget.period_kind, budget.period_start),
        funding_accounts=funding_for(budget.scope, budget.owner_person_id),
    )


def figures(
    budget: Budget,
    tree: list[Node],
    actuals: dict[uuid.UUID, Decimal],
    budgeted: dict[uuid.UUID, Decimal],
) -> dict[str, Any]:
    rolled = rollup.rolled_actuals(tree, actuals)
    actual = rolled.get(budget.category_id, Decimal(0))
    allocated, unallocated = rollup.allocation(tree, budgeted).get(
        budget.category_id, (Decimal(0), budget.amount)
    )
    carry = rollover.carry_for(budget)
    available = budget.amount + carry
    return {
        **svc.as_json(budget),
        "plan": _m(budget.amount),
        "actual": _m(actual),
        "carry_in": _m(carry),
        "remaining": _m(available - actual),
        "over": actual > available,
        "percent": str((actual * 100 / available).quantize(Decimal("0.1")))
        if available > 0
        else None,
        "allocated_to_children": _m(allocated),
        "unallocated": _m(unallocated),
    }


def overview(
    actor: Actor, *, period_kind: str, on: dt.date, scope: str | None = None
) -> dict[str, Any]:
    start = p.period_start(period_kind, on)
    end = p.period_end(period_kind, start)
    mine = svc.visible(actor).filter(period_kind=period_kind, period_start=start)
    if scope:
        mine = mine.filter(scope=scope)
    cats = list(Category.objects.all())
    tree = [Node(c.id, c.parent_id) for c in cats]
    rows: list[dict[str, Any]] = []
    covered: set[uuid.UUID] = set()
    for scope_key in sorted({(b.scope, b.owner_person_id) for b in mine}, key=str):
        group = [b for b in mine if (b.scope, b.owner_person_id) == scope_key]
        actuals = queries.category_actuals(start, end, funding_accounts=funding_for(*scope_key))
        budgeted = {b.category_id: b.amount for b in group}
        rows += [figures(b, tree, actuals, budgeted) for b in group]
        tree_ids = rollup.descendants(tree)
        for b in group:
            covered |= tree_ids[b.category_id]
    household_actuals = queries.category_actuals(start, end)
    names = {c.id: c for c in cats}
    unbudgeted = [
        {"category_id": str(cid), "name": names[cid].name, "actual": _m(v)}
        for cid, v in household_actuals.items()
        if cid not in covered and not names[cid].is_uncategorised and v != 0
    ]
    unc = [
        v
        for cid, v in household_actuals.items()
        if names[cid].is_uncategorised and names[cid].kind == "expense"
    ]
    show_household = actor.is_owner or any(
        b.shared_with_members for b in mine if b.scope == "household"
    )
    return {
        "period_kind": period_kind,
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "budgets": rows,
        "unbudgeted": unbudgeted if show_household else [],
        "uncategorised": _m(sum(unc, Decimal(0))) if show_household else None,
    }


def transactions(actor: Actor, budget: Budget) -> list[dict[str, Any]]:
    """The lines behind a budget's actual: only lines the caller can see (FR-023)."""
    tree = [Node(c.id, c.parent_id) for c in Category.objects.all()]
    ids = rollup.descendants(tree)[budget.category_id]
    start, end = budget.period_start, p.period_end(budget.period_kind, budget.period_start)
    lines = JournalLine.objects.filter(
        entry__state="posted",
        entry__entry_date__gte=start,
        entry__entry_date__lte=end,
        ledger_account__type=budget.kind,
        entry_id__in=visible_entries(actor).values("id"),
    ).select_related("entry", "ledger_account")
    out = []
    for ln in lines.order_by("-entry__entry_date"):
        tag = CategoryTag.objects.filter(line=ln).order_by("-version").first()
        if tag is None or tag.category_id not in ids:
            continue
        out.append(
            {
                "entry_id": str(ln.entry_id),
                "line_id": str(ln.id),
                "date": ln.entry.entry_date.isoformat(),
                "description": ln.entry.description,
                "amount": _m(ln.amount if ln.side == "D" else -ln.amount),
            }
        )
    return out
