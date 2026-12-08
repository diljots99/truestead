"""The layout of a document: words with page positions, sheet rows, or text lines (F03 R3).

Read from the original stored in the vault, never from the search text. A PDF with a text layer
gives exact word boxes; a scanned page gives OCR lines with their confidence. Positions are
fractions of the page with the origin at the top left.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

import pypdfium2  # type: ignore[import-untyped]

from pfm.documents.application import passwords, services
from pfm.documents.domain import sniff as kinds
from pfm.documents.infrastructure.extractors import pdf as pdf_extractor
from pfm.documents.infrastructure.extractors.eml import pages as eml_pages
from pfm.documents.infrastructure.extractors.pages import UnreadableDocument
from pfm.documents.infrastructure.models import Document
from pfm.documents.infrastructure.recognizer import RecognitionFailed, get_recognizer

__all__ = [
    "DocumentLayout",
    "LayoutWord",
    "Locked",
    "UnreadableDocument",
    "layout",
    "layout_of_bytes",
]


class Locked(Exception):
    """The document is password protected and no saved password opened it."""


@dataclass(frozen=True)
class LayoutWord:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    page: int
    confidence: float | None = None


@dataclass
class DocumentLayout:
    kind: str  # pdf | sheet | email
    page_count: int = 1
    words: list[LayoutWord] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    text: str = ""
    scanned: bool = False
    sheet_name: str | None = None


def _pdf_words(page: pypdfium2.PdfPage, number: int) -> list[LayoutWord]:
    width, height = page.get_size()
    textpage = page.get_textpage()
    total = textpage.count_chars()
    words: list[LayoutWord] = []
    current: list[tuple[str, tuple[float, float, float, float]]] = []

    def flush() -> None:
        if not current:
            return
        text = "".join(c for c, _ in current)
        left = min(b[0] for _, b in current)
        bottom = min(b[1] for _, b in current)
        right = max(b[2] for _, b in current)
        top = max(b[3] for _, b in current)
        words.append(
            LayoutWord(
                text,
                round(left / width, 5),
                round(1 - top / height, 5),
                round(right / width, 5),
                round(1 - bottom / height, 5),
                number,
            )
        )
        current.clear()

    for i in range(total):
        char = textpage.get_text_range(i, 1)
        if not char or char.isspace() or char in "\r\n":
            flush()
            continue
        box = textpage.get_charbox(i)
        previous = current[-1][1] if current else box
        char_h = max(box[3] - box[1], previous[3] - previous[1], 1.0)
        if current and box[0] - previous[2] > char_h:
            flush()  # a wide gap inside a run of characters is a column break
        current.append((char, box))
    flush()
    return words


def _ocr_words(page: pypdfium2.PdfPage, number: int) -> tuple[list[LayoutWord], float | None]:
    png = pdf_extractor.render_png(page, pdf_extractor.OCR_SCALE)
    try:
        result = get_recognizer().recognise(png, ("eng",))
    except RecognitionFailed:
        return [], None
    lines = [ln for ln in result.text.splitlines() if ln.strip()]
    step = 1 / (len(lines) + 1)
    confidence = float(result.confidence) if result.confidence is not None else None
    return (
        [
            LayoutWord(ln.strip(), 0.0, i * step, 1.0, i * step + step / 2, number, confidence)
            for i, ln in enumerate(lines, start=0)
        ],
        confidence,
    )


def _read_sheet_rows(media_type: str, data: bytes) -> tuple[list[list[str]], str | None]:
    if media_type == kinds.XLSX:
        from openpyxl import load_workbook  # type: ignore[import-untyped]

        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sheet = book.worksheets[0]
        sheet.reset_dimensions()  # a stored size that is too small would hide the other rows
        rows = [
            ["" if c is None else str(c) for c in row] for row in sheet.iter_rows(values_only=True)
        ]
        return rows, sheet.title
    if media_type == kinds.XLS:
        import xlrd  # type: ignore[import-untyped]

        book = xlrd.open_workbook(file_contents=data)
        sheet = book.sheet_by_index(0)
        return [[str(c) for c in sheet.row_values(r)] for r in range(sheet.nrows)], sheet.name
    text = data.decode("utf-8-sig", "replace")
    return [list(r) for r in csv.reader(io.StringIO(text))], None


def layout(document: Document) -> DocumentLayout:
    """Words with boxes (PDF), rows (sheets) or text (email, text). Raises `Locked`."""
    password = None
    if document.is_locked:
        password = passwords.password_for(document)
        if password is None:
            raise Locked
    return layout_of_bytes(document.media_type, services.read(document), password)


def layout_of_bytes(media_type: str, data: bytes, password: str | None = None) -> DocumentLayout:
    """The same reading for bytes already in memory (tests and the assistant's validate path)."""
    if media_type == kinds.PDF:
        words: list[LayoutWord] = []
        scanned = False
        try:
            pdf = pdf_extractor.open_pdf(data, password)
        except UnreadableDocument as exc:
            raise Locked from exc
        try:
            count = len(pdf)
            for index in range(count):
                page = pdf[index]
                try:
                    found = _pdf_words(page, index + 1)
                    if len("".join(w.text for w in found)) < 20:
                        found, _ = _ocr_words(page, index + 1)
                        scanned = True
                    words.extend(found)
                finally:
                    page.close()
        finally:
            pdf.close()
        return DocumentLayout("pdf", count, words=words, scanned=scanned)
    if media_type in (kinds.XLSX, kinds.XLS, kinds.CSV):
        rows, name = _read_sheet_rows(media_type, data)
        return DocumentLayout("sheet", rows=rows, sheet_name=name)
    if media_type == kinds.EML:
        text = "\n".join(p.text for p in eml_pages(data))
        return DocumentLayout("email", text=text)
    if media_type == kinds.TXT:
        return DocumentLayout("email", text=data.decode("utf-8", "replace"))
    raise UnreadableDocument("This kind of file cannot be read as a statement.")
