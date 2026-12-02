"""Spreadsheets: values only, never formulas (openpyxl read-only for XLSX, xlrd for XLS)."""

from __future__ import annotations

import io
from collections.abc import Iterator

import xlrd  # type: ignore[import-untyped]
from openpyxl import load_workbook  # type: ignore[import-untyped]

from pfm.documents.infrastructure.extractors.pages import Page, UnreadableDocument


def _cell(value: object) -> str:
    return "" if value is None else str(value)


def xlsx_pages(data: bytes) -> Iterator[Page]:
    try:
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise UnreadableDocument("The workbook could not be opened.") from exc
    for number, sheet in enumerate(book.worksheets, 1):
        lines = [sheet.title]
        for row in sheet.iter_rows(values_only=True):
            line = " ".join(c for c in map(_cell, row) if c)
            if line:
                lines.append(line)
        yield Page(number, "\n".join(lines))


def xls_pages(data: bytes) -> Iterator[Page]:
    try:
        book = xlrd.open_workbook(file_contents=data)
    except Exception as exc:
        raise UnreadableDocument("The workbook could not be opened.") from exc
    for number, sheet in enumerate(book.sheets(), 1):
        lines = [sheet.name]
        for r in range(sheet.nrows):
            line = " ".join(c for c in map(_cell, sheet.row_values(r)) if c)
            if line:
                lines.append(line)
        yield Page(number, "\n".join(lines))
