"""Salary slips end to end: upload, read, gate, record, and match to the bank credit."""

from __future__ import annotations

import importlib.util
import io
from pathlib import Path
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from pfm.ingestion.application.kinds import Extraction
from pfm.payroll.application import service
from pfm.payroll.infrastructure.models import Payslip

pytestmark = pytest.mark.django_db

_GEN = Path(__file__).resolve().parents[3].parent / "tests/fixtures/anonymised/payroll/generate.py"
_spec = importlib.util.spec_from_file_location("payroll_generate_int", _GEN)
assert _spec and _spec.loader
gen: Any = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)
NET = gen.figures()[2]


@pytest.fixture(autouse=True)
def _eager(settings: Any) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True


def upload(client: APIClient, data: bytes, name: str = "slip.pdf") -> Any:
    return client.post(
        "/api/v1/payroll/payslips",
        {"file": SimpleUploadedFile(name, data, content_type="application/pdf")},
        format="multipart",
    )


def credit(client: APIClient, accounts: dict[str, Any], day: str, amount: int = NET) -> str:
    response = client.post(
        "/api/v1/entries",
        {
            "date": day,
            "description": "Salary credit",
            "post": True,
            "lines": [
                {
                    "account_id": str(accounts["hdfc"].id),
                    "side": "D",
                    "amount": {"amount": f"{amount}.00", "currency": "INR"},
                },
                {
                    "account_id": str(accounts["income"].id),
                    "side": "C",
                    "amount": {"amount": f"{amount}.00", "currency": "INR"},
                },
            ],
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"pay-{day}-{amount}-{len(day)}{id(accounts)}",
    )
    assert response.status_code == 201, response.json()
    return str(response.json()["id"])


def test_a_slip_is_read_recorded_and_listed(owner_client: APIClient) -> None:
    response = upload(owner_client, gen.render_pdf())
    assert response.status_code == 202, response.json()
    assert response.json()["state"] == "posted"
    listed = owner_client.get("/api/v1/payroll/payslips").json()["items"]
    assert len(listed) == 1
    row = listed[0]
    assert row["period"] == "2025-03-01" and row["net"].startswith(str(NET))
    assert row["deductions"]["TDS"] == "2500"
    assert row["match_state"] == "unmatched" and row["matched_entry_id"] is None
    assert owner_client.get("/api/v1/payroll/payslips?year=2024").json()["items"] == []
    assert len(owner_client.get("/api/v1/payroll/payslips?year=2025").json()["items"]) == 1


def test_the_net_pay_is_matched_to_the_existing_bank_credit(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    entry_id = credit(owner_client, accounts, "2025-03-31")
    upload(owner_client, gen.render_pdf())
    row = owner_client.get("/api/v1/payroll/payslips").json()["items"][0]
    assert row["match_state"] == "matched" and row["matched_entry_id"] == entry_id
    # matching posted nothing: still the single salary entry plus nothing else for this amount
    from pfm.ledger.infrastructure.models import JournalLine

    assert JournalLine.objects.filter(amount=NET, side="D").count() == 1


def test_the_same_slip_twice_is_one_payslip(owner_client: APIClient) -> None:
    upload(owner_client, gen.render_pdf())
    again = upload(owner_client, gen.render_pdf())
    assert again.json()["deduplicated"] is True
    other_copy = gen.slip_lines()
    other_copy[1] = "2 Another Street, Testville 000000"  # a different file, the same slip
    upload(owner_client, gen.render_pdf(other_copy), "copy.pdf")
    assert Payslip.objects.count() == 1


def test_a_slip_that_does_not_add_up_waits_for_review_and_records_nothing(
    owner_client: APIClient,
) -> None:
    response = upload(owner_client, gen.render_pdf(net_delta=10))
    assert response.json()["state"] == "needs_review"
    assert Payslip.objects.count() == 0


def test_a_document_with_no_readable_month_records_nothing(owner_client: APIClient) -> None:
    lines = [
        "Salary Slip for the month of Foo 25" if line.startswith("Salary Slip") else line
        for line in gen.slip_lines()
    ]
    response = upload(owner_client, gen.render_pdf(lines))
    assert response.json()["state"] == "needs_review"
    assert Payslip.objects.count() == 0


def test_rematch_finds_a_credit_loaded_later(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    upload(owner_client, gen.render_pdf())
    assert owner_client.post("/api/v1/payroll/payslips/rematch").json() == {
        "matched": 0,
        "unmatched": 1,
        "ambiguous": 0,
    }
    credit(owner_client, accounts, "2025-04-02")
    assert owner_client.post("/api/v1/payroll/payslips/rematch").json()["matched"] == 1
    assert Payslip.objects.get().match_state == "matched"


def test_two_equally_near_credits_are_ambiguous_and_a_taken_credit_is_not_reused(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    credit(owner_client, accounts, "2025-03-30")
    credit(owner_client, accounts, "2025-04-01")
    upload(owner_client, gen.render_pdf())
    assert Payslip.objects.get().match_state == "ambiguous"
    # a second slip of the same net for the next month takes what is left, never the same entry
    upload(owner_client, gen.render_pdf(gen.slip_lines("Apr 25")))
    states = {p.period.month: p for p in Payslip.objects.all()}
    assert states[4].matched_entry_id != states[3].matched_entry_id


def test_only_the_owner_can_add_slips_and_a_file_is_required(
    member: Any, owner_client: APIClient
) -> None:
    client, _ = member
    assert upload(client, gen.render_pdf()).status_code == 403
    assert client.post("/api/v1/payroll/payslips/rematch").status_code == 403
    assert owner_client.post("/api/v1/payroll/payslips", {}, format="multipart").status_code == 422
    big = SimpleUploadedFile("big.pdf", io.BytesIO(b"0" * (5 * 1024 * 1024 + 1)).read())
    assert (
        owner_client.post("/api/v1/payroll/payslips", {"file": big}, format="multipart").status_code
        == 422
    )


def test_the_gate_rejects_an_extraction_with_no_slip() -> None:
    result = service.gate(Extraction(reader_key="x"))
    assert not result.passed and "No salary slip" in result.reason
    empty = Extraction(reader_key="x", fields={"slip": {"employer": "", "period": None}})
    assert not service.gate(empty).passed
