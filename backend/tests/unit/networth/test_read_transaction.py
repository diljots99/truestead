"""The consistent-read helper (R18): a fresh transaction is REPEATABLE READ and read-only."""

from __future__ import annotations

from unittest import mock

from pfm.networth.application import context


def run(in_atomic: bool) -> list[str]:
    statements: list[str] = []
    fake = mock.MagicMock()
    fake.in_atomic_block = in_atomic
    fake.cursor.return_value.__enter__.return_value.execute.side_effect = statements.append
    with (
        mock.patch.object(context, "connection", fake),
        mock.patch.object(context.transaction, "atomic"),
    ):
        with context.read_transaction():
            pass
    return statements


def test_an_outermost_read_sets_repeatable_read_read_only() -> None:
    assert run(False) == ["SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"]


def test_inside_an_outer_transaction_it_is_a_savepoint_only() -> None:
    assert run(True) == []
