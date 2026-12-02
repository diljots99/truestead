"""Quickstart: a spreadsheet nobody has a reader for is mapped once, then read with no questions."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from pfm.ingestion.infrastructure.models import Reader
from tests.integration.accounts.conftest import post
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.django_db
KEY = "hdfc.bank_account.pdf"
MAPPING = {
    "columns": {
        "date": "Txn Date",
        "description": "Description",
        "debit": "Withdrawal",
        "credit": "Deposit",
        "balance": "Balance",
    },
    "date_format": "DD/MM/YYYY",
    "amount_style": "separate_debit_credit",
}


def sheet(statement: Any, name: str = "export.xlsx") -> Any:
    return SimpleUploadedFile(name, gen.render_xlsx(gen.render_rows(statement)))


def test_map_once_then_the_next_file_needs_no_questions(
    owner_client: Any, hdfc: Any, settings: Any
) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    created = owner_client.post(
        "/api/v1/imports",
        {"file": sheet(gen.statement(KEY)), "account_id": hdfc["id"]},
        format="multipart",
    ).json()["import"]
    assert created["state"] == "needs_review" and created["review_reasons"] == [
        "format_unrecognised"
    ]
    preview = owner_client.get(f"/api/v1/imports/{created['id']}/mapping").json()
    assert (
        preview["header_row"][:2] == ["Txn Date", "Description"]
        and preview["saved_mapping"] is None
    )
    saved = post(owner_client, f"/imports/{created['id']}/mapping", MAPPING)
    assert saved.status_code == 200, saved.json()
    body = saved.json()
    # the sheet shows running balances, so the opening comes from the file itself and the gate runs
    assert body["state"] == "ready", body["review"]
    assert body["reader"].startswith("mapping.")
    # next month, same layout: read at once, no mapping step
    nxt = gen.statement(
        KEY,
        start=dt.date(2026, 11, 1),
        end=dt.date(2026, 11, 30),
        opening=str(gen.statement(KEY).closing),
    )
    second = owner_client.post(
        "/api/v1/imports", {"file": sheet(nxt, "nov.xlsx")}, format="multipart"
    ).json()["import"]
    assert second["state"] in ("ready", "posted") and second["reader"].startswith("mapping.")
    assert Reader.objects.filter(kind="mapping").count() == 1
    assert (
        owner_client.get(f"/api/v1/imports/{second['id']}/mapping").json()["saved_mapping"]
        is not None
    )


def test_sheet_without_balances_needs_the_owner_to_declare_them(
    owner_client: Any, hdfc: Any, settings: Any
) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    st = gen.statement(KEY)
    rows = gen.render_rows(st)
    for r in rows:
        r.pop()  # drop the balance column
    file = SimpleUploadedFile("nobal.xlsx", gen.render_xlsx(rows))
    created = owner_client.post(
        "/api/v1/imports", {"file": file, "account_id": hdfc["id"]}, format="multipart"
    ).json()["import"]
    mapping = {
        **MAPPING,
        "columns": {k: v for k, v in MAPPING["columns"].items() if k != "balance"},
    }
    body = post(owner_client, f"/imports/{created['id']}/mapping", mapping).json()
    assert body["state"] == "needs_review" and "opening_balance_needed" in body["review_reasons"]
    declared = post(
        owner_client,
        f"/imports/{created['id']}/mapping",
        {
            **mapping,
            "declared_opening": {"amount": "10000.00", "currency": "INR"},
            "declared_closing": {"amount": str(st.closing), "currency": "INR"},
        },
    ).json()
    assert (
        declared["state"] == "ready" and declared["statement"]["balances_declared_by_owner"] is True
    )


def test_bad_mapping_is_refused_in_words(owner_client: Any, hdfc: Any, settings: Any) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    created = owner_client.post(
        "/api/v1/imports", {"file": sheet(gen.statement(KEY))}, format="multipart"
    ).json()["import"]
    bad = post(
        owner_client,
        f"/imports/{created['id']}/mapping",
        {**MAPPING, "columns": {"date": "Nope", "description": "Description"}},
    )
    assert bad.status_code == 422
    missing = post(
        owner_client,
        f"/imports/{created['id']}/mapping",
        {**MAPPING, "columns": {"date": "Txn Date"}},
    )
    assert missing.status_code == 422
