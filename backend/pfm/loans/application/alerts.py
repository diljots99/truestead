"""Gold-rate and commitment alerts with hysteresis (US7, research R17). Events carry the loan id,
the kind of alert and a date: no loan number and no amount."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.accounts.application import loan_port
from pfm.common.clock import get_clock
from pfm.identity.application.membership import current_tenant
from pfm.loans.application import core, events, ltv, ports
from pfm.loans.domain import ltv as domain
from pfm.loans.infrastructure.models import Loan, LoanAlertState


def _step(
    loan: Loan, kind: str, ratio: Decimal | None, threshold: Decimal | None, day: dt.date
) -> bool:
    state, _ = LoanAlertState.objects.get_or_create(
        loan=loan, kind=kind, defaults={"created_by": "system"}
    )
    raise_now, armed = domain.next_alert(state.armed, ratio, threshold)
    state.armed = armed
    state.last_ratio = ratio
    if raise_now:
        state.last_alerted_at = get_clock().now()
        ports.alerts().publish(events.LoanAlertRaised(current_tenant().id, loan.id, kind, day))
    state.save()
    return raise_now


def evaluate_loan(loan: Loan, day: dt.date | None = None) -> list[str]:
    """Re-check one gold loan. Returns the kinds of alert raised now."""
    day = day or core.today()
    if loan.kind != Loan.Kind.GOLD or loan.lifecycle != Loan.Lifecycle.ACTIVE:
        return []
    account = loan_port.system_loan_account(loan.financial_account_id)
    assert account is not None
    result = ltv.compute(loan, account, day)
    raised = []
    if _step(loan, "ltv_warning", result.ltv_percent, result.warning_percent, day):
        raised.append("ltv_warning")
    if result.max_percent is not None and _step(
        loan, "ltv_limit", result.ltv_percent, result.max_percent, day
    ):
        raised.append("ltv_limit")
    return raised


def evaluate_all(day: dt.date | None = None) -> int:
    """The daily fallback and the `GoldRatePublished` handler: every active gold loan."""
    return sum(len(evaluate_loan(loan, day)) for loan in Loan.objects.filter(kind=Loan.Kind.GOLD))


def on_gold_rate_published(event: events.GoldRatePublished) -> None:
    from pfm.common.tenancy import tenant_context

    with tenant_context(event.tenant_id):
        evaluate_all(event.rate_date)
