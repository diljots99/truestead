"""Pure domain rules: reading check, lenders, classification, flags, utilisation, masking."""

from __future__ import annotations

import dataclasses
import datetime as dt
from decimal import Decimal

from pfm.credit.domain import disputes, flags, lenders, masking, reference, utilisation
from pfm.credit.domain.classify import classify, month_class
from pfm.credit.domain.reading_check import reading_check
from pfm.credit.domain.schema import ReadAccount, ReadMonth, ReadSummary
from pfm.credit.domain.tradeline import enquiry_input, report_ref_input, tradeline_input
from tests.support.credit import HDFC, ICICI, UNION, sample_result

D = Decimal
TODAY = dt.date(2026, 11, 30)


def test_check_passes_on_consistent_report_and_allows_no_score() -> None:
    assert reading_check(sample_result()).passed
    r = sample_result(score_status="no_score_insufficient_history", score=None)
    assert reading_check(r).passed


def test_check_catches_each_kind_of_mismatch() -> None:
    base = sample_result()
    s = base.summary
    cases = [
        dataclasses.replace(base, accounts=base.accounts[:2]),
        dataclasses.replace(base, enquiries=base.enquiries[:1]),
        dataclasses.replace(base, summary=dataclasses.replace(s, total_sanctioned=D("1"))),
        dataclasses.replace(base, summary=dataclasses.replace(s, total_overdue=D("1"))),
        dataclasses.replace(base, summary=dataclasses.replace(s, closed_account_count=1)),
        dataclasses.replace(base, score=1000),
        dataclasses.replace(base, score=None),
        dataclasses.replace(base, report_date=None),
        dataclasses.replace(base, score_status="no_score_insufficient_history", score=5),
        dataclasses.replace(
            base, accounts=(dataclasses.replace(HDFC, lender_name=" "), ICICI, UNION)
        ),
        dataclasses.replace(
            base,
            accounts=(
                dataclasses.replace(HDFC, months=HDFC.months + HDFC.months[:1]),
                ICICI,
                UNION,
            ),
        ),
        dataclasses.replace(
            base,
            accounts=(
                dataclasses.replace(HDFC, months=(ReadMonth(dt.date(2027, 1, 1), 0),)),
                ICICI,
                UNION,
            ),
        ),
    ]
    for case in cases:
        assert not reading_check(case).passed
    assert reading_check(sample_result(score_min=None, score_max=None)).passed


def test_closed_accounts_are_counted_by_status_or_date() -> None:
    closed = dataclasses.replace(UNION, close_date=dt.date(2026, 1, 1))
    named = dataclasses.replace(HDFC, bureau_status="Closed")
    r = sample_result(accounts=(named, ICICI, closed))
    r = dataclasses.replace(
        r, summary=dataclasses.replace(r.summary, closed_account_count=2, active_account_count=1)
    )
    assert reading_check(r).passed


def test_lenders_normalise_and_resolve() -> None:
    assert lenders.normalise("HDFC Bank Ltd.") == "hdfc bank"
    assert lenders.resolve("HDFC Bank Limited") == "HDFC"
    assert lenders.resolve("Andhra Bank") == "UNION"
    assert lenders.resolve("Mystery Lender") is None
    assert lenders.resolve("Mystery Lender", {"mystery lender": "AXIS"}) == "AXIS"
    assert lenders.resolve("Corporation Bank", {"other": "AXIS"}) == "UNION"


def test_classify_and_month_class() -> None:
    assert classify(HDFC).platform_kind == "home_loan" and classify(ICICI).revolving
    w = dataclasses.replace(HDFC, bureau_status="Written Off")
    assert classify(w).status_class == "adverse" and classify(w).adverse_label == "written_off"
    assert (
        classify(dataclasses.replace(HDFC, close_date=dt.date(2026, 1, 1))).status_class == "closed"
    )
    assert classify(ReadAccount("a", "Odd", bureau_status="?")).status_class == "unknown"
    assert month_class(None, None) == "no_data" and month_class(0, None) == "on_time"
    assert month_class(30, None) == "late" and month_class(None, "LOSS") == "adverse"


