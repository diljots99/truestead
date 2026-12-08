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

_CELL = 0.004


def _has_digit(text: str) -> bool:
    return any(c.isdigit() for c in text)


def without_overprints(words: list[Word]) -> list[Word]:
    """Words printed on top of each other are read once.

    Some statements print every word twice, a hair apart, and some lay a scrambled copy over a
    figure (an anti-copy layer). The same text twice keeps one; a scrambled word over a figure
    gives way to the figure.
    """
    grid: dict[tuple[int, int, int], list[int]] = {}
    kept: list[Word | None] = []
    for w in words:
        cx, cy = int(w.x0 / _CELL), int(w.y0 / _CELL)
        near = [
            i
            for dx in (-1, 0, 1)
            for dy in (-1, 0, 1)
            for i in grid.get((w.page, cx + dx, cy + dy), [])
            if (other := kept[i]) is not None
            and abs(w.x0 - other.x0) < _CELL
            and abs(w.y0 - other.y0) < _CELL
        ]
        if not near:
            grid.setdefault((w.page, cx, cy), []).append(len(kept))
            kept.append(w)
            continue
        other = kept[near[0]]
        assert other is not None
        if other.text == w.text or _has_digit(other.text) or not _has_digit(w.text):
            continue
        kept[near[0]] = w  # the figure replaces the scrambled word under it
    return [w for w in kept if w is not None]


def to_layout(doc: vault_layout.DocumentLayout) -> Layout:
    if doc.kind == "pdf":
        words = [Word(w.text, w.x0, w.y0, w.x1, w.y1, w.page, w.confidence) for w in doc.words]
        return layout_from_words(without_overprints(words), doc.page_count, scanned=doc.scanned)
    if doc.kind == "sheet":
        return layout_from_rows(doc.rows, doc.sheet_name)
    return layout_from_text(doc.text, "email")


def of_bytes(media_type: str, data: bytes, password: str | None = None) -> Layout:
    return to_layout(vault_layout.layout_of_bytes(media_type, data, password))
