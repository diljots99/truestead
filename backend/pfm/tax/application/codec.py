"""Freeze and thaw the engine's input facts (snapshots reproduce from stored inputs, SC-003).
No PAN is ever part of the facts."""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from decimal import Decimal
from typing import Any

from pfm.tax.domain import types as t


def dump(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: dump(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, Decimal):
        return f"{value:f}"
    if isinstance(value, (tuple, list)):
        return [dump(v) for v in value]
    if isinstance(value, dict):
        return {k: dump(v) for k, v in value.items()}
    return value


def _refs(rows: list[dict[str, str]]) -> tuple[t.SourceRef, ...]:
    return tuple(t.SourceRef(**r) for r in rows)


def _dec(row: dict[str, Any], *names: str) -> dict[str, Any]:
    out = dict(row)
    for n in names:
        out[n] = Decimal(out[n])
    return out


def load(data: dict[str, Any]) -> t.Facts:
    def build(cls: Any, rows: list[dict[str, Any]], *decimals: str) -> tuple[Any, ...]:
        out = []
        for row in rows:
            r = _dec(row, *decimals)
            r["source_refs"] = _refs(r.get("source_refs", []))
            out.append(cls(**r))
        return tuple(out)

    salary = []
    for row in data["salary"]:
        r = _dec(row, "gross", "projected", "tds")
        r["exemptions"] = {k: Decimal(v) for k, v in r["exemptions"].items()}
        r["source_refs"] = _refs(r["source_refs"])
        salary.append(t.SalaryItem(**r))
    return t.Facts(
        financial_year=data["financial_year"],
        age=data["age"],
        salary=tuple(salary),
        properties=build(
            t.PropertyItem, data["properties"], "rent_received", "municipal_tax", "interest_paid"
        ),
        gains=build(t.GainItem, data["gains"], "proceeds", "cost"),
        income=build(t.IncomeItem, data["income"], "amount", "projected", "tds"),
        deductions=build(t.DeductionItem, data["deductions"], "amount"),
        losses=tuple(
            t.LossItem(x["head"], Decimal(x["amount"]), x["label"]) for x in data["losses"]
        ),
        exemption_inputs={k: Decimal(v) for k, v in data["exemption_inputs"].items()},
    )