def test_keys_are_stable_and_distinct() -> None:
    a = tradeline_input("cibil", "HDFC Bank Ltd", "Housing Loan", dt.date(2021, 3, 15), "XXXX1234")
    assert a == tradeline_input(
        "cibil", "hdfc bank", "housing loan", dt.date(2021, 3, 15), "xxxx1234"
    )
    assert a != tradeline_input("cibil", "HDFC Bank", "Housing Loan", None, None)
    assert enquiry_input("cibil", TODAY, "X Ltd", None, None) != enquiry_input(
        "cibil", TODAY, "X Ltd", "p", D("1")
    )
    assert report_ref_input("cibil", "abc", TODAY, 1, 1, 1).startswith("ref|")
    assert report_ref_input("cibil", None, None, None, 1, 1).startswith("fallback|")


def test_reference_datasets_load() -> None:
    assert reference.scale_for("cibil") == (300, 900)
    assert "high_utilisation" in reference.templates()


def _acct(**over: object) -> flags.AccountView:
    fields: dict[str, object] = dict(
        key="k",
        lender_name="L",
        ownership="individual",
        match_state="matched",
        status_class="normal",
        adverse_label=None,
        bureau_status="Standard",
        close_date=None,
        date_reported=TODAY,
        current_balance=D("100"),
        overdue_amount=None,
    )
    fields.update(over)
    return flags.AccountView(**fields)  # type: ignore[arg-type]


def _kinds(view: flags.ReportView, s: flags.FlagSettings | None = None) -> list[str]:
    return sorted(f.kind for f in flags.derive_flags(view, s))


def test_flag_rules() -> None:
    plat = flags.PlatformView(
        {"kind": "loan", "id": "1"},
        D("90"),
        True,
        dt.date(2026, 1, 1),
        {"2026-10": "on_time", "2026-09": "late"},
    )
    months = (
        flags.MonthView(dt.date(2026, 10, 1), 30, None, "late"),
        flags.MonthView(dt.date(2026, 9, 1), 30, None, "late"),
        flags.MonthView(dt.date(2026, 8, 1), 60, None, "late"),
        flags.MonthView(dt.date(2026, 7, 1), 0, None, "on_time"),
    )
    acct = _acct(months=months, platform=plat, overdue_amount=D("5"), ownership="guarantor")
    view = flags.ReportView(TODAY, "mismatch", (acct,))
    got = flags.derive_flags(view)
    kinds = sorted(f.kind for f in got)
    assert kinds == sorted(
        [
            "late_payment",
            "late_payment",
            "late_payment",
            "overdue_amount",
            "balance_difference",
            "closed_reported_open",
            "guarantor_or_joint",
            "identity_mismatch",
        ]
    )
    verdicts = {f.details["month"]: f.details["platform"] for f in got if f.kind == "late_payment"}
    assert verdicts == {"2026-10": "disagrees", "2026-09": "agrees", "2026-08": "unknown"}
    assert _kinds(
        view, flags.FlagSettings(rule_switches={"late_payment": False, "identity_mismatch": False})
    )[:1] != ["late_payment"]


def test_unknown_possible_adverse_enquiry_missing_and_coverage() -> None:
    adverse = _acct(key="a", match_state="unknown", status_class="adverse", bureau_status="Settled")
    possible = _acct(key="b", match_state="possible_match")
    gap = _acct(key="c", match_state="unknown", coverage_gap=True)
    enq = (
        flags.EnquiryView("e1", "X", TODAY, "not_recognised"),
        flags.EnquiryView("e2", "Y", TODAY, "recognised"),
    )
    miss = (flags.MissingView({"kind": "loan", "id": "9"}, "Kotak loan"),)
    view = flags.ReportView(TODAY, "match", (adverse, possible, gap), enq, miss)
    assert _kinds(view) == sorted(
        [
            "unknown_account",
            "adverse_status",
            "possible_match_unconfirmed",
            "unrecognised_enquiry",
            "missing_from_report",
        ]
    )


