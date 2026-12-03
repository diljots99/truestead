"""T022, T067: the three issuers' golden summaries and the EMI fixture, through the public ports."""

from __future__ import annotations

import datetime as dt
import json
import pathlib
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.cards.application import dto, emi, public
from pfm.cards.infrastructure.models import EmiPlan
from tests.integration.cards.conftest import (
    bank,  # noqa: F401
    card,  # noqa: F401
    folks,  # noqa: F401
    make_card,
    vault_document,
)

pytestmark = pytest.mark.django_db
FIXTURES = pathlib.Path(__file__).resolve().parents[4] / "tests/fixtures/anonymised/f19"
D = Decimal


def load(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def summary_of(data: dict[str, Any]) -> dto.CardSummary:
    day = dt.date.fromisoformat
    return dto.CardSummary(
        statement_date=day(data["statement_date"]),
        due_date=day(data["due_date"]),
        opening=D(data["opening"]),
        purchases=D(data["purchases"]),
        emis_billed=D(data["emis_billed"]),
        interest=D(data["interest"]),
        fees=D(data["fees"]),
        taxes=D(data["taxes"]),
        payments_credits=D(data["payments_credits"]),
        total_due=D(data["total_due"]),
        minimum_due=D(data["minimum_due"]),
    )


@pytest.mark.parametrize("issuer", ["onecard", "slice", "sbicard"])
def test_each_issuers_summary_balances_and_is_stored_exactly(owner_client, folks, issuer) -> None:  # noqa: F811
    data = load(f"{issuer}_summary.json")
    account = make_card(owner_client, folks, issuer.title(), "1111", "100000.00")
    summary = summary_of(data)
    assert public.check_summary(uuid.UUID(account["id"]), summary).balanced
    result = public.record_statement(
        uuid.UUID(account["id"]), summary, dto.DocumentRef(vault_document(issuer)), []
    )
    shown = owner_client.get(
        f"/api/v1/cards/{account['id']}/statements/{result.statement_id}"
    ).json()
    for key in (
        "opening_balance",
        "purchases",
        "emis_billed",
        "interest",
        "fees",
        "taxes",
        "payments_credits",
        "total_due",
        "minimum_due",
    ):
        stated = data[{"opening_balance": "opening"}.get(key, key)]
        assert shown[key]["amount"] == stated, key
    assert (shown["due_date"], shown["fact_status"]) == (data["due_date"], "verified")


def test_one_paisa_off_is_refused_for_every_issuer(owner_client, folks) -> None:  # noqa: F811
    account = make_card(owner_client, folks)
    for issuer in ("onecard", "slice", "sbicard"):
        data = load(f"{issuer}_summary.json")
        data["total_due"] = str(D(data["total_due"]) + D("0.01"))
        assert not public.check_summary(uuid.UUID(account["id"]), summary_of(data)).balanced


def test_emi_fixture_conversion_and_instalments(owner_client, folks) -> None:  # noqa: F811
    data = load("emi_statements.json")
    account = make_card(owner_client, folks)
    terms = dto.PlanTerms(
        D(data["terms"]["principal"]),
        D(data["terms"]["annual_rate"]),
        data["terms"]["tenure_months"],
    )
    base = {
        "opening": "0",
        "purchases": "0",
        "interest": "0",
        "fees": "0",
        "taxes": "0",
        "payments_credits": "0",
        "minimum_due": "0",
    }
    conversion = summary_of(
        {
            **base,
            "statement_date": data["conversion"]["statement_date"],
            "due_date": "2026-10-08",
            "emis_billed": "0",
            "total_due": "0",
        }
    )
    conversion = dto.CardSummary(
        **{
            **conversion.__dict__,
            "emi_conversions": (dto.EmiConversionLine(terms, data["conversion"]["credit_shown"]),),
        }
    )
    public.record_statement(
        uuid.UUID(account["id"]), conversion, dto.DocumentRef(vault_document("c")), []
    )
    for row in data["instalments"]:
        line = dto.EmiInstalmentLine(
            row["sequence"], D(row["principal"]), D(row["interest"]), D("0"), D(row["remaining"])
        )
        total = str(D(row["principal"]) + D(row["interest"]))
        s = summary_of(
            {
                **base,
                "statement_date": row["statement_date"],
                "due_date": "2026-12-08",
                "emis_billed": total,
                "total_due": total,
            }
        )
        s = dto.CardSummary(**{**s.__dict__, "emi_instalments": (line,)})
        result = public.record_statement(
            uuid.UUID(account["id"]), s, dto.DocumentRef(vault_document(f"i{row['sequence']}")), []
        )
        assert result.flags == ()  # the issuer's remaining principal equals ours
    plan = EmiPlan.objects.get()
    assert emi.remaining(plan) == (D("50610.68"), "verified") and plan.instalments.count() == 2
