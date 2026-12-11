"""Celery tasks for obligations: daily generation and checks, per household (research R8)."""

from __future__ import annotations

import datetime as dt

from celery import shared_task

from pfm.common.clock import get_clock
from pfm.common.tenancy import tenant_context
from pfm.identity.application.membership import all_tenant_ids


def _each_tenant(work) -> int:  # type: ignore[no-untyped-def]
    total = 0
    for tenant in all_tenant_ids():
        with tenant_context(tenant):
            total += int(work())
    return total


def generate_occurrences(today: dt.date | None = None) -> int:
    from pfm.obligations.application import from_documents, generation

    day = today or get_clock().now().date()
    return _each_tenant(lambda: generation.generate_all(day) + from_documents.sync(None, day))


def autopay_check(today: dt.date | None = None) -> int:
    from pfm.obligations.application import autopay_check as check

    return _each_tenant(lambda: check.run_daily(today))


def subscription_check(today: dt.date | None = None) -> int:
    from pfm.obligations.application import subscription_checks

    return _each_tenant(lambda: subscription_checks.daily(today))


@shared_task(name="obligations.generate_occurrences")  # type: ignore[untyped-decorator]
def generate_occurrences_task() -> int:
    return generate_occurrences()


@shared_task(name="obligations.autopay_check")  # type: ignore[untyped-decorator]
def autopay_check_task() -> int:
    return autopay_check()


@shared_task(name="obligations.subscription_check")  # type: ignore[untyped-decorator]
def subscription_check_task() -> int:
    return subscription_check()
