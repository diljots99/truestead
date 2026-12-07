"""Rule-based suggestions (research R16): facts, rule and version shown; fixed templates only.

Nothing here predicts a score or names a product. Amounts come from the same functions as the
facts shown, so a hand computation from those facts reproduces them.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from pfm.credit.domain import reference, utilisation


@dataclass(frozen=True)
class RevolvingAccount:
    key: str
    lender_name: str
    balance: Decimal
    limit: Decimal
    source: str  # where the figures came from, e.g. 'report row <id>'
    statement_date: dt.date | None = None
    record: dict[str, str] | None = None


@dataclass(frozen=True)
class FlagFact:
    id: str
    kind: str
    subject_key: str
    details: dict[str, Any]
    state: str


@dataclass(frozen=True)
class OpenDispute:
    key: str
    bureau: str
    raised_on: dt.date
    last_reviewed_on: dt.date


@dataclass(frozen=True)
class SuggestionInputs:
    bureau: str
    report_date: dt.date
    today: dt.date
    report_id: str
    revolving: tuple[RevolvingAccount, ...] = ()
    flags: tuple[FlagFact, ...] = ()
    disputes: tuple[OpenDispute, ...] = ()
    utilisation_threshold: Decimal = Decimal("0.30")
    dispute_review_interval_days: int = 30
    refresh_interval_months: int = 3
    rule_switches: dict[str, bool] = field(default_factory=dict)


@dataclass(frozen=True)
class SuggestionSpec:
    rule_id: str
    rule_version: str
    subject_key: str
    facts: tuple[dict[str, str], ...]
    text: str
    facts_hash: str
    flag_key: str | None = None
    record: dict[str, str] | None = None


def _pct(ratio: Decimal) -> str:
    return f"{(ratio * 100).quantize(Decimal('0.1'))}%"


def money(value: Decimal) -> str:
    return f"₹{value:,.2f}"


def hash_facts(facts: tuple[dict[str, str], ...]) -> str:
    raw = json.dumps(facts, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def _build(
    rule: str,
    subject: str,
    values: dict[str, tuple[str, str]],
    flag: str | None = None,
    record: dict[str, str] | None = None,
) -> SuggestionSpec:
    tpl = reference.templates()[rule]
    facts = tuple({"name": n, "value": v, "source": s} for n, (v, s) in values.items())
    text = tpl["template"].format(**{n: v for n, (v, _s) in values.items()})
    return SuggestionSpec(
        rule, tpl["version"], subject, facts, text, hash_facts(facts), flag, record
    )


def _utilisation(i: SuggestionInputs) -> list[SuggestionSpec]:
    out: list[SuggestionSpec] = []
    for a in i.revolving:
        ratio = utilisation.utilisation(a.balance, a.limit)
        if ratio is None or ratio <= i.utilisation_threshold:
            continue
        pay = utilisation.payment_to_threshold(a.balance, a.limit, i.utilisation_threshold)
        statement = (
            a.statement_date.strftime("%d %b %Y").lstrip("0")
            if a.statement_date
            else "statement date not known"
        )
        out.append(
            _build(
                "high_utilisation",
                a.key,
                {
                    "lender": (a.lender_name, a.source),
                    "balance": (money(a.balance), a.source),
                    "limit": (money(a.limit), a.source),
                    "utilisation": (_pct(ratio), a.source),
                    "threshold": (_pct(i.utilisation_threshold), "your setting"),
                    "payment_to_threshold": (money(pay), "computed from the facts above"),
                    "statement_date": (
                        statement,
                        "card module" if a.statement_date else "not known",
                    ),
                },
                record=a.record,
            )
        )
    total = utilisation.overall((a.balance, a.limit) for a in i.revolving)
    if total is not None and len(i.revolving) > 1:
        bal, lim = total
        ratio = utilisation.utilisation(bal, lim)
        if ratio is not None and ratio > i.utilisation_threshold:
            pay = utilisation.payment_to_threshold(bal, lim, i.utilisation_threshold)
            src = f"report {i.report_id}"
            out.append(
                _build(
                    "high_utilisation_overall",
                    "overall",
                    {
                        "balance": (money(bal), src),
                        "limit": (money(lim), src),
                        "utilisation": (_pct(ratio), src),
                        "threshold": (_pct(i.utilisation_threshold), "your setting"),
                        "payment_to_threshold": (money(pay), "computed from the facts above"),
                    },
                )
            )
    return out


def _from_flags(i: SuggestionInputs) -> list[SuggestionSpec]:
    out: list[SuggestionSpec] = []
    for f in i.flags:
        if f.state in ("cleared", "resolved", "dismissed"):
            continue
        src = f"flag {f.id}"
        d = f.details
        if f.kind == "unknown_account":
            out.append(
                _build(
                    "dispute_unknown_account",
                    f.subject_key,
                    {
                        "lender": (str(d.get("lender", "")), src),
                        "account_type": (str(d.get("account_type", "account")), src),
                        "open_date": (str(d.get("open_date") or "not shown"), src),
                    },
                    flag=f.id,
                )
            )
        elif f.kind == "unrecognised_enquiry":
            out.append(
                _build(
                    "dispute_unrecognised_enquiry",
                    f.subject_key,
                    {
                        "lender": (str(d.get("lender", "")), src),
                        "enquiry_date": (str(d.get("enquiry_date", "")), src),
                        "purpose": (str(d.get("purpose") or "purpose not shown"), src),
                    },
                    flag=f.id,
                )
            )
        elif f.kind in ("late_payment", "adverse_status", "overdue_amount"):
            detail = {
                "late_payment": (
                    f"late payment shown for {d.get('month')} "
                    f"({d.get('days_past_due')} days past due)"
                ),
                "adverse_status": f"status shown as {d.get('status')}",
                "overdue_amount": f"overdue amount of ₹{Decimal(str(d.get('overdue', '0'))):,.2f}",
            }[f.kind]
            out.append(
                _build(
                    "review_adverse_or_late",
                    f"{f.kind}:{f.subject_key}",
                    {"lender": (str(d.get("lender", "")), src), "detail": (detail, src)},
                    flag=f.id,
                )
            )
        elif f.kind == "balance_difference":
            diff = Decimal(str(d["difference"]))
            out.append(
                _build(
                    "check_balance_difference",
                    f.subject_key,
                    {
                        "lender": (str(d.get("lender", "")), src),
                        "report_balance": (money(Decimal(str(d["report_balance"]))), src),
                        "platform_balance": (
                            money(Decimal(str(d["platform_balance"]))),
                            "your records",
                        ),
                        "difference": (
                            ("+" if diff >= 0 else "\u2212") + money(abs(diff)),
                            "computed from the facts above",
                        ),
                        "as_of": (str(d.get("as_of", "report date")), src),
                    },
                    flag=f.id,
                )
            )
    return out


def _disputes(i: SuggestionInputs) -> list[SuggestionSpec]:
    out = []
    for d in i.disputes:
        days = (i.today - d.last_reviewed_on).days
        if days <= i.dispute_review_interval_days:
            continue
        src = f"dispute {d.key}"
        out.append(
            _build(
                "follow_up_open_dispute",
                d.key,
                {
                    "bureau": (d.bureau, src),
                    "raised_on": (d.raised_on.isoformat(), src),
                    "days_open": (str(days), src),
                    "interval_days": (str(i.dispute_review_interval_days), "your setting"),
                },
            )
        )
    return out


def _refresh(i: SuggestionInputs) -> list[SuggestionSpec]:
    age = (i.today - i.report_date).days
    if age <= i.refresh_interval_months * 30:
        return []
    src = f"report {i.report_id}"
    return [
        _build(
            "report_refresh_overdue",
            i.bureau,
            {
                "bureau": (i.bureau.upper(), src),
                "report_date": (i.report_date.isoformat(), src),
                "age_days": (str(age), src),
                "interval_months": (str(i.refresh_interval_months), "your setting"),
            },
        )
    ]


def derive_suggestions(i: SuggestionInputs) -> list[SuggestionSpec]:
    specs = _utilisation(i) + _from_flags(i) + _disputes(i) + _refresh(i)

    def base(rule: str) -> str:  # the switch is per rule family
        return rule.split("_overall")[0]

    return [s for s in specs if i.rule_switches.get(base(s.rule_id), True)]
