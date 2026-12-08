"""The reader engine: interprets a declarative reader definition over a layout (research R4, R5).

Pure Python on RE2 (linear-time) patterns. The same layout and definition always give the same
extraction. Amounts are `Decimal` built from strings and never rounded. Anything the engine cannot
read exactly is reported in `problems` or left None, never guessed (FR-009).
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

import re2  # type: ignore[import-untyped]

from pfm.ingestion.domain.layout import Layout, Line, Word

_MONTHS = {
    m: i
    for i, names in enumerate(
        [
            ("jan", "january"),
            ("feb", "february"),
            ("mar", "march"),
            ("apr", "april"),
            ("may",),
            ("jun", "june"),
            ("jul", "july"),
            ("aug", "august"),
            ("sep", "sept", "september"),
            ("oct", "october"),
            ("nov", "november"),
            ("dec", "december"),
        ],
        start=1,
    )
    for m in names
}
_CURRENCY = re.compile(r"(?i)(₹|rs\.?|inr)")


@dataclass
class ParsedLine:
    ordinal: int
    date: dt.date | None
    date_ambiguous: bool
    narration: str
    amount: Decimal | None
    direction: str | None  # debit | credit
    balance: Decimal | None = None
    reference: str | None = None
    page: int | None = None
    bbox: tuple[float, float, float, float] | None = None
    sheet_row: int | None = None


@dataclass
class Extraction:
    reader_key: str
    fields: dict[str, Any] = field(default_factory=dict)
    lines: list[ParsedLine] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ dates and amounts


def _date_regex(fmt: str) -> re.Pattern[str]:
    out = []
    for token in re.findall(r"YYYY|YY|MMM|MM|DD|[^A-Za-z]+", fmt):
        out.append(
            {
                "YYYY": r"(?P<Y>\d{4})",
                "YY": r"(?P<y>\d{2})",
                "MMM": r"(?P<b>[A-Za-z]{3,9})",
                "MM": r"(?P<m>\d{1,2})",
                "DD": r"(?P<d>\d{1,2})",
            }.get(token, re.escape(token))
        )
    return re.compile("".join(out))


def _year_for(day: int, month: int, reference: dt.date) -> dt.date | None:
    """A date shown without a year belongs to the latest year not after the reference date."""
    for year in (reference.year, reference.year - 1):
        try:
            candidate = dt.date(year, month, day)
        except ValueError:
            continue
        if candidate <= reference:
            return candidate
    return None


def parse_date(
    text: str, formats: Sequence[str], reference: dt.date | None = None
) -> tuple[dt.date | None, bool]:
    """(date, ambiguous). Ambiguous: two formats fit the text and give different dates.

    A format without a year (for example `DD MMM`) needs `reference`, the statement's end date.
    """
    text = text.strip()
    iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})(?: 00:00:00)?", text)
    if iso:  # a real date cell from a spreadsheet: unambiguous whatever the formats say
        try:
            return dt.date(int(iso[1]), int(iso[2]), int(iso[3])), False
        except ValueError:
            return None, False
    found: set[dt.date] = set()
    for fmt in formats:
        m = _date_regex(fmt).fullmatch(text)
        if not m:
            continue
        parts = m.groupdict()
        try:
            if parts.get("b"):
                month = _MONTHS.get(parts["b"].lower())
                if month is None:
                    continue
            else:
                month = int(parts["m"])
            if not parts.get("Y") and not parts.get("y"):
                guessed = _year_for(int(parts["d"]), month, reference) if reference else None
                if guessed is not None:
                    found.add(guessed)
                continue
            year = int(parts["Y"]) if parts.get("Y") else 2000 + int(parts["y"])
            found.add(dt.date(year, month, int(parts["d"])))
        except ValueError:
            continue
    if len(found) == 1:
        return next(iter(found)), False
    return None, len(found) > 1


def parse_amount(text: str, conv: dict[str, Any]) -> tuple[Decimal, str | None] | None:
    """(absolute amount, hint) where hint is 'reduces' (minus, brackets, Dr/Cr), or None."""
    t = _CURRENCY.sub("", text).strip()
    t = re.sub(r"(?i)\((dr|cr)\)$", lambda m: " " + m[1], t)  # 12.50(Cr) reads like 12.50 Cr
    if not t:
        return None
    negative = False
    marker = None
    debit_m = str(conv.get("debit_marker") or "Dr").lower()
    credit_m = str(conv.get("credit_marker") or "Cr").lower()
    lower = t.lower()
    for mark, tag in ((debit_m, "debit"), (credit_m, "credit"), ("dr", "debit"), ("cr", "credit")):
        if lower.endswith(mark) and len(lower) > len(mark) and not lower[-len(mark) - 1].isalpha():
            marker = tag
            t = t[: -len(mark)].strip()
            break
    if t.startswith("(") and t.endswith(")"):
        negative, t = True, t[1:-1].strip()
    if t.startswith("-"):
        negative, t = True, t[1:].strip()
    elif t.endswith("-"):
        negative, t = True, t[:-1].strip()
    thousands = conv.get("thousands", ",")
    if thousands:
        t = t.replace(thousands, "")
    if conv.get("decimal", ".") != ".":
        t = t.replace(conv["decimal"], ".")
    if not re.fullmatch(r"\d+(\.\d+)?|\.\d+", t):
        return None
    try:
        value = Decimal(t)
    except InvalidOperation:  # pragma: no cover  (regex above already guarantees a number)
        return None
    return value, (marker or ("minus" if negative else None))


def signed_balance(text: str, conv: dict[str, Any], owed_positive: bool) -> Decimal | None:
    parsed = parse_amount(text, conv)
    if parsed is None:
        return None
    value, hint = parsed
    if hint == "minus":
        return -value
    if hint == "debit":  # Dr suffix on a bank balance means overdrawn; on a card, owed
        return value if owed_positive else -value
    if hint == "credit":
        return -value if owed_positive else value
    return value


def _direction(hint: str | None, owed_positive: bool) -> str | None:
    if hint is None:
        return None
    if hint in ("debit", "credit"):
        return hint
    return "credit" if owed_positive else "debit"  # minus or brackets: reduces the balance


# ------------------------------------------------------------------ regions and fields


def _search(pattern: str, text: str) -> Any:
    return re2.search(pattern, text)


def _region_lines(lines: Sequence[Line], region: str) -> list[Line]:
    if not lines or region == "any":
        return list(lines)
    pages = [ln.page for ln in lines if ln.page is not None]
    if region == "first_page":
        first = min(pages) if pages else None
        return [ln for ln in lines if ln.page == first] if pages else list(lines)
    if region == "last_page":
        last = max(pages) if pages else None
        return [ln for ln in lines if ln.page == last] if pages else list(lines)
    if region in ("header", "sheet_header"):
        return list(lines[:20])
    return list(lines[-20:])  # footer


def _context(lines: list[Line], after: str | None, before: str | None) -> list[Line]:
    out = lines
    if after:
        idx = next((i for i, ln in enumerate(out) if _search(after, ln.text)), None)
        out = [] if idx is None else out[idx + 1 :]
    if before:
        idx = next((i for i, ln in enumerate(out) if _search(before, ln.text)), None)
        out = out if idx is None else out[:idx]
    return out


def _marker_hits(marker: dict[str, Any], lines: Sequence[Line]) -> bool:
    scoped = _context(
        _region_lines(lines, marker.get("region", "any")),
        marker.get("after"),
        marker.get("before"),
    )
    return any(_search(marker["pattern"], ln.text) for ln in scoped)


def detect_score(definition: dict[str, Any], layout: Layout) -> int:
    """Weighted marker score; the reader is selected when it reaches `min_score` (R4)."""
    score = 0
    for marker in definition["detect"]["markers"]:
        hit = _marker_hits(marker, layout.lines)
        weight = int(marker.get("weight", 10))
        if marker.get("negate"):
            score -= weight if hit else 0
        elif hit:
            score += weight
    return score


def detects(definition: dict[str, Any], layout: Layout) -> bool:
    return detect_score(definition, layout) >= int(definition["detect"]["min_score"])


def _convert(spec: dict[str, Any], raw: str, definition: dict[str, Any]) -> Any:
    conv = definition["conventions"]
    kind = spec["type"]
    raw = raw.strip()
    if kind == "date":
        formats = [spec["format"]] if spec.get("format") else conv["date_formats"]
        day, _ambiguous = parse_date(raw, formats)
        return day
    if kind == "amount":
        owed = conv.get("balance_sign") == "owed_positive"
        return signed_balance(raw, conv["amount"], owed)
    if kind == "digits":
        return re.sub(r"\D", "", raw) or None
    if kind == "last4":
        digits = re.sub(r"\D", "", raw)
        return digits[-4:] if len(digits) >= 4 else None
    return raw or None


def read_field(spec: dict[str, Any], layout: Layout, definition: dict[str, Any]) -> Any:
    scoped = _context(
        _region_lines(layout.lines, spec.get("region", "any")),
        spec.get("after"),
        spec.get("before"),
    )
    hits: list[str] = []
    for i, ln in enumerate(scoped):
        if spec.get("next_line"):  # the value sits on the line after the label
            if i + 1 < len(scoped) and _search(spec["pattern"], ln.text):
                below = scoped[i + 1].text
                if spec.get("value_pattern"):  # a cell of that line, picked by its own pattern
                    found = _search(spec["value_pattern"], below)
                    if found is not None and found.groupdict().get("value") is not None:
                        hits.append(found.groupdict()["value"])
                else:
                    hits.append(below)
            continue
        m = _search(spec["pattern"], ln.text)
        if m is not None and m.groupdict().get("value") is not None:
            hits.append(m.groupdict()["value"])
    if not hits:
        return None
    pick = hits[-1] if spec.get("occurrence") == "last" else hits[0]
    return _convert(spec, pick, definition)


# ------------------------------------------------------------------ table rows


def _credit_narration(amount_conv: dict[str, Any], parts: dict[str, str]) -> bool:
    """A single unsigned amount column where the words say it is money coming in."""
    pattern: str = amount_conv.get("credit_narration") or ""
    return bool(pattern) and _search(pattern, parts.get("narration", "")) is not None


def _credit_flag(amount_conv: dict[str, Any], parts: dict[str, str]) -> bool:
    """A flag cell (for example a negative points figure) that marks the row as a credit."""
    pattern: str = amount_conv.get("credit_flag") or ""
    return bool(pattern) and _search(pattern, parts.get("drcr", "")) is not None


def _row(
    definition: dict[str, Any],
    parts: dict[str, str],
    where: Line,
    reference: dt.date | None = None,
) -> tuple[ParsedLine, list[str]]:
    conv = definition["conventions"]
    amount_conv = conv["amount"]
    owed = conv.get("balance_sign") == "owed_positive"
    problems: list[str] = []
    day, ambiguous = parse_date(parts.get("date", ""), conv["date_formats"], reference)
    if day is None and not ambiguous:
        problems.append("date")
    amount: Decimal | None = None
    direction: str | None = None
    debit = parse_amount(parts["debit"], amount_conv) if parts.get("debit", "").strip() else None
    credit = parse_amount(parts["credit"], amount_conv) if parts.get("credit", "").strip() else None
    if debit and debit[0] and not (credit and credit[0]):
        amount, direction = debit[0], "debit"
    elif credit and credit[0] and not (debit and debit[0]):
        amount, direction = credit[0], "credit"
    elif parts.get("amount", "").strip():
        parsed = parse_amount(parts["amount"], amount_conv)
        if parsed is not None:
            amount = parsed[0]
            hint = parsed[1]
            flag = parts.get("drcr", "").strip().lower()
            if hint is None and flag:
                if flag == str(amount_conv.get("debit_marker") or "Dr").lower():
                    hint = "debit"
                elif flag == str(amount_conv.get("credit_marker") or "Cr").lower():
                    hint = "credit"
            direction = _direction(hint, owed)
            if direction is None and _credit_flag(amount_conv, parts):
                direction = "credit"
            if direction is None and _credit_narration(amount_conv, parts):
                direction = "credit"
            direction = direction or amount_conv.get("default_direction")
    if amount is None:
        problems.append("amount")
    balance = (
        signed_balance(parts["balance"], amount_conv, owed)
        if parts.get("balance", "").strip()
        else None
    )
    bbox = where.bbox
    return (
        ParsedLine(
            ordinal=0,
            date=day,
            date_ambiguous=ambiguous,
            narration=" ".join(parts.get("narration", "").split()),
            amount=amount,
            direction=direction,
            balance=balance,
            reference=(parts.get("reference") or "").strip() or None,
            page=where.page,
            bbox=bbox,
            sheet_row=where.row,
        ),
        problems,
    )


def _reference(out: Extraction) -> dt.date | None:
    """The date a year-less line date is placed against: the statement's end or its date."""
    for name in ("period_end", "statement_date"):
        value = out.fields.get(name)
        if isinstance(value, dt.date):
            return value
    return None


