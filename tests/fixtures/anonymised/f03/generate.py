"""Synthetic F03 statements and reader definitions. No real data, no binaries committed.

Every institution here has an invented layout ("synthetic reference layout v1"): a header, a period,
balances and a transaction table. The owner's real anonymised statements replace them later (T040).

    python generate.py <dir>      write the PDFs, sheets and reader JSON to a folder
    from generate import ...      build in memory
"""

from __future__ import annotations

import datetime as dt
import io
import json
import sys
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

PAGE_W, PAGE_H = 595.0, 842.0
ROWS_PER_PAGE = 34
HOLDER = "TEST HOLDER ONE"

# key, display name, kind, date format (reader language and python strftime), column x positions
FORMATS: dict[str, dict] = {
    "hdfc.bank_account.pdf": dict(
        name="HDFC BANK LIMITED", inst="HDFC", kind="bank", fmt="DD/MM/YY", py="%d/%m/%y"
    ),
    "sbi.bank_account.pdf": dict(
        name="STATE BANK OF INDIA", inst="SBI", kind="bank", fmt="DD MMM YYYY", py="%d %b %Y"
    ),
    "icici.bank_account.pdf": dict(
        name="ICICI BANK LIMITED", inst="ICICI", kind="bank", fmt="DD-MM-YYYY", py="%d-%m-%Y"
    ),
    "idfc.bank_account.pdf": dict(
        name="IDFC FIRST BANK", inst="IDFCFIRST", kind="bank", fmt="DD-MMM-YYYY", py="%d-%b-%Y"
    ),
    "union.bank_account.pdf": dict(
        name="UNION BANK OF INDIA", inst="UNION", kind="bank", fmt="DD/MM/YYYY", py="%d/%m/%Y"
    ),
    "slice.credit_card.pdf": dict(
        name="SLICE CARD STATEMENT", inst="SLICE", kind="card", fmt="DD/MM/YYYY", py="%d/%m/%Y"
    ),
    "onecard.credit_card.pdf": dict(
        name="ONECARD STATEMENT", inst="ONECARD", kind="card", fmt="DD MMM YYYY", py="%d %b %Y"
    ),
    "sbicard.credit_card.pdf": dict(
        name="SBI CARD STATEMENT", inst="SBICARD", kind="card", fmt="DD-MM-YYYY", py="%d-%m-%Y"
    ),
}
COLS = {
    "date": (30, 100),
    "narration": (105, 330),
    "debit": (335, 400),
    "credit": (405, 470),
    "balance": (475, 560),
}


@dataclass(frozen=True)
class Txn:
    day: dt.date
    narration: str
    debit: Decimal = Decimal(0)
    credit: Decimal = Decimal(0)


@dataclass
class Statement:
    key: str
    txns: list[Txn]
    opening: Decimal
    start: dt.date
    end: dt.date
    last4: str = "1234"
    rows: list[dict] = field(default_factory=list)  # computed
    closing: Decimal = Decimal(0)
    previous: Decimal = Decimal(0)  # cards

    def __post_init__(self) -> None:
        card = FORMATS[self.key]["kind"] == "card"
        running = self.opening
        self.previous = self.opening
        for t in self.txns:
            # a card counts what is owed (debits raise it); a bank counts what is held
            running = running + t.debit - t.credit if card else running + t.credit - t.debit
            self.rows.append({"txn": t, "balance": running})
        self.closing = running


def money(value: Decimal) -> str:
    return f"{value:,.2f}"


def _pdf(pages: list[list[tuple[float, float, str]]]) -> bytes:
    """A PDF with real text placed at (x, y) points on each page (Helvetica 9)."""
    objs: list[str] = ["<< /Type /Catalog /Pages 2 0 R >>", ""]
    page_ids = []
    font_id = 3 + 2 * len(pages)
    for i, items in enumerate(pages):
        stream = (
            "BT /F1 9 Tf "
            + " ".join(
                f"1 0 0 1 {x:.1f} {y:.1f} Tm ({t.replace('(', '[').replace(')', ']')}) Tj"
                for x, y, t in items
            )
            + " ET"
        )
        page_id = 3 + 2 * i
        page_ids.append(page_id)
        objs.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
            f"/Contents {page_id + 1} 0 R "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> >>"
        )
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    objs[1] = (
        f"<< /Type /Pages /Kids [{' '.join(f'{p} 0 R' for p in page_ids)}] /Count {len(pages)} >>"
    )
    objs.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def _d(st: Statement, day: dt.date) -> str:
    return (
        day.strftime(FORMATS[st.key]["py"]).upper()
        if "%b" in FORMATS[st.key]["py"]
        else day.strftime(FORMATS[st.key]["py"])
    )


