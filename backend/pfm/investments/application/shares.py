"""Effective-dated holder and responsibility shares for holdings (research R10).

The validation is F02's, moved to `pfm.common.shares`. Every new version makes the ledger's
visibility links follow the shares valid today (F01 FR-040a).
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from decimal import Decimal

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import household_today
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.common.shares import (
    Share,
    ShareError,
    ShareVersion,
    shares_on,
    validate_shares,
    with_default_responsibility,
)
from pfm.identity.application import people
from pfm.identity.application.membership import Actor, current_tenant
from pfm.investments.infrastructure.models import Holding, InvestmentHolderShare
from pfm.ledger.application import accounts_port

RawShare = tuple[uuid.UUID, Decimal, Decimal | None]


class InvalidShares(Problem):
    code = "invalid_shares"
    title = "The shares are not acceptable"


def today() -> dt.date:
    return household_today(current_tenant().time_zone)


def versions_of(holding: Holding) -> list[ShareVersion]:
    grouped: dict[dt.date, list[Share]] = {}
    for row in InvestmentHolderShare.objects.filter(holding=holding):
        grouped.setdefault(row.effective_from, []).append(
            Share(row.person_id, row.legal_pct, row.responsibility_pct)
        )
    return [ShareVersion(day, tuple(shares)) for day, shares in sorted(grouped.items())]


def shares_for(holding: Holding, day: dt.date) -> tuple[Share, ...]:
    version = shares_on(versions_of(holding), day)
    return version.shares if version else ()


def rebuild_parties(holding: Holding) -> None:
    current = shares_for(holding, today())
    accounts_port.set_parties(
        holding.ledger_account_id,
        holders=[s.person_id for s in current if s.legal_pct > 0],
        responsible=[s.person_id for s in current if s.responsibility_pct > 0],
    )


def _check_people(shares: Sequence[Share]) -> None:
    known = {p.id: p for p in people.list_people()}
    for share in shares:
        person = known.get(share.person_id)
        if person is None:
            raise NotVisible("One of the people in the shares isn't in your list.")
        if not person.active:
            raise Conflict(f"{person.display_name} is inactive. Choose someone else.")


def _snapshot(shares: Sequence[Share]) -> list[dict[str, str]]:
    return [
        {
            "person_id": str(s.person_id),
            "legal_pct": f"{s.legal_pct:f}",
            "responsibility_pct": f"{s.responsibility_pct:f}",
        }
        for s in shares
    ]


@transaction.atomic
def add_version(
    actor: Actor,
    audit: AuditActor,
    holding: Holding,
    effective_from: dt.date,
    raw_shares: Sequence[RawShare],
    reason: str | None = None,
) -> None:
    """Add a share set from a date. Each of legal and responsibility must add up to exactly 100."""
    if InvestmentHolderShare.objects.filter(
        holding=holding, effective_from=effective_from
    ).exists():
        raise Conflict("There is already a set of holders from that date. Choose another date.")
    shares = with_default_responsibility(raw_shares)
    try:
        validate_shares(shares)
    except ShareError as exc:
        problem = InvalidShares(str(exc), **exc.details)
        problem.code = exc.code
        raise problem from exc
    _check_people(shares)
    before = shares_for(holding, today())
    for share in shares:
        InvestmentHolderShare.objects.create(
            holding=holding,
            effective_from=effective_from,
            person_id=share.person_id,
            legal_pct=share.legal_pct,
            responsibility_pct=share.responsibility_pct,
            reason=reason,
            created_by=audit.actor_id,
        )
    rebuild_parties(holding)
    record_audit(
        audit,
        "holders_change",
        "investment_holding",
        holding.id,
        before={"shares": _snapshot(before)} if before else None,
        after={
            "effective_from": effective_from.isoformat(),
            "shares": _snapshot(shares),
            "reason": reason,
        },
    )


def holders_guard(person_id: uuid.UUID) -> str | None:
    """Registered with the people service: someone holding a share can't be made inactive."""
    names = sorted(
        {
            h.display_name
            for h in Holding.objects.filter(
                id__in=InvestmentHolderShare.objects.filter(person_id=person_id).values("holding")
            )
            if any(s.person_id == person_id for s in shares_for(h, today()))
        }
    )
    return "they hold or bear " + ", ".join(names[:3]) if names else None
