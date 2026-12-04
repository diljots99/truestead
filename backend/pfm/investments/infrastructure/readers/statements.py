"""Statement text parsers for the four investment statement kinds (F03 reader hooks, FR-005).

Each parser takes the statement's lines of text and returns the `sections` (one per folio, scheme
account or member, for the unit or money gate) and `transactions` that `imports.service` gates
and posts. They read exact decimals from text and never guess: a line they do not recognise inside
a section goes to `problems`, so a gap shows on the review screen instead of passing quietly.

The line layouts here are the ones the synthetic fixtures use (`tests/fixtures/anonymised/f06/`);
they follow the usual shape of each statement. Checking them against the owner's real statements
is listed in `docs/pending-work.md`.
"""

from __future__ import annotations

import calendar
import datetime as dt
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

AMOUNT = r"\(?-?[\d,]+(?:\.\d+)?\)?"
DATE = r"\d{1,2}-[A-Za-z]{3}-\d{4}"


@dataclass
class Parsed:
    sections: list[dict[str, Any]] = field(default_factory=list)
    transactions: list[dict[str, Any]] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def number(text: str) -> Decimal:
    """`1,234.50` -> 1234.50 and `(50.000)` -> -50.000, exact."""
    negative = text.startswith("(") or text.startswith("-")
    value = Decimal(text.strip("()-").replace(",", ""))
    return -value if negative else value


MONTHS = {m: i for i, m in enumerate(calendar.month_abbr) if m}


def day(text: str) -> dt.date:
    d, mon, y = text.split("-")
    return dt.date(int(y), MONTHS[mon.title()], int(d))


def last4(text: str) -> str:
    """The last four characters the way a holding stores them (spaces and hyphens dropped)."""
    return "".join(ch for ch in text.strip().upper() if ch not in " -")[-4:]


def _iso(value: dt.date) -> str:
    return value.isoformat()


def _text(value: Decimal) -> str:
    return format(value, "f")


def _close(section: dict[str, Any]) -> dict[str, Any]:
    for name in ("opening", "added", "removed", "closing"):
        if isinstance(section.get(name), Decimal):
            section[name] = _text(section[name])
    return section


# ---------------------------------------------------------------------------------- CAS (funds)

_FOLIO = re.compile(r"^Folio No:\s*(?P<folio>[\w/ -]+?)(?:\s+PAN:.*)?$")
_SCHEME = re.compile(r"^(?P<name>.+?)\s+ISIN:\s*(?P<isin>[A-Z]{2}[A-Z0-9]{9}\d)\s*$")
_OPEN_UNITS = re.compile(r"^Opening Unit Balance:\s*(?P<v>" + AMOUNT + ")$")
_CLOSE_UNITS = re.compile(r"^Closing Unit Balance:\s*(?P<v>" + AMOUNT + ")$")
_NAV_LINE = re.compile(
    r"^NAV on (?P<d>" + DATE + r"):\s*INR\s*(?P<nav>[\d,.]+)\s+Market Value on "
    r"(?P=d):\s*INR\s*(?P<mv>[\d,.]+)$"
)
_CAS_ROW = re.compile(
    r"^(?P<d>" + DATE + r")\s+(?P<what>[A-Za-z ]+?)\s+(?P<amount>" + AMOUNT + r")"
    r"(?:\s+(?P<units>" + AMOUNT + r")\s+(?P<nav>[\d,.]+)\s+(?P<balance>" + AMOUNT + r"))?$"
)
_CAS_KINDS = (
    ("systematic", "sip_instalment"),
    ("sip", "sip_instalment"),
    ("purchase", "purchase"),
    ("redemption", "redemption"),
    ("switch in", "switch_in"),
    ("switch out", "switch_out"),
    ("dividend reinvest", "dividend_reinvest"),
    ("dividend payout", "dividend_payout"),
)


def _cas_kind(what: str) -> str | None:
    lowered = what.lower()
    return next((kind for word, kind in _CAS_KINDS if word in lowered), None)


