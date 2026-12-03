"""Domain events investments publishes (contracts/ingestion-port.md section 5)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class HoldingValuationInputsChanged:
    """A transaction, a price batch or a stated value changed what a valuation reads (F07 cache)."""

    tenant_id: uuid.UUID
    holding_id: uuid.UUID | None  # None: a price batch touched many holdings