def _slice(table: dict[str, Any], lines: Sequence[Line]) -> list[Line]:
    out = list(lines)
    if table.get("start"):
        idx = next(
            (i for i, ln in enumerate(out) if _search(table["start"]["pattern"], ln.text)), None
        )
        out = [] if idx is None else out[idx + 1 :]
    if table.get("end"):
        idx = next(
            (i for i, ln in enumerate(out) if _search(table["end"]["pattern"], ln.text)), None
        )
        out = out if idx is None else out[:idx]
    skips = [s["pattern"] for s in table.get("skip_lines", [])]
    return [ln for ln in out if not any(_search(p, ln.text) for p in skips)]


def _starts_like_row(definition: dict[str, Any], text: str) -> bool:
    for fmt in definition["conventions"]["date_formats"]:
        pattern = _date_regex(fmt).pattern
        if re.match(pattern + r"(\s|$)", text.strip()):
            return True
    return False


def _read_regex(definition: dict[str, Any], lines: Sequence[Line], out: Extraction) -> None:
    table = definition["table"]
    regex = table.get("line_regex")
    cont = table.get("continuation") or {}
    join = cont.get("join_with", " ")
    last: ParsedLine | None = None
    last_date = ""
    for ln in lines:
        m = _search(regex, ln.text) if regex else None
        if m is not None:
            parts = {k: v for k, v in m.groupdict().items() if v is not None}
            if table.get("inherit_date") and "date" not in parts:
                parts["date"] = last_date  # a charge printed under its transaction, undated
            last_date = parts.get("date", "")
            row, problems = _row(definition, parts, ln, _reference(out))
            out.lines.append(row)
            last = row
            for p in problems:
                out.problems.append(f"unreadable_{p}:{ln.text[:140]}")
        elif cont.get("when") and last is not None and _search(cont["when"], ln.text):
            last.narration = (last.narration + join + ln.text.strip()).strip()
        elif _starts_like_row(definition, ln.text):
            out.problems.append(f"unread_line:{ln.text[:140]}")


