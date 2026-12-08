"""Break detection: a posting that changes a reconciled statement's balance flags it (FR-016, T053).

Runs inside the posting's own transaction, through the ledger's `EntriesPosted` event, so a
reconciliation can never be silently invalidated.
"""

from __future__ import annotations

import uuid

from pfm.accounts.application import statements
from pfm.accounts.domain import reconciliation as rules
from pfm.accounts.infrastructure.models import FinancialAccount, Statement
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.money import Money
from pfm.ledger.application import accounts_port
from pfm.ledger.application.events import EntriesPosted

SYSTEM = AuditActor("system", "reconciliation", "system", "")


def flag_broken(statement: Statement, cause_entry_id: uuid.UUID | None, reason: str | None) -> None:
    """Mark one reconciled statement broken, with the entry that caused it, and record it."""
    statement.state = rules.next_state("break", statement.state)
    statement.save()
    ledger = accounts_port.balances([statement.account.ledger_account_id], statement.period_end)[
        statement.account.ledger_account_id
    ]
    difference = Money(ledger.amount - statement.closing_balance, statement.currency)
    statements.add_event(
        statement,
        "broken",
        SYSTEM,
        cause_entry_id=cause_entry_id,
        difference=difference,
        reason=reason,
    )
    record_audit(
        SYSTEM,
        "break",
        "statement",
        statement.id,
        after={
            "cause_entry_id": str(cause_entry_id) if cause_entry_id else None,
            "difference": difference.as_string(),
            "reason": reason,
        },
    )


def on_entries_posted(event: EntriesPosted) -> None:
    """Flag every reconciled statement the posting touches."""
    touched = {account_id for account_id, _ in event.lines}
    for account in FinancialAccount.objects.filter(ledger_account_id__in=touched):
        reconciled = list(
            Statement.objects.select_related("account")
            .filter(account=account, state=rules.RECONCILED)
            .order_by("period_end")
        )
        rows = [(s.period_start, s.period_end, s.state) for s in reconciled]
        for index in sorted(rules.statements_broken_by(rows, event.entry_date)):
            flag_broken(reconciled[index], event.entry_id, None)


def on_entries_posted_batch(batch: list[EntriesPosted]) -> None:
    """`on_entries_posted` for every entry of a bulk posting, reading each account's reconciled
    statements once and dropping a statement from the list as soon as it is flagged."""
    touched = {account_id for event in batch for account_id, _ in event.lines}
    reconciled: dict[uuid.UUID, list[Statement]] = {}
    for account in FinancialAccount.objects.filter(ledger_account_id__in=touched):
        reconciled[account.ledger_account_id] = list(
            Statement.objects.select_related("account")
            .filter(account=account, state=rules.RECONCILED)
            .order_by("period_end")
        )
    for event in batch:
        for account_id in {a for a, _ in event.lines} & reconciled.keys():
            current = reconciled[account_id]
            rows = [(s.period_start, s.period_end, s.state) for s in current]
            broken = sorted(rules.statements_broken_by(rows, event.entry_date))
            for index in broken:
                flag_broken(current[index], event.entry_id, None)
            reconciled[account_id] = [s for i, s in enumerate(current) if i not in broken]


def verify_all_households() -> int:
    """The nightly second line of defence: recompute every reconciled statement's ledger balance
    and flag any that no longer matches, in case a change got past the event (T054)."""
    from pfm.common.tenancy import tenant_context
    from pfm.identity.application.membership import all_tenant_ids

    flagged = 0
    for tenant_id in all_tenant_ids():
        with tenant_context(tenant_id):
            flagged += verify_household()
    return flagged


def verify_household() -> int:
    flagged = 0
    for statement in Statement.objects.select_related("account").filter(state=rules.RECONCILED):
        ledger = accounts_port.balances(
            [statement.account.ledger_account_id], statement.period_end
        )[statement.account.ledger_account_id]
        if ledger.amount != statement.closing_balance:
            flag_broken(statement, None, "The ledger balance changed outside a normal posting.")
            flagged += 1
    return flagged