def render_pdf(st: Statement, *, drop_page: int | None = None) -> bytes:
    spec = FORMATS[st.key]
    card = spec["kind"] == "card"
    pages: list[list[tuple[float, float, str]]] = []
    chunks = [st.rows[i : i + ROWS_PER_PAGE] for i in range(0, max(len(st.rows), 1), ROWS_PER_PAGE)]
    for n, chunk in enumerate(chunks, start=1):
        items: list[tuple[float, float, str]] = []
        y = 800.0
        if n == 1:
            head = [
                spec["name"],
                "CREDIT CARD STATEMENT" if card else "STATEMENT OF ACCOUNT",
                f"Customer: {HOLDER}",
                f"Account No: XXXXXXXX{st.last4}",
                f"Statement Period: {_d(st, st.start)} to {_d(st, st.end)}",
                (
                    f"Previous Balance: {money(st.previous)}"
                    if card
                    else f"Opening Balance: {money(st.opening)}"
                ),
            ]
            for h in head:
                items.append((30, y, h))
                y -= 14
            y -= 6
            if card:
                items += [(30, y, "Date"), (105, y, "Transaction details"), (470, y, "Amount")]
            else:
                items += [
                    (30, y, "Date"),
                    (105, y, "Narration"),
                    (335, y, "Debit"),
                    (405, y, "Credit"),
                    (475, y, "Balance"),
                ]
            y -= 16
        for row in chunk:
            t: Txn = row["txn"]
            if card:
                amt = t.debit if t.debit else t.credit
                suffix = "Dr" if t.debit else "Cr"
                items += [
                    (30, y, _d(st, t.day)),
                    (105, y, t.narration),
                    (470, y, f"{money(amt)} {suffix}"),
                ]
            else:
                items += [(30, y, _d(st, t.day)), (105, y, t.narration)]
                if t.debit:
                    items.append((335, y, money(t.debit)))
                if t.credit:
                    items.append((405, y, money(t.credit)))
                items.append((475, y, money(row["balance"])))
            y -= 15
        if n == len(chunks):
            y -= 10
            if card:
                items.append((30, y, f"Total Amount Due: {money(st.closing)}"))
            else:
                items.append((30, y, f"Closing Balance: {money(st.closing)}"))
        items.append((30, 30, f"Page {n} of {len(chunks)}"))
        pages.append(items)
    if drop_page is not None:
        del pages[drop_page - 1]
    return _pdf(pages)


def render_rows(st: Statement, headers: dict[str, str] | None = None) -> list[list[str]]:
    """A spreadsheet: a header row then one row per transaction (no balances unless asked)."""
    h = headers or {
        "date": "Txn Date",
        "desc": "Description",
        "debit": "Withdrawal",
        "credit": "Deposit",
        "bal": "Balance",
    }
    rows = [[h["date"], h["desc"], h["debit"], h["credit"], h["bal"]]]
    for r in st.rows:
        t = r["txn"]
        rows.append(
            [
                t.day.strftime("%d/%m/%Y"),
                t.narration,
                money(t.debit) if t.debit else "",
                money(t.credit) if t.credit else "",
                money(r["balance"]),
            ]
        )
    return rows


def render_xlsx(rows: list[list[str]]) -> bytes:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def sample_txns(start: dt.date, count: int = 8, *, upi: bool = True) -> list[Txn]:
    """Deterministic transactions inside a month, including two identical same-day payments."""
    plan = [
        (1, "UPI/DR/123456789012/Ravi Kumar/HDFC/ravi@okhdfc", "250.00", None),
        (2, "SALARY ACME CORP", None, "50000.00"),
        (2, "UPI/DR/223456789012/Chai Stall/SBI/chai@oksbi", "40.00", None),
        (2, "UPI/DR/323456789012/Chai Stall/SBI/chai@oksbi", "40.00", None),
        (5, "ATM WDL TESTCITY", "2000.00", None),
        (9, "NEFT RENT PAYMENT", "18000.00", None),
        (14, "INTEREST CREDIT", None, "35.50"),
        (20, "CARD PAYMENT TEST", "1200.75", None),
    ]
    out = []
    for dayno, narr, debit, credit in plan[:count]:
        out.append(
            Txn(
                start.replace(day=dayno),
                narr if upi or "UPI" not in narr else "POS",
                Decimal(debit or 0),
                Decimal(credit or 0),
            )
        )
    return out


