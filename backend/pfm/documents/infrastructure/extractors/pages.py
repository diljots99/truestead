"""One page of a document as the readers see it: its text layer, and an image if OCR is needed."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Page:
    number: int
    text: str
    image_png: bytes | None = None  # set when the text layer is too thin and OCR should run


MIN_LAYER_CHARS = 20


class UnreadableDocument(Exception):
    """The file could not be opened (wrong password, damaged)."""