def _cells(cols: list[tuple[str, float, float]], ln: Line) -> dict[str, str]:
    cells: dict[str, list[Word]] = {}
    for word in ln.words:
        for role, x0, x1 in cols:
            if x0 <= word.xc < x1:
                cells.setdefault(role, []).append(word)
                break
    return {role: " ".join(w.text for w in ws) for role, ws in cells.items()}


_PART_ROLES = ("date", "narration", "debit", "credit", "amount", "balance", "reference")


def _parts(texts: dict[str, str]) -> dict[str, str]:
    parts = {name: texts.get(name, "") for name in _PART_ROLES}
    parts["drcr"] = texts.get("flag", "")
    return parts


def _read_columns(definition: dict[str, Any], lines: Sequence[Line], out: Extraction) -> None:
    table = definition["table"]
    cols = [(c["role"], c["x0"], c["x1"]) for c in table["columns"]]
    start = table.get("row_starts_when") or r"\d"
    if table.get("row_anchor"):
        _read_anchored(definition, lines, out, cols, table["row_anchor"], start)
        return
    last: ParsedLine | None = None
    for ln in lines:
        if not ln.words:
            continue
        texts = _cells(cols, ln)
        if _search(start, texts.get("date", "")):
            parts = _parts(texts)
            row, problems = _row(definition, parts, ln, _reference(out))
            out.lines.append(row)
            last = row
            for p in problems:
                out.problems.append(f"unreadable_{p}:{ln.text[:140]}")
        elif last is not None and texts.get("narration") and not texts.get("date"):
            last.narration = (last.narration + " " + texts["narration"]).strip()
        elif texts.get("date"):
            out.problems.append(f"unread_line:{ln.text[:140]}")


