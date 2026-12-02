"""The layout model a reader runs over: words with page positions, sheet cells, email lines.

Pure Python. Positions are fractions of the page (0 to 1) so a reader does not depend on the
page size, and the review screen can draw an overlay at the same place (plan: `layout.py`).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Word:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    page: int = 1
    confidence: float | None = None

    @property
    def xc(self) -> float:
        return (self.x0 + self.x1) / 2


@dataclass(frozen=True)
class Line:
    text: str
    page: int | None = None
    row: int | None = None  # sheet row, from 1
    words: tuple[Word, ...] = ()
    cells: tuple[str, ...] = ()

    @property
    def bbox(self) -> tuple[float, float, float, float] | None:
        if not self.words:
            return None
        return (
            min(w.x0 for w in self.words),
            min(w.y0 for w in self.words),
            max(w.x1 for w in self.words),
            max(w.y1 for w in self.words),
        )


@dataclass(frozen=True)
class Layout:
    kind: str  # pdf | sheet | email
    lines: tuple[Line, ...]
    page_count: int = 1
    min_confidence: float | None = None
    scanned: bool = False
    sheet_name: str | None = None
    extra: dict[str, str] = field(default_factory=dict)

    def pages(self) -> list[int]:
        return sorted({ln.page for ln in self.lines if ln.page is not None})


def lines_from_words(words: Iterable[Word], y_tolerance: float = 0.006) -> list[Line]:
    """Group words into lines by vertical position, left to right, page by page."""
    by_page: dict[int, list[Word]] = {}
    for word in words:
        if word.text.strip():
            by_page.setdefault(word.page, []).append(word)
    lines: list[Line] = []
    for page in sorted(by_page):
        ordered = sorted(by_page[page], key=lambda w: (round(w.y0, 6), w.x0))
        current: list[Word] = []
        anchor = 0.0
        for word in ordered:
            centre = (word.y0 + word.y1) / 2
            if current and abs(centre - anchor) > y_tolerance:
                lines.append(_line(current, page))
                current = []
            if not current:
                anchor = centre
            current.append(word)
        if current:
            lines.append(_line(current, page))
    return lines


def _line(words: Sequence[Word], page: int) -> Line:
    ordered = tuple(sorted(words, key=lambda w: w.x0))
    return Line(text=" ".join(w.text for w in ordered), page=page, words=ordered)


def layout_from_words(words: Iterable[Word], page_count: int, *, scanned: bool = False) -> Layout:
    word_list = list(words)
    confidences = [w.confidence for w in word_list if w.confidence is not None]
    return Layout(
        kind="pdf",
        lines=tuple(lines_from_words(word_list)),
        page_count=page_count,
        min_confidence=min(confidences) if confidences else None,
        scanned=scanned,
    )


def layout_from_rows(rows: Sequence[Sequence[str]], sheet_name: str | None = None) -> Layout:
    """A sheet: one line per non-empty row; the cells are kept for column mapping."""
    lines = []
    for number, row in enumerate(rows, start=1):
        cells = tuple(str(c).strip() for c in row)
        if any(cells):
            lines.append(Line(text=" ".join(c for c in cells if c), row=number, cells=cells))
    return Layout(kind="sheet", lines=tuple(lines), sheet_name=sheet_name)


def layout_from_text(text: str, kind: str = "email") -> Layout:
    lines = tuple(Line(text=raw.strip(), row=i) for i, raw in enumerate(text.splitlines(), 1))
    return Layout(kind=kind, lines=tuple(ln for ln in lines if ln.text))


def column_of(word: Word, columns: Sequence[tuple[str, float, float]]) -> str | None:
    """The role of the column the word's centre falls in, or None."""
    for role, x0, x1 in columns:
        if x0 <= word.xc < x1:
            return role
    return None
