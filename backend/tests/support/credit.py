"""Builders and fixtures for the credit tests: synthetic reports only, never real data."""

from __future__ import annotations

import datetime as dt
import itertools
import uuid
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.application.services import AuditActor
from pfm.credit.application import ports
from pfm.credit.domain.matching import Candidate
from pfm.credit.domain.schema import (
    ReadAccount,
    ReadDetail,
    ReadEnquiry,
    ReadMonth,
    ReadResult,
    ReadSummary,
)
from pfm.credit.infrastructure.adapters.fakes import FakePlatform, FakeReader, RecordingReminders
from pfm.documents.application import services
from pfm.identity.application.membership import actor_for
from pfm.identity.infrastructure.models import Membership

BASE = "/api/v1/credit"
_n = itertools.count(1)
D = Decimal


def key() -> dict[str, str]:
    return {"HTTP_IDEMPOTENCY_KEY": f"credit-test-key-{next(_n):06d}"}


def post(client: APIClient, path: str, body: Any = None, **extra: Any) -> Any:
    return client.post(f"{BASE}{path}", body or {}, format="json", **key(), **extra)  # type: ignore[arg-type]


def get(client: APIClient, path: str, **params: Any) -> Any:
    return client.get(f"{BASE}{path}", params)


def patch(client: APIClient, path: str, body: Any) -> Any:
    return client.patch(f"{BASE}{path}", body, format="json")


def put(client: APIClient, path: str, body: Any) -> Any:
    return client.put(f"{BASE}{path}", body, format="json")


def months(*pairs: tuple[str, int | None]) -> tuple[ReadMonth, ...]:
    out = []
    for label, dpd in pairs:
        y, m = label.split("-")
        out.append(ReadMonth(dt.date(int(y), int(m), 1), dpd))
    return tuple(out)


HDFC = ReadAccount(
    lender_name="HDFC Bank Ltd",
    bureau_account_type="Housing Loan",
    number_masked="XXXX1234",
    number_last4="1234",
    open_date=dt.date(2021, 3, 15),
    date_reported=dt.date(2026, 10, 31),
    sanctioned_amount=D("5000000"),
    current_balance=D("4200000"),
    overdue_amount=D("0"),
    bureau_status="Standard",
    months=months(("2026-09", 0), ("2026-10", 0)),
)
ICICI = ReadAccount(
    lender_name="ICICI Bank",
    bureau_account_type="Credit Card",
    number_masked="XXXX5678",
    number_last4="5678",
    open_date=dt.date(2020, 1, 10),
    date_reported=dt.date(2026, 11, 5),
    sanctioned_amount=D("200000"),
    credit_limit=D("200000"),
    current_balance=D("150000"),
    overdue_amount=D("5000"),
    bureau_status="Standard",
    months=months(("2026-09", 0), ("2026-10", 30)),
)
UNION = ReadAccount(
    lender_name="Union Bank of India",
    bureau_account_type="Personal Loan",
    number_masked="XXXX9876",
    number_last4="9876",
    open_date=dt.date(2024, 6, 1),
    date_reported=dt.date(2026, 11, 1),
    sanctioned_amount=D("300000"),
    current_balance=D("250000"),
    overdue_amount=D("0"),
    bureau_status="Standard",
    months=months(("2026-10", 0)),
)
ENQUIRIES = (
    ReadEnquiry(dt.date(2026, 9, 14), "Bajaj Finance", "Personal loan", D("200000")),
    ReadEnquiry(dt.date(2026, 10, 1), "Unknown Lender Pvt Ltd", "Credit card", None),
)


def summary_for(
    accounts: tuple[ReadAccount, ...], enquiries: tuple[ReadEnquiry, ...]
) -> ReadSummary:
    return ReadSummary(
        account_count=len(accounts),
        active_account_count=len(accounts),
        closed_account_count=0,
        enquiry_count=len(enquiries),
        total_sanctioned=sum((a.sanctioned_amount or D(0) for a in accounts), D(0)),
        total_balance=sum((a.current_balance or D(0) for a in accounts), D(0)),
        total_overdue=sum((a.overdue_amount or D(0) for a in accounts), D(0)),
    )