def _read_anchored(
    definition: dict[str, Any],
    lines: Sequence[Line],
    out: Extraction,
    cols: list[tuple[str, float, float]],
    anchor: str,
    start: str,
) -> None:
    """Rows whose text is spread over the lines around the anchor column's line.

    A line whose anchor cell matches `row_starts_when` is a row. Date and narration pieces on the
    other lines join the nearest row on the same page, in the order they sit on the page, so a
    date wrapped over two lines or a narration printed above and below still reads whole.
    """
    anchors: list[tuple[Line, dict[str, str]]] = []
    pieces: list[tuple[Line, dict[str, str]]] = []
    for ln in lines:
        if not ln.words:
            continue
        texts = _cells(cols, ln)
        target = anchors if _search(start, texts.get(anchor, "")) else pieces
        target.append((ln, texts))
    gathered: list[dict[str, list[tuple[float, str]]]] = [
        {name: [(a.words[0].y0, t.get(name, ""))] for name in ("date", "narration")}
        for a, t in anchors
    ]
    for ln, texts in pieces:
        near = [i for i, (a, _) in enumerate(anchors) if a.page == ln.page]
        text = " ".join(texts.get(name, "") for name in ("date", "narration")).strip()
        if not near:
            if text:
                out.problems.append(f"unread_line:{ln.text[:140]}")
            continue
        best = min(near, key=lambda i: abs(anchors[i][0].words[0].y0 - ln.words[0].y0))
        for name in ("date", "narration"):
            if texts.get(name):
                gathered[best][name].append((ln.words[0].y0, texts[name]))
    for (ln, texts), pieces_of in zip(anchors, gathered, strict=True):
        parts = _parts(texts)
        for name, joiner in (("date", ""), ("narration", " ")):
            parts[name] = joiner.join(t for _, t in sorted(pieces_of[name]) if t).strip()
        row, problems = _row(definition, parts, ln, _reference(out))
        out.lines.append(row)
        for p in problems:
            out.problems.append(f"unreadable_{p}:{ln.text[:140]}")


