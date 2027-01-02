"""PeriodService: optional month locking (FR-031, FR-032, T092).

Locking is off by default. When on, the owner may lock a month; nothing can then be posted with a
date in it. Corrections to a locked month are dated in the earliest open month and say so.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Callable
from typing import cast

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common import memo
from pfm.common.clock import get_clock, household_today
from pfm.common.problems import Conflict, NotVisible, PeriodLocked, Problem
from pfm.common.tenancy import current_tenant_id
from pfm.identity.application import membership
from pfm.identity.application.membership import Actor
from pfm.ledger.infrastructure.models import JournalEntry, Period, PeriodEvent

_MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

# Reconciliation (F02/F03) registers a checker here: "is every account reconciled for this month?".
# F01 registers none, so nothing here ever prompts on its own (FR-031).
ReconciledCheck = Callable[[str], bool]
_reconciled_checks: list[ReconciledCheck] = []


def register_reconciled_check(check: ReconciledCheck) -> None:
    _reconciled_checks.append(check)


def reconciliation_prompt_due(month: str) -> bool:
    """True when a registered check says the month is fully reconciled. False when none exist."""
    return bool(_reconciled_checks) and all(check(month) for check in _reconciled_checks)


def month_of(date: dt.date) -> str:
    return f"{date.year:04d}-{date.month:02d}"


def _check_month(month: str) -> str:
    if not _MONTH.match(month):
        raise Problem("Use a month like 2026-10.")
    return month


def _require_owner(actor: Actor) -> None:
    if not actor.is_owner:
        raise NotVisible("Ask the household owner to manage period locks.")


def is_locked(date: dt.date) -> bool:
    month = month_of(date)
    return memo.cached(
        ("period_locked", current_tenant_id(), month),
        lambda: Period.objects.filter(month=month, state=Period.State.LOCKED).exists(),
    )


def ensure_open(date: dt.date) -> None:
    """Refuse a change to something dated in a locked month, in plain words."""
    if is_locked(date):
        raise PeriodLocked(
            f"{date.strftime('%B %Y')} is locked, so this can't change. Unlock the month, or "
            "correct it in an open month."
        )


def _first_of_next_month(date: dt.date) -> dt.date:
    return dt.date(date.year + (date.month == 12), date.month % 12 + 1, 1)


def relocate(date: dt.date, today: dt.date) -> tuple[dt.date, str]:
    """The date a posting should carry: the same date, or the first day of the earliest open month
    after it (never later than today). The note is empty when nothing moved."""
    if not is_locked(date):
        return date, ""
    moved = date
    while is_locked(moved):
        moved = _first_of_next_month(moved)
        if moved > today:  # the month we are in is locked too, so there is no open month yet
            raise PeriodLocked("Every month up to today is locked. Unlock one to post this.")
    return moved, (
        f"Dated {moved.isoformat()} because {date.strftime('%B %Y')} is locked; it relates to "
        f"{date.isoformat()}."
    )


def relocate_today(date: dt.date) -> tuple[dt.date, str]:
    return relocate(date, household_today(membership.current_tenant().time_zone))


@transaction.atomic
def set_locking(enabled: bool, actor: Actor, audit: AuditActor) -> bool:
    """Turn locking on or off. Turning it off never unlocks a month already locked."""
    _require_owner(actor)
    before = membership.period_locking_enabled()
    membership.set_period_locking(enabled)
    record_audit(
        audit,
        "setting_period_locking",
        "tenant",
        membership.current_tenant().id,
        before={"enabled": before},
        after={"enabled": enabled},
    )
    return enabled


def list_periods(actor: Actor) -> list[dict[str, object]]:
    """Every month with entries or a lock, newest first."""
    _require_owner(actor)
    months = {
        month_of(d)
        for d in JournalEntry.objects.filter(state=JournalEntry.State.POSTED)
        .values_list("entry_date", flat=True)
        .distinct()
    }
    locked = {p.month: p for p in Period.objects.filter(state=Period.State.LOCKED)}
    months |= set(locked)
    return [
        {
            "month": month,
            "state": "locked" if month in locked else "open",
            "fully_reconciled": reconciliation_prompt_due(month),
        }
        for month in sorted(months, reverse=True)
    ]


@transaction.atomic
def lock(month: str, actor: Actor, audit: AuditActor) -> Period:
    _require_owner(actor)
    _check_month(month)
    if not membership.period_locking_enabled():
        raise Conflict("Turn on period locking in settings before locking a month.")
    today = household_today(membership.current_tenant().time_zone)
    if month > month_of(today):
        raise Problem("A month that hasn't started can't be locked.")
    period: Period
    period, _ = Period.objects.get_or_create(month=month)
    if period.state == Period.State.LOCKED:
        raise Conflict(f"{month} is already locked.")
    period.state = Period.State.LOCKED
    period.save()
    PeriodEvent.objects.create(
        period=period, action=PeriodEvent.Action.LOCK, by=audit.actor_id, at=get_clock().now()
    )
    record_audit(audit, "lock", "period", period.id, after={"month": month})
    return cast("Period", period)


@transaction.atomic
def unlock(month: str, reason: str, actor: Actor, audit: AuditActor) -> Period:
    """Unlock a month. The caller has already required recent re-authentication (FR-032)."""
    _require_owner(actor)
    _check_month(month)
    if not reason.strip():
        raise Problem("Say why you are unlocking this month.")
    period: Period | None = Period.objects.filter(month=month, state=Period.State.LOCKED).first()
    if period is None:
        raise Conflict(f"{month} isn't locked.")
    now = get_clock().now()
    period.state = Period.State.OPEN
    period.save()
    PeriodEvent.objects.create(
        period=period,
        action=PeriodEvent.Action.UNLOCK,
        by=audit.actor_id,
        reason=reason,
        reauthenticated_at=now,
        at=now,
    )
    record_audit(audit, "unlock", "period", period.id, after={"month": month, "reason": reason})
    return period
