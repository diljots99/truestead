"""The responsibility and legal views and the member scope (Q4).

An income or expense amount belongs to the people who hold the account that carried the entry, in
the share version in force on the entry date. A member's part of a group of amounts is cut with
largest-remainder allocation, so the members' parts always add up to the whole (no paisa lost).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from decimal import Decimal

from pfm.common.allocation import allocate_fairly
from pfm.common.money import Money
from pfm.reporting.domain.model import Scope, View
from pfm.reporting.domain.ports import ShareFraction

Signature = tuple[tuple[uuid.UUID, Decimal], ...]


def weights(fractions: tuple[ShareFraction, ...], view: View) -> Signature:
    """(person, weight) pairs in a fixed order, so equal shares always group together."""
    pick: Callable[[ShareFraction], Decimal] = (
        (lambda f: f.legal_pct) if view is View.LEGAL else (lambda f: f.responsibility_pct)
    )
    return tuple(sorted(((f.person_id, pick(f)) for f in fractions), key=lambda p: str(p[0])))


def my_part(total: Decimal, signature: Signature, person_id: uuid.UUID) -> Decimal:
    """One person's part of `total` under a share signature; zero if they hold none."""
    held = [(p, w) for p, w in signature if w > 0]
    if not held or all(p != person_id for p, _ in held):
        return Decimal(0)
    sign = -1 if total < 0 else 1  # the allocator works on positive amounts
    parts = allocate_fairly(Money(abs(total), "INR"), [w for _, w in held]).parts
    for (person, _), part in zip(held, parts, strict=True):
        if person == person_id:
            return sign * part.amount
    return Decimal(0)  # pragma: no cover - guarded by the any() check above


def scoped_total(total: Decimal, signature: Signature | None, scope: Scope) -> tuple[Decimal, bool]:
    """(amount in scope, attributable). No shares known means a member can't be given a part."""
    if scope.kind == "household":
        return total, True
    assert scope.person_id is not None
    if signature is None or not signature:
        return Decimal(0), False
    return my_part(total, signature, scope.person_id), True