def sample_result(bureau: str = "cibil", **over: Any) -> ReadResult:
    accounts = over.pop("accounts", (HDFC, ICICI, UNION))
    enquiries = over.pop("enquiries", ENQUIRIES)
    fields: dict[str, Any] = dict(
        bureau=bureau,
        report_date=dt.date(2026, 11, 20),
        score_status="scored",
        score=742,
        score_min=300,
        score_max=900,
        report_ref=f"SYN-{bureau}-1",
        details=(
            ReadDetail("name", "A Synthetic Person"),
            ReadDetail("pan", "ZZZZZ9999Z"),
            ReadDetail("phone", "9000000000"),
            ReadDetail("address", "1 Test Road Nowhere 000000"),
        ),
        accounts=accounts,
        enquiries=enquiries,
        summary=summary_for(accounts, enquiries),
    )
    fields.update(over)
    return ReadResult(**fields)


def candidate(kind: str, rid: str, name: str, code: str, pkind: str, **over: Any) -> Candidate:
    fields: dict[str, Any] = dict(
        kind=kind,
        id=rid,
        display_name=name,
        institution_code=code,
        platform_kind=pkind,
        last4=None,
        open_date=None,
        amount=None,
    )
    fields.update(over)
    return Candidate(**fields)


HDFC_ID = "11111111-1111-4111-8111-111111111111"
ICICI_ID = "22222222-2222-4222-8222-222222222222"
KOTAK_ID = "33333333-3333-4333-8333-333333333333"


@pytest.fixture
def credit_ports() -> Any:
    """A fake platform with matching HDFC and ICICI records and a Kotak loan the report lacks."""
    ports.reset()
    platform = FakePlatform()
    reader = FakeReader()
    reminders = RecordingReminders()
    ports.register_provider(platform)
    ports.set_reader(reader)
    ports.set_reminders(reminders)
    yield type("P", (), {"platform": platform, "reader": reader, "reminders": reminders})
    ports.reset()


@pytest.fixture
def owner_member(household: Any) -> uuid.UUID:
    pid: uuid.UUID = Membership.objects.get(user=household["owner"]).person_id
    return pid


@pytest.fixture
def seeded(credit_ports: Any, owner_member: uuid.UUID) -> Any:
    p = credit_ports
    p.platform.add(
        owner_member,
        candidate(
            "loan",
            HDFC_ID,
            "HDFC home loan",
            "HDFC",
            "home_loan",
            last4="1234",
            open_date=dt.date(2021, 3, 15),
            amount=D("5000000"),
        ),
    )
    p.platform.add(
        owner_member,
        candidate(
            "credit_card",
            ICICI_ID,
            "ICICI card",
            "ICICI",
            "credit_card",
            last4="5678",
            open_date=dt.date(2020, 1, 10),
            amount=D("200000"),
        ),
    )
    p.platform.add(
        owner_member,
        candidate(
            "loan",
            KOTAK_ID,
            "Kotak loan",
            "KOTAK",
            "personal_loan",
            last4="4321",
            open_date=dt.date(2023, 1, 1),
            amount=D("100000"),
        ),
    )
    p.platform.outstanding[HDFC_ID] = D("4199000")
    p.platform.outstanding[ICICI_ID] = D("150000")
    p.platform.status[(ICICI_ID, "2026-10")] = "on_time"
    return p


def actor_of(user: Any) -> Any:
    return actor_for(user.pk)


def audit_of(user: Any) -> AuditActor:
    return AuditActor("user", str(user.pk), "api")


def make_document(label: str | None = None) -> uuid.UUID:
    text = f"synthetic credit report {label or next(_n)} {uuid.uuid4()}"
    stored = services.store(
        text.encode(), "report.txt", AuditActor("system", "t", "system"), source="manual_upload"
    )
    doc_id: uuid.UUID = stored.document.id
    return doc_id


def record_report(
    user: Any, member: uuid.UUID, reader: Any, result: Any, document: uuid.UUID | None = None
) -> Any:
    from pfm.credit.application import reports

    doc = document or make_document()
    reader.results[doc] = result
    row = reports.create(actor_of(user), audit_of(user), doc, member, None)
    return reports.process(row.id)
