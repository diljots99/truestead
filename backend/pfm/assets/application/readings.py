"""Document readers (R13): the port F03 will implement. Reader output is suggestions only; assets
stores nothing from it. Until a reader exists the owner gets a clear message and fills the form."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any, Protocol

from pfm.common.problems import Problem


class ReaderUnavailable(Problem):
    status = 503
    code = "no_reader"
    title = "Reading documents isn't available yet"


class AssetDocumentReader(Protocol):
    def read(self, document_id: uuid.UUID) -> dict[str, Any]:
        """Suggested fields: name, brand, model, serial_number, purchase_date, total, end_date..."""
        ...


_reader: AssetDocumentReader | None = None


def set_reader(reader: AssetDocumentReader | None) -> None:
    global _reader
    _reader = reader


def read(document_id: uuid.UUID, transaction_total: Decimal | None = None) -> dict[str, Any]:
    if _reader is None:
        raise ReaderUnavailable("Reading invoices isn't set up yet. Fill the form in by hand.")
    suggestions = _reader.read(document_id)
    total = suggestions.get("total")
    difference = None
    if total is not None and transaction_total is not None:
        difference = f"{Decimal(str(total)) - transaction_total:.2f}"
    return {"suggestions": suggestions, "total_difference": difference, "stored": False}
