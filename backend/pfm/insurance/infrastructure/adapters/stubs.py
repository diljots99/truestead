"""Stub adapters for features whose public interface is not wired yet (plan Q1, Q10, Q11).

Each answers "nothing" or Unknown, so every insurance story still works; see docs/pending-work.md.
"""

from __future__ import annotations

import datetime as dt
import logging
import uuid
from decimal import Decimal

from pfm.insurance.application.ports import (
    AlertSpec,
    AssetRef,
    ObligationSpec,
    ReaderResult,
)

log = logging.getLogger(__name__)


class StubObligationsAdapter:
    """Records raised alerts in memory (and logs them, without numbers) until F10 is wired."""

    def __init__(self) -> None:
        self.raised: list[AlertSpec] = []
        self.cancelled: list[str] = []

    def upsert_obligation(self, spec: ObligationSpec) -> uuid.UUID | None:
        return None

    def raise_alert(self, alert: AlertSpec) -> None:
        self.raised.append(alert)
        log.info("insurance alert %s for %s due %s", alert.type, alert.policy_ref, alert.due_date)

    def cancel_alerts(self, dedupe_prefix: str) -> None:
        self.cancelled.append(dedupe_prefix)
        self.raised = [a for a in self.raised if not a.dedupe_key.startswith(dedupe_prefix)]


class StubAssetsAdapter:
    def list_assets(self) -> list[AssetRef]:
        return []

    def get_asset(self, asset_id: uuid.UUID) -> AssetRef | None:
        return None


class StubReaderAdapter:
    def read(self, document_id: uuid.UUID, kind: str) -> ReaderResult | None:
        return None


class StubLoansAdapter:
    def outstanding_for_owner(self, as_of: dt.date) -> Decimal | None:
        return None


class StubIncomeAdapter:
    def annual_income(self, person_id: uuid.UUID | None, as_of: dt.date) -> Decimal | None:
        return None
