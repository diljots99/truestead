"""PDF renderer for a rent receipt (reportlab). Plain text only; identifiers are never printed."""

from __future__ import annotations

import io
from dataclasses import dataclass

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table


@dataclass(frozen=True)
class ReceiptModel:
    number: int
    tenant_name: str
    property_name: str
    unit_name: str
    period_from: str
    period_to: str
    amount: str
    currency: str
    months: tuple[tuple[str, str], ...]
    issued_on: str


def render(model: ReceiptModel) -> bytes:
    styles = getSampleStyleSheet()
    story = [
        Paragraph(f"Rent receipt No. {model.number}", styles["Title"]),
        Paragraph(f"Issued on {model.issued_on}", styles["Normal"]),
        Spacer(1, 12),
        Paragraph(
            f"Received from {model.tenant_name} the sum of {model.currency} {model.amount} as rent "
            f"for {model.unit_name}, {model.property_name}, for {model.period_from} to "
            f"{model.period_to}.",
            styles["Normal"],
        ),
        Spacer(1, 12),
        Table([["Month", "Rent received"], *[[p, a] for p, a in model.months]]),
    ]
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4).build(story)
    return out.getvalue()
