"""The daily evaluation (research R4): lapse, grace, renewal and stale-value alerts."""

from __future__ import annotations

import datetime as dt

from pfm.audit.application.services import SYSTEM, record_audit
from pfm.insurance.application import policies, settings, state, values
from pfm.insurance.application.ports import AlertSpec, get_ports
from pfm.insurance.domain import alerts as rules
from pfm.insurance.domain import values as value_rules
from pfm.insurance.infrastructure.models import Policy, PremiumDue, PremiumPayment


def _label(p: Policy) -> str:
    return f"{p.insurer_name} {p.policy_type.replace('_', ' ')}"


def evaluate(today: dt.date | None = None) -> int:
    """Raise every alert that should exist today. Returns how many were handed to the port."""
    today = today or policies.today()
    cfg = settings.get()
    ports = get_ports()
    raised = 0
    for policy in Policy.objects.filter(void_reason=None):
        status = state.policy_status(policy, today)
        closed = status in ("matured", "surrendered", "cancelled", "lapsed")
        if not closed:
            for due in PremiumDue.objects.filter(policy=policy):
                planned = rules.plan_due_alerts(
                    rules.DueState(
                        str(policy.id),
                        str(due.id),
                        due.due_date,
                        due.grace_end_date,
                        state.is_paid(due),
                        due.skipped_reason is not None,
                    ),
                    today,
                    cfg.urgent_days_before_grace_end,
                )
                for alert in planned:
                    ports.obligations.raise_alert(
                        AlertSpec(alert.type, alert.dedupe_key, _label(policy), alert.due_date)
                    )
                    raised += 1
        for alert in rules.plan_renewal_alerts(
            policy_id=str(policy.id),
            renewal_date=policy.renewal_date,
            today=today,
            offsets=tuple(cfg.renewal_reminder_days or (30, 7)),
            renewed=state.renewed(policy),
            closed=closed,
        ):
            ports.obligations.raise_alert(
                AlertSpec(alert.type, alert.dedupe_key, _label(policy), alert.due_date)
            )
            raised += 1
        if policy.treatment == "savings" and not closed:
            latest = values.latest_on(policy, today)
            if latest is not None and value_rules.is_stale(
                latest.as_of_date, today, cfg.stale_value_months
            ):
                ports.obligations.raise_alert(
                    AlertSpec(
                        "stated_value_stale",
                        f"{policy.id}:stale:{latest.as_of_date.isoformat()}",
                        _label(policy),
                        latest.as_of_date,
                    )
                )
                raised += 1
    return raised


def verify_payments() -> list[str]:
    """Matched payments whose entry is no longer posted (for example corrected); each is audited."""
    ports = get_ports()
    broken = []
    for pay in PremiumPayment.objects.filter(voided_at=None):
        entry = ports.ledger.get_entry(pay.entry_id)
        if entry is None or not entry.posted:
            broken.append(str(pay.id))
            record_audit(SYSTEM, "payment_entry_missing", "insurance_premium_payment", pay.id)
    return broken
