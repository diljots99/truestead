"""PDF renderer for the summary pack (reportlab)."""

from __future__ import annotations

import io
from typing import Any

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table


def render(model: dict[str, Any]) -> bytes:
    styles = getSampleStyleSheet()
    est = model["estimate"]
    story: list[Any] = [
        Paragraph(model["title"], styles["Title"]),
        Paragraph(model["statement"], styles["Italic"]),
        Paragraph(f"PAN: {model['pan']}", styles["Normal"]),
        Paragraph(
            f"Rules: version {est['rule_set']['version']}, {est['rule_set']['approval_state']}",
            styles["Normal"],
        ),
        Spacer(1, 12),
    ]
    rows = [["", "Old regime", "New regime"]]
    for label, key in (
        ("Gross total income", "gross_total_income"),
        ("Taxable income", "taxable_income"),
        ("Tax before rebate", "tax_before_rebate"),
        ("Rebate", "rebate"),
        ("Surcharge", "surcharge"),
        ("Cess", "cess"),
        ("Total tax", "total_tax"),
    ):
        rows.append([label, est["old"][key]["amount"], est["new"][key]["amount"]])
    story += [Table(rows), Spacer(1, 12)]
    story.append(
        Paragraph(
            f"Lower regime: {est['comparison']['lower_regime']} "
            f"(by {est['comparison']['difference']['amount']}).",
            styles["Normal"],
        )
    )
    for flag in est.get("flags_for_ca", []) + est.get("needs_confirmation", []):
        story.append(Paragraph(f"Flag: {flag['message']}", styles["Normal"]))
    if model["ais_unexplained"]:
        story.append(Paragraph("AIS differences not yet explained", styles["Heading2"]))
        for i in model["ais_unexplained"]:
            story.append(
                Paragraph(
                    f"{i['source_name']}: reported {i['reported_amount']['amount']}",
                    styles["Normal"],
                )
            )
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4).build(story)
    return out.getvalue()
