"""Loans as document link targets, so statements, schedules and certificates attach to a loan."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from pfm.accounts.application import loan_port
from pfm.documents.application import targets
from pfm.identity.application.membership import Actor
from pfm.loans.infrastructure.models import Loan


class LoanTarget:
    kind = "loan"

    def exists(self, target_id: uuid.UUID) -> bool:
        return Loan.objects.filter(id=target_id).exists()

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        out = {}
        for loan in Loan.objects.filter(id__in=list(target_ids)):
            account = loan_port.system_loan_account(loan.financial_account_id)
            out[loan.id] = account.nickname if account else "Loan"
        return out

    def visible_to(self, actor: Actor, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        seen = loan_port.visible_ids(actor)
        return set(
            Loan.objects.filter(id__in=list(target_ids), financial_account_id__in=seen).values_list(
                "id", flat=True
            )
        )


def register_all() -> None:
    if LoanTarget.kind not in targets.kinds():
        targets.register(LoanTarget())