def parse_cas_mf(lines: Sequence[str]) -> Parsed:
    out = Parsed()
    section: dict[str, Any] | None = None
    ref = ""
    last: dict[str, Any] | None = None
    for raw in lines:
        text = " ".join(raw.split())
        if not text:
            continue
        if m := _FOLIO.match(text):
            ref = last4(m["folio"])
        elif (m := _SCHEME.match(text)) and ref:
            section = {
                "key": ref,
                "scheme": m["name"],
                "isin": m["isin"],
                "decimals": 3,
                "added": Decimal(0),
                "removed": Decimal(0),
            }
            out.sections.append(section)
        elif section is None:
            continue
        elif m := _OPEN_UNITS.match(text):
            section["opening"] = number(m["v"])
        elif m := _CLOSE_UNITS.match(text):
            section["closing"] = number(m["v"])
        elif m := _NAV_LINE.match(text):
            section["as_of"] = _iso(day(m["d"]))
            section["nav"] = m["nav"].replace(",", "")
            section["market_value"] = m["mv"].replace(",", "")
        elif (m := _CAS_ROW.match(text)) and (kind := _cas_kind(m["what"])):
            last = _cas_row(out, section, ref, m, kind)
        elif m and "stamp duty" in m["what"].lower() and last is not None:
            last["stamp_duty"] = _text(number(m["amount"]))
        else:
            out.problems.append(f"Line not understood: {text[:80]}")
    return _finish(out)


def _cas_row(
    out: Parsed, section: dict[str, Any], ref: str, m: re.Match[str], kind: str
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "holding_ref": ref,
        "type": kind,
        "trade_date": _iso(day(m["d"])),
        "reference": f"{section['isin']}",
    }
    amount = number(m["amount"])
    if m["units"] is None:  # a dividend paid out has an amount and no units
        row["gross_amount"] = _text(abs(amount))
    else:
        units = number(m["units"])
        row["quantity"] = _text(abs(units))
        row["price"] = m["nav"].replace(",", "")
        row["gross_amount"] = _text(abs(amount))
        if units >= 0:
            section["added"] += units
        else:
            section["removed"] += -units
    out.transactions.append(row)
    return row


def _finish(out: Parsed) -> Parsed:
    for section in out.sections:
        if "opening" not in section or "closing" not in section:
            out.problems.append(f"No balances for {section.get('scheme', section['key'])}.")
        _close(section)
    return out


# ------------------------------------------------------------------------------ CAS (depository)

_BO = re.compile(r"^BO ID:\s*(?P<id>\d+)$")
_DEMAT_HEAD = re.compile(
    r"^(?P<name>.+?)\s+ISIN:\s*(?P<isin>[A-Z]{2}[A-Z0-9]{9}\d)\s+Opening:\s*(?P<open>"
    + AMOUNT
    + ")$"
)
_DEMAT_ROW = re.compile(
    r"^(?P<d>" + DATE + r")\s+(?P<what>Credit|Debit)\s+(?P<qty>[\d,.]+)(?:\s+(?P<ref>\S+))?$"
)
_DEMAT_CLOSE = re.compile(r"^Closing:\s*(?P<v>" + AMOUNT + r")(?:\s+as on (?P<d>" + DATE + r"))?$")


def parse_cas_demat(lines: Sequence[str]) -> Parsed:
    out = Parsed()
    section: dict[str, Any] | None = None
    ref = ""
    for raw in lines:
        text = " ".join(raw.split())
        if not text:
            continue
        if m := _BO.match(text):
            ref = last4(m["id"])
        elif (m := _DEMAT_HEAD.match(text)) and ref:
            section = {
                "key": ref,
                "scheme": m["name"],
                "isin": m["isin"],
                "decimals": 3,
                "opening": number(m["open"]),
                "added": Decimal(0),
                "removed": Decimal(0),
            }
            out.sections.append(section)
        elif section is None:
            continue
        elif m := _DEMAT_ROW.match(text):
            quantity = number(m["qty"])
            credit = m["what"] == "Credit"
            section["added" if credit else "removed"] += quantity
            out.transactions.append(
                {
                    "holding_ref": ref,
                    "type": "purchase" if credit else "sale",
                    "trade_date": _iso(day(m["d"])),
                    "quantity": _text(quantity),
                    "reference": m["ref"] or section["isin"],
                }
            )
        elif m := _DEMAT_CLOSE.match(text):
            section["closing"] = number(m["v"])
            if m["d"]:
                section["as_of"] = _iso(day(m["d"]))
        else:
            out.problems.append(f"Line not understood: {text[:80]}")
    return _finish(out)


# ----------------------------------------------------------------------------------- EPF passbook

