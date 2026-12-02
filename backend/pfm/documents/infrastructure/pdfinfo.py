"""Read a PDF's page count and whether it needs a password (pypdfium2, in memory)."""

from __future__ import annotations

import pypdfium2  # type: ignore[import-untyped]


def inspect_pdf(data: bytes) -> tuple[int | None, bool]:
    """(page count or None if unknown, is password protected)."""
    try:
        pdf = pypdfium2.PdfDocument(data)
    except pypdfium2.PdfiumError as exc:
        return None, "password" in str(exc).lower()
    try:
        return len(pdf), False
    finally:
        pdf.close()
