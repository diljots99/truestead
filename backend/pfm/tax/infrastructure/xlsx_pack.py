"""Excel renderer for the summary pack. Values come from the PackModel only."""

from __future__ import annotations

import io
from typing import Any

from openpyxl import Workbook  # type: ignore[import-untyped]
from openpyxl.styles import Font  # type: ignore[import-untyped]


def _rows(model: dict[str, Any]) -> list[tuple[str, list[list[str]]]]:
    est = model["estimate"]
    summary = [["Regime", "Taxable income", "Total tax"]] + [
        [r.capitalize(), est[r]["taxable_income"]["amount"], est[r]["total_tax"]["amount"]]
        for r in ("old", "new")
    ]
    summary += [
        [
            "Lower regime",
            est["comparison"]["lower_regime"],
            est["comparison"]["difference"]["amount"],
        ],
        ["Tax paid so far", (est.get("paid_so_far") or {}).get("amount", "0.00"), ""],
        [
            "Remaining or refund",
            (est.get("remaining_or_refund") or {}).get("amount", "0.00"),
            "refund" if est.get("expected_refund") else "to pay",
        ],
        ["PAN", model["pan"], ""],
        [
            "Rule set",
            f"v{est['rule_set']['version']} {est['rule_set']['approval_state']}",
            est["rule_set"]["content_hash"][:12],
        ],
        ["Statement", model["statement"], ""],
    ]
    sheets = [("Summary", summary)]
    for regime in ("old", "new"):
        lines = [["Head", "Line", "Section", "Amount", "Status"]]
        for head in est[regime]["heads"]:
            lines += [
                [
                    head["head"],
                    ln["label"],
                    ln["section_name"],
                    ln["amount"]["amount"],
                    ln["status"],
                ]
                for ln in head["lines"]
            ]
        lines += [
            [
                "deductions",
                ln["label"],
                ln["section_name"],
                ln["amount"]["amount"],
                "available" if ln["available"] else "not available",
            ]
            for ln in est[regime]["deductions"]
        ]
        sheets.append((f"{regime.capitalize()} regime", lines))
    flags = [["Kind", "Message"]] + [[f["kind"], f["message"]] for f in est.get("flags_for_ca", [])]
    flags += [[f["kind"], f["message"]] for f in est.get("needs_confirmation", [])]
    sheets.append(("Flags for your CA", flags))
    ais = [["Source", "Category", "Reported", "Platform", "Status"]] + [
        [
            i["source_name"],
            i["category"],
            i["reported_amount"]["amount"],
            (i.get("platform_amount") or {}).get("amount", ""),
            i["match_status"],
        ]
        for i in model["ais_unexplained"]
    ]
    sheets.append(("AIS differences", ais))
    return sheets


def render(model: dict[str, Any]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for title, rows in _rows(model):
        ws = wb.create_sheet(title[:31])
        for row in rows:
            ws.append(row)
        for cell in ws[1]:
            cell.font = Font(bold=True)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