_MEMBER = re.compile(r"^Member ID:\s*(?P<id>\S+)$")
_EPF_OPEN = re.compile(r"^Opening Balance:\s*(?P<v>" + AMOUNT + ")$")
_EPF_CLOSE = re.compile(r"^Closing Balance:\s*(?P<v>" + AMOUNT + ")$")
_EPF_ROW = re.compile(
    r"^(?P<m>[A-Za-z]{3})-(?P<y>\d{4})\s+(?P<what>Employee Contribution|Employer Contribution|"
    r"Interest|Withdrawal)\s+(?P<v>" + AMOUNT + ")$"
)
_EPF_TYPES = {
    "Employee Contribution": ("contribution_employee", "contributions"),
    "Employer Contribution": ("contribution_employer", "contributions"),
    "Interest": ("interest_credit", "interest"),
    "Withdrawal": ("withdrawal", "withdrawals"),
}


def parse_epf_passbook(lines: Sequence[str]) -> Parsed:
    out = Parsed()
    section: dict[str, Any] | None = None
    for raw in lines:
        text = " ".join(raw.split())
        if not text:
            continue
        if m := _MEMBER.match(text):
            section = {
                "key": last4(m["id"]),
                "contributions": Decimal(0),
                "interest": Decimal(0),
                "withdrawals": Decimal(0),
            }
            out.sections.append(section)
        elif section is None:
            continue
        elif text.startswith("Establishment:"):
            continue  # the employer's name is not a balance
        elif m := _EPF_OPEN.match(text):
            section["opening"] = number(m["v"])
        elif m := _EPF_CLOSE.match(text):
            section["closing"] = number(m["v"])
        elif m := _EPF_ROW.match(text):
            kind, bucket = _EPF_TYPES[m["what"]]
            amount = abs(number(m["v"]))
            section[bucket] += amount
            month = MONTHS[m["m"].title()]
            year = int(m["y"])
            when = dt.date(year, month, calendar.monthrange(year, month)[1])
            out.transactions.append(
                {
                    "holding_ref": section["key"],
                    "type": kind,
                    "trade_date": _iso(when),
                    "gross_amount": _text(amount),
                    "reference": f"{m['m']}-{m['y']}-{kind}",
                }
            )
        else:
            out.problems.append(f"Line not understood: {text[:80]}")
    for section in out.sections:
        if "opening" not in section or "closing" not in section:
            out.problems.append(f"No balances for member {section['key']}.")
        for name in ("opening", "contributions", "interest", "withdrawals", "closing"):
            if isinstance(section.get(name), Decimal):
                section[name] = _text(section[name])
    return out


# ---------------------------------------------------------------------------------- NPS statement

_PRAN = re.compile(r"^PRAN:\s*(?P<id>\d+)$")
_NPS_HEAD = re.compile(
    r"^(?P<tier>Tier I{1,2}) (?P<name>.+?) Opening Units:\s*(?P<open>" + AMOUNT + ")$"
)
_NPS_ROW = re.compile(
    r"^(?P<d>" + DATE + r")\s+(?P<what>Contribution|Redemption)\s+(?P<amount>" + AMOUNT + r")\s+"
    r"(?P<units>" + AMOUNT + r")\s+(?P<nav>[\d,.]+)$"
)
_NPS_CLOSE = re.compile(
    r"^Closing Units:\s*(?P<v>" + AMOUNT + r")(?:\s+as on (?P<d>" + DATE + r"))?$"
)


def parse_nps_statement(lines: Sequence[str]) -> Parsed:
    out = Parsed()
    section: dict[str, Any] | None = None
    ref = ""
    for raw in lines:
        text = " ".join(raw.split())
        if not text:
            continue
        if m := _PRAN.match(text):
            ref = last4(m["id"])
        elif (m := _NPS_HEAD.match(text)) and ref:
            section = {
                "key": ref,
                "tier": m["tier"],
                "scheme": m["name"],
                "decimals": 4,
                "opening": number(m["open"]),
                "added": Decimal(0),
                "removed": Decimal(0),
            }
            out.sections.append(section)
        elif section is None:
            continue
        elif m := _NPS_ROW.match(text):
            units = abs(number(m["units"]))
            buying = m["what"] == "Contribution"
            section["added" if buying else "removed"] += units
            out.transactions.append(
                {
                    "holding_ref": ref,
                    "type": "purchase" if buying else "redemption",
                    "trade_date": _iso(day(m["d"])),
                    "quantity": _text(units),
                    "price": m["nav"].replace(",", ""),
                    "gross_amount": _text(abs(number(m["amount"]))),
                    "reference": f"{section['tier']}-{section['scheme']}",
                }
            )
        elif m := _NPS_CLOSE.match(text):
            section["closing"] = number(m["v"])
            if m["d"]:
                section["as_of"] = _iso(day(m["d"]))
        else:
            out.problems.append(f"Line not understood: {text[:80]}")
    return _finish(out)