def column_index(header_cells: Sequence[str], wanted: str) -> int | None:
    target = " ".join(wanted.lower().split())
    for i, cell in enumerate(header_cells):
        if " ".join(cell.lower().split()) == target:
            return i
    return None


def _read_sheet(definition: dict[str, Any], layout: Layout, out: Extraction) -> None:
    spec = definition["table"].get("sheet") or {}
    header_no = int(spec.get("header_row", 1))
    header = next((ln for ln in layout.lines if ln.row == header_no), None)
    if header is None:
        out.problems.append("header_row_missing")
        return
    index = {
        role: column_index(header.cells, name) for role, name in (spec.get("headers") or {}).items()
    }
    if index.get("date") is None:
        out.problems.append("header_date_missing")
        return

    def cell(ln: Line, role: str) -> str:
        i = index.get(role)
        return ln.cells[i] if i is not None and i < len(ln.cells) else ""

    below = [ln for ln in layout.lines if ln.row is not None and ln.row > header_no]
    table = {k: v for k, v in definition["table"].items() if k != "start"}
    for ln in _slice(table, below):
        parts = {
            "date": cell(ln, "date"),
            "narration": cell(ln, "description"),
            "debit": cell(ln, "debit"),
            "credit": cell(ln, "credit"),
            "amount": cell(ln, "amount"),
            "balance": cell(ln, "balance"),
            "reference": cell(ln, "reference"),
            "drcr": cell(ln, "flag"),
        }
        if not any(parts[k].strip() for k in ("date", "debit", "credit", "amount")):
            continue
        row, problems = _row(definition, parts, ln, _reference(out))
        out.lines.append(row)
        for p in problems:
            out.problems.append(f"unreadable_{p}:row {ln.row}")


