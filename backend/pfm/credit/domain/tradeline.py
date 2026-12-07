"""Inputs for the keyed hashes that give an account or an enquiry a stable identity (research R8).

The hash itself is made in the infrastructure layer with the household's key; the domain only fixes
what goes into it, so the same printed fields always give the same key.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.credit.domain import lenders


def tradeline_input(
    bureau: str,
    lender_name: str,
    account_type: str,
    open_date: dt.date | None,
    number_masked: str | None,
) -> str:
    return "|".join(
        [
            "tl",
            bureau,
            lenders.normalise(lender_name),
            account_type.strip().lower(),
            open_date.isoformat() if open_date else "",
            (number_masked or "").replace(" ", "").upper(),
        ]
    )


def enquiry_input(
    bureau: str,
    enquiry_date: dt.date,
    lender_name: str,
    purpose: str | None,
    amount: Decimal | None,
) -> str:
    return "|".join(
        [
            "eq",
            bureau,
            enquiry_date.isoformat(),
            lenders.normalise(lender_name),
            (purpose or "").strip().lower(),
            f"{amount:.2f}" if amount is not None else "",
        ]
    )


def report_ref_input(
    bureau: str,
    report_ref: str | None,
    report_date: dt.date | None,
    score: int | None,
    account_count: int,
    enquiry_count: int,
) -> str:
    """The bureau's report number when printed, else the fallback of research R14."""
    day = report_date.isoformat() if report_date else ""
    if report_ref:
        return f"ref|{bureau}|{report_ref.strip().upper()}|{day}"
    shown = score if score is not None else ""
    return f"fallback|{bureau}|{day}|{shown}|{account_count}|{enquiry_count}"
