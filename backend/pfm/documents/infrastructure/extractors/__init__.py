"""Readers that turn a stored file into pages of text (research R8). Everything is in memory."""

from __future__ import annotations

from collections.abc import Iterator

from pfm.documents.domain import sniff as kinds
from pfm.documents.infrastructure.extractors import docx, eml, image, pdf, spreadsheet, text
from pfm.documents.infrastructure.extractors.pages import Page, UnreadableDocument

__all__ = ["Page", "UnreadableDocument", "read_pages"]


def read_pages(media_type: str, data: bytes, password: str | None = None) -> Iterator[Page]:
    """Pages of `data`. A page with `image_png` still needs OCR."""
    if media_type == kinds.PDF:
        return pdf.pages(data, password)
    if media_type in kinds.IMAGE_TYPES:
        return image.pages(data)
    if media_type == kinds.XLSX:
        return spreadsheet.xlsx_pages(data)
    if media_type == kinds.XLS:
        return spreadsheet.xls_pages(data)
    if media_type == kinds.DOCX:
        return docx.pages(data)
    if media_type == kinds.EML:
        return eml.pages(data)
    if media_type in (kinds.CSV, kinds.TXT):
        return text.pages(data)
    raise UnreadableDocument("This kind of file has no text to read.")