def statement(
    key: str,
    *,
    start: dt.date = dt.date(2026, 10, 1),
    end: dt.date = dt.date(2026, 10, 31),
    opening: str | None = None,
    count: int = 8,
    last4: str = "1234",
) -> Statement:
    card = FORMATS[key]["kind"] == "card"
    return Statement(
        key,
        sample_txns(start, count),
        Decimal(opening or ("60000.00" if card else "10000.00")),
        start,
        end,
        last4,
    )


# ------------------------------------------------------------------ reader definitions


def date_regex(fmt: str) -> str:
    import re

    sub = {"YYYY": r"\d{4}", "YY": r"\d{2}", "MMM": "[A-Za-z]{3}", "MM": r"\d{2}", "DD": r"\d{2}"}
    return "".join(
        sub.get(t, re.escape(t)) for t in re.findall(r"YYYY|YY|MMM|MM|DD|[^A-Za-z]+", fmt)
    )


def definition(key: str) -> dict:
    spec = FORMATS[key]
    inst = spec["inst"]
    card = spec["kind"] == "card"
    amount_conv = {
        "thousands": ",",
        "decimal": ".",
        "negative": "drcr_suffix" if card else "separate_columns",
        "debit_marker": "Dr",
        "credit_marker": "Cr",
    }
    markers = [
        {"pattern": spec["name"], "weight": 60, "region": "first_page"},
        {"pattern": "Statement Period", "weight": 20, "region": "first_page"},
    ]
    fields: dict = {
        "period_start": {
            "pattern": r"Statement Period: (?P<value>.+) to ",
            "type": "date",
            "region": "first_page",
        },
        "period_end": {
            "pattern": r"Statement Period: .+ to (?P<value>.+)$",
            "type": "date",
            "region": "first_page",
        },
        "account_last4": {
            "pattern": r"Account No: [X0-9]+(?P<value>[0-9]{4})$",
            "type": "last4",
            "region": "first_page",
        },
        "holder_name": {
            "pattern": r"Customer: (?P<value>.+)$",
            "type": "text",
            "region": "first_page",
        },
    }
    if card:
        fields["previous_balance"] = {
            "pattern": r"Previous Balance: (?P<value>[\d,\.]+)",
            "type": "amount",
            "region": "first_page",
        }
        fields["total_amount_due"] = {
            "pattern": r"Total Amount Due: (?P<value>[\d,\.]+)",
            "type": "amount",
            "region": "last_page",
        }
        table = {
            "mode": "line_regex",
            "start": {"pattern": r"Transaction details"},
            "end": {"pattern": r"Total Amount Due"},
            "skip_lines": [{"pattern": r"^Page \d+ of \d+$"}],
            "line_regex": "^(?P<date>"
            + date_regex(spec["fmt"])
            + r") (?P<narration>.+?) (?P<amount>[\d,]+\.\d{2} (?:Dr|Cr))$",
        }
        conventions = {
            "date_formats": [spec["fmt"]],
            "amount": amount_conv,
            "balance_sign": "owed_positive",
        }
        gate = {"kind": "card_totals"}
        st_type = "credit_card"
    else:
        fields["opening_balance"] = {
            "pattern": r"Opening Balance: (?P<value>[\d,\.]+)",
            "type": "amount",
            "region": "first_page",
        }
        fields["closing_balance"] = {
            "pattern": r"Closing Balance: (?P<value>[\d,\.]+)",
            "type": "amount",
            "region": "last_page",
        }
        table = {
            "mode": "columns",
            "start": {"pattern": r"^Date Narration Debit Credit Balance$"},
            "end": {"pattern": r"Closing Balance"},
            "skip_lines": [{"pattern": r"^Page \d+ of \d+$"}, {"pattern": r"^Date Narration"}],
            "columns": [
                {"role": r, "x0": round(a / PAGE_W, 4), "x1": round(b / PAGE_W, 4)}
                for r, (a, b) in COLS.items()
            ],
            "row_starts_when": r"^[0-9]",
        }
        conventions = {"date_formats": [spec["fmt"]], "amount": amount_conv}
        gate = {"kind": "chain"}
        st_type = "bank_account"
    return {
        "schema_version": 1,
        "key": key,
        "name": spec["name"].title(),
        "institution_code": inst,
        "statement_type": st_type,
        "input": "pdf",
        "detect": {"min_score": 60, "markers": markers},
        "fields": fields,
        "table": table,
        "conventions": conventions,
        "gate": gate,
        "narration": [],
    }


