"""Roll-up of actuals and budgets over the category tree (research R13). Pure functions."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Node:
    id: uuid.UUID
    parent_id: uuid.UUID | None


def descendants(nodes: list[Node]) -> dict[uuid.UUID, set[uuid.UUID]]:
    kids: dict[uuid.UUID | None, list[uuid.UUID]] = {}
    for n in nodes:
        kids.setdefault(n.parent_id, []).append(n.id)

    def walk(node_id: uuid.UUID) -> set[uuid.UUID]:
        out = {node_id}
        for child in kids.get(node_id, []):
            out |= walk(child)
        return out

    return {n.id: walk(n.id) for n in nodes}


def rolled_actuals(
    nodes: list[Node], leaf_actuals: dict[uuid.UUID, Decimal]
) -> dict[uuid.UUID, Decimal]:
    """Each category's actual including everything beneath it: the sum of leaf actuals."""
    tree = descendants(nodes)
    return {
        nid: sum((leaf_actuals.get(d, Decimal(0)) for d in ids), Decimal(0))
        for nid, ids in tree.items()
    }


def allocation(
    nodes: list[Node], budgets: dict[uuid.UUID, Decimal]
) -> dict[uuid.UUID, tuple[Decimal, Decimal]]:
    """(allocated to direct children with a budget, unallocated) for each budgeted category.

    `allocated + unallocated == the parent's own amount`; an over-allocated parent shows a negative
    unallocated figure so the owner sees the problem.
    """
    children: dict[uuid.UUID, list[uuid.UUID]] = {}
    for n in nodes:
        if n.parent_id is not None:
            children.setdefault(n.parent_id, []).append(n.id)
    out = {}
    for nid, amount in budgets.items():
        allocated = sum((budgets.get(c, Decimal(0)) for c in children.get(nid, [])), Decimal(0))
        out[nid] = (allocated, amount - allocated)
    return out
