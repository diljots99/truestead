"""Scheduled jobs for investments: the nightly price load and the unmatched-cash-leg check."""

from __future__ import annotations

import uuid

from celery import shared_task


@shared_task(name="investments.nightly_for")  # type: ignore[untyped-decorator]
def nightly_for(tenant_id: str) -> int:
    from pfm.common.tenancy import tenant_context
    from pfm.investments.application import cash_legs

    with tenant_context(uuid.UUID(tenant_id)):
        return len(cash_legs.unmatched_older_than())


@shared_task(name="investments.nightly")  # type: ignore[untyped-decorator]
def nightly() -> int:
    """For every household: count cash legs waiting too long for a bank line (shown as a nudge).
    Live price fetching is run by `load_prices` once a price source is configured."""
    from pfm.identity.application.membership import all_tenant_ids

    return sum(nightly_for(str(t)) for t in all_tenant_ids())


@shared_task(  # type: ignore[untyped-decorator]
    name="investments.fetch_prices", autoretry_for=(OSError,), retry_backoff=True, max_retries=3
)
def fetch_prices() -> dict[str, int]:
    """Fetch the configured published price files (after the publishers' usual posting time)."""
    from django.conf import settings
    from django.db import connection

    from pfm.common.clock import get_clock
    from pfm.investments.application import price_load

    sources = price_load.parse_sources(settings.INVESTMENT_PRICE_URLS)
    if not sources:
        return {}
    with connection.cursor() as cursor:
        cursor.execute("RESET ROLE")
    try:
        return price_load.refresh(sources, get_clock().now())
    finally:
        with connection.cursor() as cursor:
            cursor.execute(f"SET ROLE {settings.APP_DB_ROLE}")
