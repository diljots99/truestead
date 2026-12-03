"""Unusual-spending alerts: evaluate, dismiss and "expected" suppression (FR-030 to FR-032)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.categorisation.application import public
from pfm.common import events
from pfm.common.clock import household_today
from pfm.common.money import Money
from pfm.common.problems import Conflict, NotVisible
from pfm.insights.application import settings
from pfm.insights.domain import detectors as d
from pfm.insights.infrastructure.models import AlertSuppression, SpendingAlert, SpendingAlertEntry
from pfm.ledger.application import queries
from pfm.ledger.infrastructure.models import Category, JournalEntry, JournalLine


class UnusualSpendingRaised:
    """Published for F10 (reminders)."""

    def __init__(self, tenant_id: uuid.UUID, alert_id: uuid.UUID, type_: str) -> None:
        self.tenant_id, self.alert_id, self.type = tenant_id, alert_id, type_


def _spends(since: dt.date) -> list[d.Spend]:
    payee_of = {e: info.id for e, info in public.payees_of_entries().items()}
    funding = {
        ln.entry_id: ln.ledger_account_id
        for ln in JournalLine.objects.filter(
            side="C", ledger_account__type__in=["asset", "liability"], entry__entry_date__gte=since
        )
    }
    out = []
    for ln in JournalLine.objects.filter(
        side="D",
        ledger_account__type="expense",
        entry__state="posted",
        entry__kind="expense",
        entry__entry_date__gte=since,
    ).select_related("entry"):
        out.append(
            d.Spend(
                ln.entry_id,
                ln.entry.entry_date,
                ln.amount,
                payee_of.get(ln.entry_id),
                funding.get(ln.entry_id),
                ln.entry.posted_at,
            )
        )
    return sorted(out, key=lambda s: (s.date, str(s.entry_id)))


def _suppressed(finding: d.Finding) -> bool:
    for row in AlertSuppression.objects.filter(type=finding.type):
        same = row.pattern_key == finding.pattern_key or finding.pattern_key.startswith(
            row.pattern_key + ":"
        )
        if same and (row.amount_min is None or finding.amount <= row.amount_min):
            return True
    return False


def _save(finding: d.Finding, message: str) -> SpendingAlert | None:
    if (
        _suppressed(finding)
        or SpendingAlert.objects.filter(pattern_key=finding.pattern_key).exists()
    ):
        return None  # a second alert is never raised for the same case
    alert = SpendingAlert.objects.create(
        type=finding.type,
        pattern_key=finding.pattern_key,
        message=message,
        explanation=finding.explanation,
        amount=finding.amount,
    )
    for entry_id in finding.entry_ids:
        SpendingAlertEntry.objects.create(alert=alert, entry_id=entry_id)
    from pfm.common.tenancy import current_tenant_id

    events.publish(UnusualSpendingRaised(current_tenant_id(), alert.id, alert.type))
    return alert  # type: ignore[no-any-return]


def evaluate(today: dt.date | None = None) -> list[SpendingAlert]:
    today = today or household_today()
    cfg = settings.get()
    on = set(cfg.detectors_enabled)
    raised: list[SpendingAlert] = []
    history_start = today - dt.timedelta(days=120)
    spends = _spends(history_start)
    first_seen = (
        JournalEntry.objects.order_by("entry_date").values_list("entry_date", flat=True).first()
    )
    recent = [s for s in spends if (today - s.date).days <= d.RECENCY_DAYS]
    for s in recent:
        earlier = [e for e in spends if e.date <= s.date and e.entry_id != s.entry_id]
        if "new_payee" in on:
            f = d.new_payee(
                s,
                [e for e in earlier if e.date < s.date or e.at != s.at],
                first_seen,
                cfg.new_payee_threshold,
            )
            if f and (
                a := _save(
                    f, f"First payment to a new payee: {Money(s.amount, 'INR').as_string()}."
                )
            ):
                raised.append(a)
        if "duplicate" in on:
            f = d.duplicate(s, earlier, cfg.duplicate_window_hours)
            if f and (
                a := _save(f, f"Possible duplicate charge of {Money(s.amount, 'INR').as_string()}.")
            ):
                raised.append(a)
    raised += _month_checks(today, cfg, on)
    return raised


def _month_start(day: dt.date, back: int) -> dt.date:
    index = day.year * 12 + day.month - 1 - back
    return dt.date(index // 12, index % 12 + 1, 1)


def _month_end(start: dt.date) -> dt.date:
    return _month_start(start, -1) - dt.timedelta(days=1)


def _month_checks(today: dt.date, cfg: Any, on: set[str]) -> list[SpendingAlert]:
    out: list[SpendingAlert] = []
    this = _month_start(today, 0)
    key = f"{this.year:04d}-{this.month:02d}"
    previous = [_month_start(today, i) for i in range(1, cfg.min_history_months + 1)]
    month_actuals = queries.category_actuals(this, today)
    history: dict[dt.date, dict[uuid.UUID, Decimal]] = {
        m: queries.category_actuals(m, _month_end(m)) for m in previous
    }
    names = {c.id: c for c in Category.objects.all()}
    fee_ids = {c.id for c in names.values() if c.template_ref.startswith("exp.fees")}
    if "category_spike" in on:
        for cid, value in month_actuals.items():
            cat = names[cid]
            if cat.kind != "expense" or cat.is_uncategorised or cid in fee_ids:
                continue
            f = d.category_spike(
                cid,
                key,
                value,
                [history[m].get(cid, Decimal(0)) for m in previous],
                cfg.category_band_percent,
                cfg.category_band_floor,
                cfg.min_history_months,
            )
            if f and (a := _save(f, f"{cat.name} spending is well above its recent average.")):
                out.append(a)
    if "fee_spike" in on:
        fees = sum((month_actuals.get(c, Decimal(0)) for c in fee_ids), Decimal(0))
        prev = [sum((history[m].get(c, Decimal(0)) for c in fee_ids), Decimal(0)) for m in previous]
        f = d.fee_spike(key, fees, prev, cfg.fee_band_percent, cfg.min_history_months)
        if f and (a := _save(f, "Bank charges are well above their recent average.")):
            out.append(a)
    return out


def as_json(a: SpendingAlert) -> dict[str, Any]:
    return {
        "id": str(a.id),
        "type": a.type,
        "state": a.state,
        "message": a.message,
        "explanation": a.explanation,
        "amount": str(a.amount) if a.amount is not None else None,
        "entry_ids": [str(e) for e in a.entries.values_list("entry_id", flat=True)],
        "created_at": a.created_at.isoformat(),
    }


def list_alerts(state: str = "open") -> list[SpendingAlert]:
    return list(SpendingAlert.objects.filter(state=state).order_by("-created_at"))


def get(alert_id: uuid.UUID) -> SpendingAlert:
    a = SpendingAlert.objects.filter(id=alert_id).first()
    if a is None:
        raise NotVisible("No such alert.")
    return a  # type: ignore[no-any-return]


@transaction.atomic
def dismiss(alert: SpendingAlert, audit: AuditActor) -> SpendingAlert:
    if alert.state != "open":
        raise Conflict(f"This alert is already {alert.state}.")
    alert.state = "dismissed"
    alert.save()
    record_audit(audit, "dismiss", "spending_alert", alert.id)
    return alert


@transaction.atomic
def mark_expected(alert: SpendingAlert, audit: AuditActor) -> SpendingAlert:
    """Suppress this pattern: the payee for new payees, the case for the others (Q6 default)."""
    if alert.state != "open":
        raise Conflict(f"This alert is already {alert.state}.")
    alert.state = "expected"
    alert.save()
    AlertSuppression.objects.get_or_create(
        type=alert.type,
        pattern_key=alert.pattern_key,
        defaults={"amount_min": alert.amount if alert.type == "fee_spike" else None},
    )
    record_audit(audit, "expected", "spending_alert", alert.id)
    return alert
