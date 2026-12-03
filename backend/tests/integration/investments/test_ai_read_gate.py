"""A statement read by the optional AI reader meets the same unit gate as any other (FR-005a)."""

from __future__ import annotations

import pytest

from pfm.ingestion.application import kinds
from pfm.investments.application import wiring
from tests.acceptance.investments.test_us1_cas_import import five_folios

pytestmark = pytest.mark.django_db


def test_ai_read_statement_is_gated_before_anything_posts(make_holding):
    wiring.connect()
    extraction = five_folios(make_holding, closing_of_third="12", reader="ai-reader")
    result = kinds.get("cas_mf").gate(extraction)
    assert not result.passed and result.reason
