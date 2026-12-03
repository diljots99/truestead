"""Auto-debit low-balance check (US7, FR-026, SC-007).

For each paying account and due date, adds up the auto-debits due on or before that date and
compares with the latest ledger balance. A warning says what is short and how old the balance is;
nothing is paid or moved (FR-029). The daily run warns the responsible member and the owner once
per occurrence, three days ahead.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from pfm.common.clock import get_clock, household_today
from pfm.identity.application.membership import Actor
from pfm.notifications.application import publish
from pfm.obligations.application import mandates, ports, read_model, reminders, visibility
from pfm.obligations.domain import low_balance as rule
from pfm.obligations.infrastructure.models import Occurrence

LEAD_DAYS = 3
HORIZON_DAYS = 7
AUTOPAY = ("nach", "upi_autopay", "card_si")


def due_items(today: dt.date, horizon: int, obligation_filter: Any = None) -> list[Occurrence]:
    qs = (
        Occurrence.objects.filter(
            state__in=["expected", "received"],
            due_date__gte=today,
            due_date__lte=today + dt.timedelta(days=horizon),
            obligation__state="active",
            terms__payment_method__in=AUTOPAY,
            terms__paying_account_id__isnull=False,
        )
        .select_related("obligation", "terms")
        .order_by("due_date")
    )
    if obligation_filter is not None:
        qs = qs.filter(obligation__in=obligation_filter)
    open_rows = read_model.summaries(qs, today)
    open_ids = {
        r["id"] for r in open_rows if r["status"] in ("expected", "received", "partly_paid")
    }
    return [o for o in qs if str(o.id) in open_ids]


def _item(occ: Occurrence, today: dt.date) -> rule.AutopayItem:
    return rule.AutopayItem(
        occ.amount, mandates.active_max(occ.obligation_id, today), occ.terms.estimate
    )


def checks(
    today: dt.date, occurrences: list[Occurrence]
) -> list[tuple[uuid.UUID, dt.date, rule.Check, Any]]:
    """One check per (paying account, due date), cumulative over earlier due dates."""
    by_account: dict[uuid.UUID, list[Occurrence]] = {}
    for occ in occurrences:
        by_account.setdefault(occ.terms.paying_account_id, []).append(occ)  # type: ignore[arg-type]
    out = []
    for account, rows in by_account.items():
        info = ports.balances().balance_as_of(account, today)
        for due in sorted({o.due_date for o in rows}):
            upto = [o for o in rows if o.due_date <= due]
            out.append(
                (
                    account,
                    due,
                    rule.check([_item(o, today) for o in upto], info.balance, info.as_of, today),
                    info,
                )
            )
    return out


def preview(actor: Actor) -> list[dict[str, Any]]:
    today = household_today()
    items = due_items(today, HORIZON_DAYS, visibility.visible_obligations(actor))
    result = []
    for account, due, check, info in checks(today, items):
        result.append(
            {
                "paying_account_id": str(account),
                "due_date": due,
                "balance": read_model.money_json(info.balance),
                "balance_as_of": info.as_of,
                "balance_may_be_out_of_date": check.stale,
                "amount_due_total": read_model.money_json(check.total),
                "unknown_amount_count": check.unknown_count,
                "shortfall": read_model.money_json(check.shortfall),
            }
        )
    return result


def run_daily(today: dt.date | None = None) -> int:
    """Publish a low-balance alert for each at-risk occurrence. Returns alerts published."""
    day = today or household_today()
    now = get_clock().now()
    items = due_items(day, LEAD_DAYS)
    sent = 0
    owners = reminders.owner_ids()
    for _account, due, check, _info in checks(day, items):
        if not check.warn:
            continue
        for occ in (o for o in items if o.due_date == due):
            recipients = {occ.terms.responsible_person_id, *owners}
            for member in sorted(recipients, key=str):
                if not reminders.reachable(member):
                    continue
                publish.publish_alert(
                    member,
                    "low_balance",
                    now,
                    [{"ref_type": "occurrence", "ref_id": occ.id}],
                    f"autopay:{occ.id}:{member}",
                )
                sent += 1
    return sent
