"""A long statement is marked cleared in chunks the bulk limit accepts."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any
from unittest import mock

from pfm.accounts.application import clearing, ingestion_support


def test_a_statement_longer_than_the_bulk_limit_is_cleared_in_chunks() -> None:
    sizes: list[int] = []

    def apply(*args: Any) -> int:
        sizes.append(len(args[4]))
        return len(args[4])

    ids = [uuid.uuid4() for _ in range(clearing.MAX_ITEMS * 2 + 41)]
    with (
        mock.patch.object(ingestion_support, "FinancialAccount") as account,
        mock.patch.object(
            ingestion_support.ingestion_port, "line_ids_on_account", return_value=ids
        ),
        mock.patch.object(ingestion_support, "transaction"),
        mock.patch.object(clearing, "apply", side_effect=apply),
    ):
        account.objects.get.return_value = SimpleNamespace(ledger_account_id=uuid.uuid4())
        statement: Any = SimpleNamespace(account_id=uuid.uuid4())
        changed = ingestion_support.mark_cleared(
            mock.sentinel.actor, mock.sentinel.audit, statement, [uuid.uuid4()]
        )
    assert changed == len(ids)
    assert sizes == [clearing.MAX_ITEMS, clearing.MAX_ITEMS, 41]
