"""Read a document for another module (assets, insurance, tax, credit, property): suggestions only.

The reader is chosen by the module's `document_kind` (research R16). Nothing is stored and nothing
is posted: the caller shows the suggestions as editable values and saves what the owner confirms.
A document no reader fits raises `NoReader` and the caller falls back to manual entry.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from pfm.common.problems import Problem
from pfm.documents.application import layout as vault_layout
from pfm.documents.application import services as documents
from pfm.ingestion.application import layouts, readers
from pfm.ingestion.domain import engine


class NoReader(Problem):
    status = 422
    code = "no_reader"
    title = "There is no reader for this kind of document yet"


@dataclass(frozen=True)
class Suggestion:
    field: str
    value: str
    confidence: float
    page: int | None = None


@dataclass(frozen=True)
class DocumentReading:
    reader_key: str
    reader_version: int
    suggestions: list[Suggestion] = field(default_factory=list)


def register_builtin(definition: dict[str, Any], version: int = 1) -> None:
    readers.register_builtin(definition, version)


def read_document(
    document_id: uuid.UUID, kind_key: str, hint: str | None = None
) -> DocumentReading:
    """Suggestions for `kind_key` from the document, with confidence 1.0 for an exact read."""
    document = documents.get_document(document_id)
    layout = layouts.to_layout(vault_layout.layout(document))
    for reader in [*readers.household(layout.kind), *readers.builtins()]:
        d = reader.definition
        if d.get("document_kind") != kind_key or d["input"] != layout.kind:
            continue
        if not engine.detects(d, layout):
            continue
        out = engine.run(d, layout)
        found = [
            Suggestion(name, _text(value), 1.0)
            for name, value in out.fields.items()
            if value not in (None, "")
        ]
        return DocumentReading(reader.key, reader.version, found)
    raise NoReader("No reader matches this document. Enter the details by hand.")


def _text(value: Any) -> str:
    return f"{value:f}" if hasattr(value, "as_tuple") else str(value)
