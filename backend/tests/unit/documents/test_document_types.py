"""T014: document-type reference data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import pfm.documents.domain as domain_pkg

DATA = json.loads(
    (Path(domain_pkg.__file__).parent / "reference" / "document_types_v1.json").read_text("utf-8")
)
TYPES = {t["code"]: t for t in DATA["types"]}


def test_the_fr008_list_is_complete() -> None:
    financial = {
        "bank_statement",
        "card_statement",
        "receipt",
        "invoice",
        "loan_agreement",
        "sanction_letter",
        "loan_statement",
        "insurance_policy",
        "premium_receipt",
        "tax_document",
        "warranty_card",
        "bureau_report",
        "property_paper",
        "generated_report",
    }
    personal = {
        "identity_document",
        "certificate",
        "medical_record",
        "vehicle_paper",
        "employment_paper",
        "legal_document",
        "other",
    }
    assert {c for c, t in TYPES.items() if t["group"] == "financial"} == financial
    assert {c for c, t in TYPES.items() if t["group"] == "personal"} == personal
    assert DATA["dataset_version"] == "document_types_v1"


def test_sensitive_defaults() -> None:
    sensitive = {c for c, t in TYPES.items() if t["sensitive_default"]}
    assert sensitive == {"identity_document", "medical_record", "generated_report"}


@pytest.mark.parametrize(
    "code", ["identity_document", "insurance_policy", "vehicle_paper", "warranty_card"]
)
def test_expiry_flags(code: str) -> None:
    assert TYPES[code]["has_expiry"] is True


def test_receipts_have_no_expiry() -> None:
    assert TYPES["receipt"]["has_expiry"] is False


@pytest.mark.django_db
def test_the_data_migration_loaded_every_type() -> None:
    from pfm.documents.infrastructure.models import DocumentType

    assert DocumentType.objects.count() == len(TYPES)
    assert DocumentType.objects.get(code="medical_record").sensitive_default is True