def sheet_definition(key: str = "sample.bank_account.sheet") -> dict:
    return {
        "schema_version": 1,
        "key": key,
        "name": "Sample sheet",
        "institution_code": None,
        "statement_type": "bank_account",
        "input": "sheet",
        "detect": {
            "min_score": 10,
            "markers": [{"pattern": "Txn Date", "weight": 10, "region": "sheet_header"}],
        },
        "fields": {},
        "table": {
            "mode": "sheet_columns",
            "sheet": {
                "header_row": 1,
                "headers": {
                    "date": "Txn Date",
                    "description": "Description",
                    "debit": "Withdrawal",
                    "credit": "Deposit",
                    "balance": "Balance",
                },
            },
        },
        "conventions": {
            "date_formats": ["DD/MM/YYYY"],
            "amount": {"thousands": ",", "decimal": ".", "negative": "separate_columns"},
        },
    }


def write_all(target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for key in FORMATS:
        st = statement(key)
        (target / f"{key}.pdf").write_bytes(render_pdf(st))
        (target / f"{key}.json").write_text(json.dumps(definition(key), indent=2), encoding="utf-8")


if __name__ == "__main__":
    write_all(Path(sys.argv[1]))


# ------------------------------------------------------------------ alert emails (synthetic)

ALERT_TEXT = (
    "Dear Customer, Rs.{amount} has been {verb} from account XX{last4} on {date} "
    "to VPA {vpa} (UPI Ref No {rrn}). If this was not you, call your bank. -HDFC Bank"
)


def alert_text(
    amount: str = "250.00",
    verb: str = "debited",
    last4: str = "1234",
    date: str = "05-10-2026",
    vpa: str = "ravi@okhdfc",
    rrn: str = "123456789012",
) -> str:
    return ALERT_TEXT.format(amount=amount, verb=verb, last4=last4, date=date, vpa=vpa, rrn=rrn)


def alert_eml(
    text: str, sender: str = "alerts@hdfcbank.test", subject: str = "Transaction alert"
) -> bytes:
    return (
        f"From: HDFC Bank <{sender}>\r\nTo: owner@example.test\r\nSubject: {subject}\r\n"
        "Date: Mon, 05 Oct 2026 10:00:00 +0530\r\nMIME-Version: 1.0\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n\r\n" + text + "\r\n"
    ).encode()


def alert_definition() -> dict:
    return {
        "schema_version": 1,
        "key": "hdfc.alert.email",
        "name": "HDFC Bank alert",
        "institution_code": "HDFC",
        "statement_type": "alert",
        "input": "email",
        "detect": {
            "min_score": 60,
            "markers": [{"pattern": "has been (debited|credited) from account", "weight": 60}],
            "sender_hints": ["alerts@hdfcbank.test"],
        },
        "conventions": {
            "date_formats": ["DD-MM-YYYY"],
            "amount": {"thousands": ",", "decimal": ".", "negative": "minus"},
        },
        "alert": {
            "amount": {"pattern": r"Rs\.(?P<value>[\d,]+\.\d{2}) has been", "type": "amount"},
            "direction": {"pattern": r"has been (?P<value>debited|credited)", "type": "text"},
            "direction_map": {"debited": "debit", "credited": "credit"},
            "account_last4": {"pattern": r"account XX(?P<value>\d{4})", "type": "last4"},
            "date": {"pattern": r" on (?P<value>\d{2}-\d{2}-\d{4}) ", "type": "date"},
            "reference": {"pattern": r"UPI Ref No (?P<value>\d{12})", "type": "text"},
            "merchant": {"pattern": r"to VPA (?P<value>\S+) \(", "type": "text"},
        },
    }
