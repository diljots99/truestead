"""Tenant-scoped persistence for runs and their detail rows (T016, T036).

The models' default manager fails closed without a household; PostgreSQL row-level security is
the second layer. Detail rows are written in bulk, in the same transaction as their run.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.db import connection, transaction

from pfm.common.tenancy import current_tenant_id
from pfm.forecast.domain import model as m
from pfm.forecast.infrastructure import models


def try_lock() -> bool:
    """One run per household at a time (R12): a transaction-scoped advisory lock."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_try_advisory_xact_lock(hashtextextended(%s, 1))",
            [f"forecast:{current_tenant_id()}"],
        )
        return bool(cursor.fetchone()[0])


def current_run() -> models.ForecastRun | None:
    run: models.ForecastRun | None = models.ForecastRun.objects.filter(
        scope="base", role="current"
    ).first()
    return run


def latest_failure_after(moment: dt.datetime) -> models.ForecastRun | None:
    qs = models.ForecastRun.objects.filter(role="failed", computed_at__gt=moment)
    return qs.order_by("-computed_at").first()


def store_run(
    *,
    role: str,
    trigger: str,
    as_of: dt.date,
    snapshot_plain: dict[str, Any] | None,
    input_hash: str,
    result: m.Result | None,
    headline: dict[str, Any],
    duration_ms: int,
    failure_reason: str | None = None,
) -> models.ForecastRun:
    with transaction.atomic():
        if role == "current":
            models.ForecastRun.objects.filter(scope="base", role="current").update(
                role="superseded"
            )
        run: models.ForecastRun = models.ForecastRun.objects.create(
            role=role,
            trigger=trigger,
            as_of_date=as_of,
            engine_version=m.ENGINE_VERSION,
            input_hash=input_hash,
            snapshot=snapshot_plain,
            result_hash="" if result is None else _hash(result),
            assumptions=[] if result is None else m.to_plain(result.assumptions),
            headline=headline,
            failure_reason=failure_reason,
            duration_ms=duration_ms,
        )
        if role == "current" and result is not None:
            _details(run, result)
        return run


def _hash(result: m.Result) -> str:
    import hashlib

    return hashlib.sha256(m.result_json(result).encode()).hexdigest()


def result_hash(result: m.Result) -> str:
    return _hash(result)


def _details(run: models.ForecastRun, result: m.Result) -> None:
    models.ProjectedItem.objects.bulk_create(
        [
            models.ProjectedItem(
                run=run,
                tenant_id=run.tenant_id,
                item_date=i.item_date,
                account_id=i.account_id,
                direction=i.direction,
                amount=i.amount,
                low_amount=i.low_amount,
                high_amount=i.high_amount,
                exactness=i.exactness,
                status=i.status,
                source_kind=i.source_kind,
                source_ref=i.source_ref,
                label=i.label,
                commitment_class=i.commitment_class,
                expense_amount=i.expense_amount,
                income_amount=i.income_amount,
            )
            for i in result.items
        ],
        batch_size=1000,
    )
    models.ProjectedBalance.objects.bulk_create(
        [
            models.ProjectedBalance(
                run=run,
                tenant_id=run.tenant_id,
                series=b.series,
                account_id=b.account_id,
                day=b.day,
                granularity=b.granularity,
                expected=b.expected,
                low=b.low,
                high=b.high,
                lowest_in_period=b.lowest_in_period,
            )
            for b in result.balances
        ],
        batch_size=1000,
    )
    models.SpendingEstimate.objects.bulk_create(
        [
            models.SpendingEstimate(
                run=run,
                tenant_id=run.tenant_id,
                category_id=e.category_id,
                funding=e.funding,
                months_used=e.months_used,
                typical_monthly=e.typical_monthly,
                low_monthly=e.low_monthly,
                high_monthly=e.high_monthly,
                outlier_entry_ids=list(e.outlier_entry_ids),
                included_outlier_entry_ids=list(e.included_outlier_entry_ids),
            )
            for e in result.spending
        ]
    )