def _infer_directions(definition: dict[str, Any], out: Extraction) -> None:
    owed = definition["conventions"].get("balance_sign") == "owed_positive"
    previous = out.fields.get("opening_balance")
    if owed and previous is None:
        previous = out.fields.get("previous_balance")
    for row in out.lines:
        if (
            row.direction is None
            and row.amount is not None
            and row.balance is not None
            and previous is not None
        ):
            delta = row.balance - previous
            if abs(delta) == row.amount:
                up = delta > 0
                row.direction = (
                    ("debit" if up else "credit") if owed else ("credit" if up else "debit")
                )
        previous = row.balance  # None when the line shows no balance: the chain restarts
        if row.direction is None:
            out.problems.append(f"direction_unknown:{row.narration[:40]}")


Hook = Callable[[dict[str, Any], Layout, Extraction], None]
HOOKS: dict[str, Hook] = {}


def register_hook(name: str, hook: Hook) -> None:
    """Add a reviewed hook (built-in readers only; a household reader may not name one)."""
    HOOKS[name] = hook


def run(definition: dict[str, Any], layout: Layout) -> Extraction:
    """Read one layout with one reader definition."""
    out = Extraction(reader_key=definition["key"])
    for name, spec in (definition.get("fields") or {}).items():
        out.fields[name] = read_field(spec, layout, definition)
    table = definition.get("table")
    if table is not None:
        mode = table["mode"]
        if mode == "sheet_columns":
            _read_sheet(definition, layout, out)
        else:
            lines = _slice(table, layout.lines)
            if mode == "line_regex":
                _read_regex(definition, lines, out)
            else:
                _read_columns(definition, lines, out)
        for i, row in enumerate(out.lines, start=1):
            row.ordinal = i
        _infer_directions(definition, out)
    for hook in definition.get("hooks") or []:
        HOOKS[hook](definition, layout, out)
    return out


def read_alert(definition: dict[str, Any], layout: Layout) -> dict[str, Any]:
    """An alert email: one transaction from the message text (FR-029)."""
    spec = definition["alert"]
    result: dict[str, Any] = {}
    for name in ("amount", "account_last4", "date", "reference", "merchant", "narration_text"):
        if name in spec:
            value = read_field(spec[name], layout, definition)
            if name == "amount" and isinstance(value, Decimal):
                value = abs(value)
            result[name] = value
    raw = read_field(spec["direction"], layout, definition) if "direction" in spec else None
    mapping = spec.get("direction_map") or {}
    result["direction"] = mapping.get(str(raw)) or mapping.get(str(raw).lower()) if raw else None
    return result
