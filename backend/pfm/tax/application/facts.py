"""Assemble the engine's input from ports, parsed documents, owner entries and classifications.

Facts stay where they live (Principle I): nothing is copied into tax tables. Unknowns stay unknown:
a missing Form 16 gives provisional salary, an unknown joint share is excluded and listed as
needing confirmation, and a payment no section claims is listed as possibly eligible."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any

from pfm.tax.application import owner_entries, profile
from pfm.tax.application.ports import Ports, TaxDeducted, get_ports
from pfm.tax.domain import foreign
from pfm.tax.domain.rules.model import RuleSet
from pfm.tax.domain.types import (
    INFERRED,
    OWNER_ENTERED,
    VERIFIED,
    ZERO,
    DeductionItem,
    Facts,
    IncomeItem,
    LossItem,
    SalaryItem,
    SourceRef,
)
from pfm.tax.infrastructure import models as m


@dataclass
class Assembly:
    facts: Facts
    provisional: list[str] = field(default_factory=list)
    needs_confirmation: list[dict[str, Any]] = field(default_factory=list)
    flags_for_ca: list[dict[str, Any]] = field(default_factory=list)
    tds: list[TaxDeducted] = field(default_factory=list)
    foreign_listing: list[dict[str, str]] = field(default_factory=list)


def source_key(ref: SourceRef) -> str:
    return f"{ref.module}:{ref.kind}:{ref.id}"


def item_key(item: DeductionItem) -> str:
    if item.source_refs:
        return source_key(item.source_refs[0])
    return f"label:{item.label}"


def latest_classifications(person_id: uuid.UUID, fy: int) -> dict[str, m.DeductionClassification]:
    out: dict[str, m.DeductionClassification] = {}
    for row in m.DeductionClassification.objects.filter(
        person_id=person_id, financial_year=fy
    ).order_by("created_at", "id"):
        out[row.source_key] = row
    return out


def apply_classifications(
    items: list[DeductionItem], decisions: dict[str, m.DeductionClassification]
) -> list[DeductionItem]:
    out: list[DeductionItem] = []
    for item in items:
        d = decisions.get(item_key(item))
        if d is None:
            out.append(item)
        elif d.decision == "confirmed":
            out.append(replace(item, section=d.section, status=OWNER_ENTERED))
        # rejected items are left out of every section and every list
    return out


def flag(kind: str, message: str, refs: tuple[SourceRef, ...] = ()) -> dict[str, Any]:
    return {"kind": kind, "message": message, "source_refs": [r.as_dict() for r in refs]}


def assemble(
    person_id: uuid.UUID, fy: int, rules: RuleSet, as_of: dt.date, ports: Ports | None = None
) -> Assembly:
    ports = ports or get_ports()
    prof = profile.latest(person_id)
    entries = owner_entries.current(person_id, fy)
    provisional: list[str] = []
    needs: list[dict[str, Any]] = []
    ca: list[dict[str, Any]] = []
    tds: list[TaxDeducted] = []

    # Salary: a Form 16 wins; else the ledger's salary credits; else the owner's figure.
    forms = ports.documents.form16s(person_id, fy)
    if forms:
        salary = [
            SalaryItem(
                f.employer, f.gross_salary, VERIFIED, exemptions=dict(f.exemptions), tds=f.total_tds
            )
            for f in forms
        ]
        tds += [
            TaxDeducted(
                "tds_salary", f.employer, f.total_tds, "form16", f"salary:{f.employer.lower()}"
            )
            for f in forms
        ]
    else:
        salary = [replace(s, provisional=True) for s in ports.ledger.salary(person_id, fy)]
        if salary:
            provisional.append(
                "Salary comes from your recorded credits; add the Form 16 to confirm it."
            )
        tds += [t for t in ports.ledger.tax_deducted(person_id, fy) if t.kind == "tds_salary"]
    for e in entries:
        if e.kind == "gross_salary" and e.amount is not None:
            salary.append(
                SalaryItem(
                    e.label or "Salary (entered by you)", e.amount, OWNER_ENTERED, provisional=True
                )
            )
            provisional.append("Part of your salary is a figure you entered, not a Form 16.")
    if not salary:
        provisional.append("No salary found: add a Form 16 or enter your gross salary.")
    else:
        projected = ports.forecast.projected_other_income(person_id, fy, as_of)
        if projected > 0 and not forms:
            salary.append(
                SalaryItem(
                    "Projected salary to year end",
                    projected,
                    INFERRED,
                    projected=projected,
                    provisional=True,
                )
            )
            provisional.append("The rest of the year's salary is projected from your forecast.")

    income: list[IncomeItem] = []
    income += ports.ledger.other_income(person_id, fy)
    income += ports.deposits.interest(person_id, fy, prof.interest_basis if prof else "receipt")
    income += ports.investments.income(person_id, fy)
    for e in entries:
        if e.kind in ("other_income", "business_income") and e.amount is not None:
            income.append(
                IncomeItem(
                    e.label or "Income entered by you",
                    "business" if e.kind == "business_income" else "other",
                    e.amount,
                    OWNER_ENTERED,
                )
            )
    for label in ports.deposits.joint_unknown(person_id, fy):
        needs.append(
            flag("joint_share_unknown", f"{label}: confirm your share; left out until you do.")
        )

    deductions = (
        ports.ledger.deduction_payments(person_id, fy)
        + ports.loans.deductions(person_id, fy)
        + ports.investments.deductions(person_id, fy)
    )
    deductions = apply_classifications(deductions, latest_classifications(person_id, fy))

    losses = [
        LossItem(e.attrs["head"], e.amount, e.label or "Loss brought forward")
        for e in entries
        if e.kind == "loss_carry_forward" and e.amount is not None
    ]
    exemption_inputs: dict[str, Decimal] = {}
    for e in entries:
        if e.kind == "exemption_input" and e.amount is not None:
            key = e.attrs["exemption_id"]
            exemption_inputs[key] = exemption_inputs.get(key, ZERO) + e.amount
        if e.kind == "rent_paid":
            ca.append(
                flag(
                    "other",
                    "You entered rent paid. House-rent allowance is not computed here; "
                    "ask your chartered accountant.",
                )
            )
        if e.kind == "landlord" and not e.landlord_pan_last4 and (e.amount or ZERO) > 0:
            needs.append(flag("missing_landlord_pan", f"{e.label}: landlord PAN is missing."))
    for diff in ports.loans.certificate_differences(person_id, fy):
        ca.append(flag("interest_certificate_difference", diff))

    holdings = tuple(ports.deposits.foreign_accounts(person_id, fy)) + tuple(
        ports.investments.foreign_holdings(person_id, fy)
    )
    foreign_flag = foreign.income_flag(holdings, False)
    if foreign_flag:
        ca.append(flag("foreign_asset_report", foreign_flag))

    tds += ports.deposits.tax_deducted(person_id, fy) + ports.investments.tax_deducted(
        person_id, fy
    )
    facts = Facts(
        financial_year=fy,
        age=profile.age_at_year_end(prof, fy),
        salary=tuple(salary),
        properties=tuple(ports.loans.properties(person_id, fy)),
        gains=tuple(ports.investments.gains(person_id, fy)),
        income=tuple(income),
        deductions=tuple(deductions),
        losses=tuple(losses),
        exemption_inputs=exemption_inputs,
    )
    if prof is None or prof.date_of_birth is None:
        provisional.append(
            "No date of birth in your tax profile, so age-based limits are not applied."
        )
    return Assembly(facts, provisional, needs, ca, tds, foreign.listing(holdings, rules))