def test_balance_difference_needs_known_platform_and_beats_tolerance() -> None:
    near = _acct(platform=flags.PlatformView({"kind": "loan", "id": "1"}, D("99.50")))
    unknown = _acct(platform=flags.PlatformView({"kind": "loan", "id": "1"}, None))
    assert _kinds(flags.ReportView(TODAY, None, (near,))) == []
    assert _kinds(flags.ReportView(TODAY, None, (unknown,))) == []
    young = _acct(platform=flags.PlatformView({"kind": "loan", "id": "1"}, D("100"), True, TODAY))
    assert _kinds(flags.ReportView(TODAY, None, (young,))) == []
    assert flags.platform_agreement("late", None) == "unknown"


def test_utilisation_ceiling_to_the_paisa() -> None:
    pay = utilisation.payment_to_threshold(D("150000"), D("200000"), D("0.30"))
    assert pay == D("90000.00")
    odd = utilisation.payment_to_threshold(D("100.003"), D("100"), D("0.30"))
    assert odd == D("70.01")
    assert utilisation.payment_to_threshold(D("10"), D("100"), D("0.30")) == D("0.00")
    assert utilisation.utilisation(D("1"), D("0")) is None
    assert utilisation.overall([]) is None
    assert utilisation.overall([(D(1), D(2)), (D(3), D(4))]) == (D(4), D(6))


def test_masking() -> None:
    assert masking.mask_detail("pan", "ABCDE1234F") == "ABCDE****F"
    assert masking.mask_detail("phone", "9876543210") == "XXXXXX3210"
    assert masking.mask_detail("email", "me@example.test") == "m***@example.test"
    assert masking.mask_detail("dob", "1990-03-12") == "12 Mar 19**"
    assert masking.mask_detail("dob", "garbage") == "**/**/****"
    assert masking.mask_detail("address", "1 Test Road Nowhere") == "1 … Nowhere"
    assert masking.mask_detail("address", "Home") == "…"
    assert masking.mask_detail("name", "A Person") == "A P*****"
    assert masking.mask_detail("other_id", "ABCD123456") == "XXXXXX3456"


def test_mask_for_external_removes_identifiers_but_keeps_facts() -> None:
    text = (
        "CIBIL REPORT\nPERSONAL DETAILS\nName: A Person\nPAN: ABCDE1234F\nACCOUNTS\n"
        "Lender: HDFC Bank Ltd Number: 5000123456 balance 4,200,000\n"
        "Contact me@example.test or 9876543210, PAN ABCDE1234F again, date of birth: 12-03-1990\n"
        "Aadhaar 1234 5678 9012\nFlat no 4 Some Road\n"
    )
    out = masking.mask_for_external(text)
    for secret in (
        "ABCDE1234F",
        "9876543210",
        "me@example.test",
        "5000123456",
        "A Person",
        "Some Road",
    ):
        assert secret not in out
    assert "HDFC Bank Ltd" in out and "4,200,000" in out and "…3456" in out
    assert masking.mask_for_external("no section here 9876543210").count("PHONE-1") == 1


def test_dispute_rules() -> None:
    assert disputes.subjects_valid(1, None, None) and not disputes.subjects_valid(1, 2, None)
    assert not disputes.subjects_valid(None, None, None)
    assert disputes.account_corrected(False, False) and disputes.account_corrected(True, True)
    assert not disputes.account_corrected(True, False)
    assert disputes.late_month_corrected(True, 0) and not disputes.late_month_corrected(True, 30)
    assert disputes.adverse_corrected(True, "normal") and not disputes.adverse_corrected(
        True, "adverse"
    )
    assert disputes.balance_corrected(True, D("0.5"), D("1")) and not disputes.balance_corrected(
        True, None, D("1")
    )
    assert disputes.enquiry_corrected(False) and not disputes.enquiry_corrected(True)


def test_summary_dataclass_defaults() -> None:
    assert ReadSummary().account_count is None
