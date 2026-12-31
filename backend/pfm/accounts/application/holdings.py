"""HoldingService: who holds an account and who bears it, over time (FR-007 to FR-010, T035)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.accounts.application.errors import InvalidShares, OwnerOnly
from pfm.accounts.domain.shares import (
    Share,
    ShareError,
    ShareVersion,
    shares_on,
    validate_shares,
    with_default_responsibility,
)
from pfm.accounts.infrastructure import repositories
from pfm.accounts.infrastructure.models import (
    AdditionalViewer,
    FinancialAccount,
    HoldingVersion,
)
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import household_today
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application import people
from pfm.identity.application.membership import Actor, current_tenant
from pfm.ledger.application import accounts_port

RawShare = tuple[uuid.UUID, Decimal, Decimal | None]


def today() -> dt.date:
    return household_today(current_tenant().time_zone)


def domain_versions(rows: Sequence[HoldingVersion]) -> list[ShareVersion]:
    return [
        ShareVersion(
            v.effective_from,
            tuple(Share(s.person_id, s.legal_pct, s.responsibility_pct) for s in v.shares.all()),
        )
        for v in rows
    ]


def shares_for_versions(rows: Sequence[HoldingVersion], day: dt.date) -> tuple[Share, ...]:
    version = shares_on(domain_versions(rows), day)
    return version.shares if version else ()


def shares_for(account_id: uuid.UUID, day: dt.date) -> tuple[Share, ...]:
    """The shares valid for an account on a date (empty before the first version)."""
    return shares_for_versions(repositories.versions(account_id), day)


def shares_over(
    account_ids: Sequence[uuid.UUID], days: Sequence[dt.date]
) -> dict[tuple[uuid.UUID, dt.date], tuple[Share, ...]]:
    """The shares of many accounts on many dates, from one read of their versions."""
    versions = repositories.versions_for_accounts(list(account_ids))
    return {
        (a, day): shares_for_versions(versions.get(a, []), day) for a in account_ids for day in days
    }


def _snapshot(shares: Sequence[Share]) -> list[dict[str, str]]:
    return [
        {
            "person_id": str(s.person_id),
            "legal_pct": f"{s.legal_pct:f}",
            "responsibility_pct": f"{s.responsibility_pct:f}",
        }
        for s in shares
    ]


def _check_people(shares: Sequence[Share]) -> None:
    known = {p.id: p for p in people.list_people()}
    for share in shares:
        person = known.get(share.person_id)
        if person is None:
            raise NotVisible("One of the people in the shares isn't in your list.")
        if not person.active:
            raise Conflict(
                f"{person.display_name} is inactive. Reactivate them or choose someone else."
            )


def rebuild_parties(account: FinancialAccount) -> None:
    """Make the ledger's visibility links follow the shares valid today (FR-040a)."""
    current = shares_for(account.id, today())
    viewers = [v.person_id for v in AdditionalViewer.objects.filter(account=account)]
    accounts_port.set_parties(
        account.ledger_account_id,
        holders=[s.person_id for s in current if s.legal_pct > 0],
        # an add-on viewer sees the account but holds no share and bears no responsibility
        responsible=[s.person_id for s in current if s.responsibility_pct > 0] + viewers,
    )


@transaction.atomic
def add_version(
    actor: Actor,
    audit: AuditActor,
    account: FinancialAccount,
    effective_from: dt.date,
    raw_shares: Sequence[RawShare],
    reason: str | None,
) -> HoldingVersion:
    """Add a share set effective from a date. The first one starts on the opening date."""
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to change who holds this account.")
    existing = repositories.versions(account.id)
    if not existing and effective_from != account.open_date:
        raise Problem(
            f"The first holders apply from the opening date, {account.open_date.isoformat()}."
        )
    if effective_from < account.open_date:
        raise Problem("Holders can't apply from before the account was opened.")
    if repositories.version_exists(account.id, effective_from):
        raise Conflict("There is already a set of holders from that date. Choose another date.")
    shares = with_default_responsibility(raw_shares)
    try:
        validate_shares(shares)
    except ShareError as exc:
        problem = InvalidShares(str(exc), **exc.details)
        problem.code = exc.code
        raise problem from exc
    _check_people(shares)
    before = _snapshot(shares_for(account.id, today())) if existing else None
    version = repositories.insert_version(
        account.id,
        effective_from,
        reason,
        audit.actor_id,
        [(s.person_id, s.legal_pct, s.responsibility_pct) for s in shares],
    )
    rebuild_parties(account)
    record_audit(
        audit,
        "holdings_change",
        "financial_account",
        account.id,
        before={"shares": before} if before is not None else None,
        after={
            "effective_from": effective_from.isoformat(),
            "shares": _snapshot(shares),
            "reason": reason,
        },
    )
    return version


def version_view(version: HoldingVersion, names: dict[uuid.UUID, str]) -> dict[str, Any]:
    return {
        "id": str(version.id),
        "effective_from": version.effective_from.isoformat(),
        "reason": version.reason,
        "shares": [
            {
                "person_id": str(s.person_id),
                "display_name": names.get(s.person_id, "Former person"),
                "legal_pct": f"{s.legal_pct.normalize():f}",
                "responsibility_pct": f"{s.responsibility_pct.normalize():f}",
            }
            for s in sorted(version.shares.all(), key=lambda s: str(s.person_id))
        ],
    }


def person_names() -> dict[uuid.UUID, str]:
    return {p.id: p.display_name for p in people.list_people()}


def holding_guard(person_id: uuid.UUID) -> str | None:
    """Registered with the people service: a person who holds a share can't be made inactive."""
    accounts = repositories.persons_with_current_share(person_id, today())
    if not accounts:
        return None
    return "they hold or bear " + ", ".join(sorted(a.nickname for a in accounts)[:3])


def responsibility_share(account_id: uuid.UUID, person_id: uuid.UUID, on_date: dt.date) -> Decimal:
    """What fraction (0 to 1) of an account's spending one person bears on a date (F05 budgets)."""
    for share in shares_for(account_id, on_date):
        if share.person_id == person_id:
            return share.responsibility_pct / Decimal(100)
    return Decimal(0)


@transaction.atomic
def set_additional_viewers(
    audit: AuditActor, account: FinancialAccount, person_ids: Sequence[uuid.UUID], reason: str
) -> None:
    """Who else may see the whole account, for example an add-on card holder (party source
    `add_on_viewer`, F19 OQ-5). Replaces the set; the change is audited."""
    wanted = set(person_ids)
    before = {v.person_id for v in AdditionalViewer.objects.filter(account=account)}
    if wanted == before:
        return
    AdditionalViewer.objects.filter(account=account, person_id__in=before - wanted).delete()
    for person in sorted(wanted - before, key=str):
        AdditionalViewer.objects.create(account=account, person_id=person, source="add_on_viewer")
    rebuild_parties(account)
    record_audit(
        audit,
        "additional_viewers",
        "financial_account",
        account.id,
        before={"viewers": sorted(str(p) for p in before)},
        after={"viewers": sorted(str(p) for p in wanted), "reason": reason},
    )
