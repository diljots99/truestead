"""PDF text layer and page images (pypdfium2), all in memory."""

from __future__ import annotations

import io
from collections.abc import Iterator

import pypdfium2  # type: ignore[import-untyped]

from pfm.documents.infrastructure.extractors.pages import MIN_LAYER_CHARS, Page, UnreadableDocument

OCR_SCALE = 300 / 72  # 300 DPI


def open_pdf(data: bytes, password: str | None = None) -> pypdfium2.PdfDocument:
    try:
        return pypdfium2.PdfDocument(data, password=password)
    except pypdfium2.PdfiumError as exc:
        raise UnreadableDocument(str(exc)) from exc


def render_png(page: pypdfium2.PdfPage, scale: float) -> bytes:
    buffer = io.BytesIO()
    page.render(scale=scale).to_pil().convert("L").save(buffer, "PNG")
    return buffer.getvalue()


def pages(data: bytes, password: str | None = None) -> Iterator[Page]:
    pdf = open_pdf(data, password)
    try:
        for index in range(len(pdf)):
            page = pdf[index]
            try:
                text = page.get_textpage().get_text_range().strip()
                image = render_png(page, OCR_SCALE) if len(text) < MIN_LAYER_CHARS else None
            finally:
                page.close()
            yield Page(index + 1, text, image)
    finally:
        pdf.close()
