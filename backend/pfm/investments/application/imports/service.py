"""Statement kinds for investments (F03 port, contracts/ingestion-port.md).

A reader hands over `Extraction.fields["sections"]` (one per scheme, holding or account:
`key`, `opening`, `closing`, `added`, `removed`, `decimals`, or for EPF/PPF the money form with
`contributions`, `interest`, `withdrawals`) and `fields["transactions"]` (dicts with `holding_ref`,
`type`, `trade_date`, `quantity`, `price` or `gross_amount`). The gate checks every section
balances; nothing posts unless every section does (FR-006). Posting records each transaction once,
by its natural key, so a re-import adds nothing.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pfm.ingestion.application.kinds import Extraction, GateResult
from pfm.investments.application import transactions as txns
from pfm.investments.domain import dedup, gates
from pfm.investments.infrastructure.models import Holding

KINDS = (
    "cas_mf",
    "cas_demat",
    "epf_passbook",
    "nps_statement",
    "broker_tradebook",
    "broker_holdings",
)
MONEY_KINDS = {"epf_passbook"}
READERS: dict[str, list[dict[str, Any]]] = {}  # reader definitions need real statements (pending)


def _dec(value: Any) -> Decimal:
    return Decimal(str(value or 0))


def _check(section: dict[str, Any], money: bool) -> gates.GateCheck:
    if money:
        return gates.money_gate(
            _dec(section.get("opening")),
            _dec(section.get("contributions")),
            _dec(section.get("interest")),
            _dec(section.get("withdrawals")),
            _dec(section.get("closing")),
        )
    return gates.unit_gate(
        _dec(section.get("opening")),
        _dec(section.get("added")),
        _dec(section.get("removed")),
        _dec(section.get("closing")),
        int(section.get("decimals", 3)),
    )


def gate_for(kind: str):  # type: ignore[no-untyped-def]
    money = kind in MONEY_KINDS

    def gate(extracted: Extraction) -> GateResult:
        sections: list[dict[str, Any]] = list(extracted.fields.get("sections", []))
        if not sections:
            return GateResult(False, "No balances were read from this statement.")
        checks = tuple((str(s.get("key", "")), _check(s, money).passed) for s in sections)
        failed = [name for name, ok in checks if not ok]
        if failed:
            return GateResult(
                False, "These do not balance: " + ", ".join(failed) + ".", checks=checks
            )
        return GateResult(True, checks=checks)

    return gate


def apply_for(kind: str):  # type: ignore[no-untyped-def]
    def apply(extracted: Extraction, import_id: uuid.UUID) -> None:
        """Record the statement's transactions. The caller (F03) runs this in its own
        transaction under the confirming user's actor; see `confirm`."""
        from pfm.investments.application.imports import confirm

        confirm.apply(kind, extracted, import_id)

    return apply


def key_for(holding_ref: str, row: dict[str, Any]) -> str:
    return dedup.natural_key(
        holding_ref,
        dt.date.fromisoformat(str(row["trade_date"])),
        str(row["type"]),
        None if row.get("quantity") is None else _dec(row["quantity"]),
        None if row.get("gross_amount") is None else _dec(row["gross_amount"]),
        str(row.get("reference", "")),
    )


def holdings_by_ref() -> dict[str, Holding]:
    return {h.account_ref_last4 or str(h.id): h for h in Holding.objects.all()}


__all__ = ["KINDS", "Extraction", "apply_for", "gate_for", "key_for", "txns"]
