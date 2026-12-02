"""Accounts' document link targets: financial accounts and statements (F09 research R3).

Registered at startup in `apps.py`. They answer whether a record exists, what to call it and
which of a batch the caller may see (the F02 per-member account visibility).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from pfm.accounts.application import accounts
from pfm.accounts.infrastructure.models import FinancialAccount, Statement
from pfm.documents.application import targets
from pfm.identity.application.membership import Actor


class FinancialAccountTarget:
    kind = "financial_account"

    def exists(self, target_id: uuid.UUID) -> bool:
        return FinancialAccount.objects.filter(id=target_id).exists()

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        return dict(
            FinancialAccount.objects.filter(id__in=list(target_ids)).values_list("id", "nickname")
        )

    def visible_to(self, actor: Actor, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        return set(target_ids) & set(accounts.list_visible_account_ids(actor))


class StatementTarget:
    kind = "statement"

    def exists(self, target_id: uuid.UUID) -> bool:
        return Statement.objects.filter(id=target_id).exists()

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        rows = Statement.objects.filter(id__in=list(target_ids)).select_related("account")
        return {
            r.id: f"{r.account.nickname}: {r.period_start:%d %b %Y} to {r.period_end:%d %b %Y}"
            for r in rows
        }

    def visible_to(self, actor: Actor, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        seen = accounts.list_visible_account_ids(actor)
        return set(
            Statement.objects.filter(id__in=list(target_ids), account_id__in=seen).values_list(
                "id", flat=True
            )
        )


def register_all() -> None:
    for target in (FinancialAccountTarget(), StatementTarget()):
        if target.kind not in targets.kinds():
            targets.register(target)
