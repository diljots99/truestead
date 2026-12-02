"""Adapter from the vault's layout (F09) to the engine's layout model (domain/layout.py)."""

from __future__ import annotations

from pfm.documents.application import layout as vault_layout
from pfm.ingestion.domain.layout import (
    Layout,
    Word,
    layout_from_rows,
    layout_from_text,
    layout_from_words,
)


def to_layout(doc: vault_layout.DocumentLayout) -> Layout:
    if doc.kind == "pdf":
        words = [Word(w.text, w.x0, w.y0, w.x1, w.y1, w.page, w.confidence) for w in doc.words]
        return layout_from_words(words, doc.page_count, scanned=doc.scanned)
    if doc.kind == "sheet":
        return layout_from_rows(doc.rows, doc.sheet_name)
    return layout_from_text(doc.text, "email")


def of_bytes(media_type: str, data: bytes, password: str | None = None) -> Layout:
    return to_layout(vault_layout.layout_of_bytes(media_type, data, password))
