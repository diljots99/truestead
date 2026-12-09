"""Salary slip parsing and its rules, over invented slips."""

from __future__ import annotations

import datetime as dt
import importlib.util
from decimal import Decimal
from pathlib import Path
from typing import Any

from pfm.payroll.domain import slip

_GEN = Path(__file__).resolve().parents[4] / "tests/fixtures/anonymised/payroll/generate.py"
_spec = importlib.util.spec_from_file_location("payroll_generate", _GEN)
assert _spec and _spec.loader
gen: Any = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)


def test_reads_every_figure_of_a_slip() -> None:
    parsed = slip.parse(gen.slip_lines())
    gross, taken, net = gen.figures()
    assert parsed.employer == gen.EMPLOYER
    assert parsed.period == dt.date(2025, 3, 1)
    assert parsed.gross == gross and parsed.total_deductions == taken and parsed.net == net
    assert parsed.earnings["Basic"] == Decimal(30000)
    assert parsed.earnings["Night Allowance"] == Decimal(1500)  # the month's amount, not the rate
    assert parsed.earnings["Other"] == Decimal(2000)
    assert parsed.deductions == {
        "PF": Decimal(1800),
        "ESI": Decimal(0),
        "TDS": Decimal(2500),
        "Loyalty Bonus": Decimal(0),
        "Others": Decimal(0),
    }
    assert parsed.problems == [] and slip.tie_out(parsed) == []


def test_net_pay_on_the_same_line_and_a_four_digit_year() -> None:
    parsed = slip.parse(gen.slip_lines("March 2024", net_style="same"))
    assert parsed.period == dt.date(2024, 3, 1)
    assert parsed.net == gen.figures()[2]


def test_rupee_sign_and_decimals_are_read() -> None:
    lines = [
        "Test Employer",
        "Salary Slip for the month of Jan 21",
        "Earnings Monthly Rate Current month Deductions Amount",
        "Basic ₹ 1,000.50 ₹ 1,000.50 PF ₹ 100.25",
        "Gross Earnings ₹ 1,000.50 ₹ 1,000.50 Gross Deductions ₹ 100.25",
        "₹ 900.25",
        "Net Payable",
    ]
    parsed = slip.parse(lines)
    assert parsed.net == Decimal("900.25") and slip.tie_out(parsed) == []


def test_net_pay_below_the_label_is_found() -> None:
    lines = gen.slip_lines()
    i = lines.index("Net Payable")
    lines[i - 1], lines[i] = lines[i], lines[i - 1]
    assert slip.parse(lines).net == gen.figures()[2]


def test_a_repeated_label_adds_up() -> None:
    parsed = slip.parse(gen.slip_lines(extra=(("Other", 1000), ("Other", 1000))))
    assert parsed.earnings["Other"] == Decimal(2000)


def test_a_slip_whose_net_is_wrong_fails_tie_out() -> None:
    parsed = slip.parse(gen.slip_lines(net_delta=10))
    assert slip.tie_out(parsed) == ["Gross earnings less deductions does not equal the net pay."]


def test_earnings_and_deductions_that_do_not_add_up_are_reported() -> None:
    parsed = slip.parse(gen.slip_lines())
    parsed.earnings["Basic"] += 1
    parsed.deductions["PF"] += 1
    problems = slip.tie_out(parsed)
    assert "The earnings do not add up to the gross earnings." in problems
    assert "The deductions do not add up to the gross deductions." in problems


def test_missing_totals_are_reported() -> None:
    assert slip.tie_out(slip.ParsedSlip()) == ["The slip's totals could not be read."]


def test_missing_month_table_totals_and_net_are_problems() -> None:
    assert "The month of this salary slip could not be read." in slip.parse(["Employer"]).problems
    assert slip.parse([]).employer == ""
    no_table = slip.parse(["Employer", "Salary Slip for the month of Mar 25"])
    assert "The earnings and deductions table was not found." in no_table.problems
    lines = [line for line in gen.slip_lines() if not line.startswith("Gross Earnings")]
    assert (
        "The gross earnings and gross deductions line was not found." in slip.parse(lines).problems
    )
    no_net = [line for line in gen.slip_lines() if line != "Net Payable"]
    assert "The net pay could not be read." in slip.parse(no_net).problems
    odd = [*gen.slip_lines()[:6], "???", *gen.slip_lines()[6:]]
    assert "A line of the table was not understood." in slip.parse(odd).problems


def test_a_month_name_that_is_not_one_is_not_a_period() -> None:
    parsed = slip.parse(["Employer", "Salary Slip for the month of Xyz 25"])
    assert parsed.period is None


def test_credit_window_runs_from_month_start_to_the_fifteenth_after() -> None:
    assert slip.credit_window(dt.date(2025, 12, 1)) == (dt.date(2025, 12, 1), dt.date(2026, 1, 15))
    assert slip.credit_window(dt.date(2025, 2, 1)) == (dt.date(2025, 2, 1), dt.date(2025, 3, 15))


def test_pick_credit_states() -> None:
    month = dt.date(2025, 3, 1)
    assert slip.pick_credit([], month) == (None, "unmatched")
    assert slip.pick_credit([("a", dt.date(2025, 3, 31))], month) == ("a", "matched")
    near = [("a", dt.date(2025, 3, 31)), ("b", dt.date(2025, 4, 10))]
    assert slip.pick_credit(near, month) == ("a", "matched")
    tie = [("a", dt.date(2025, 3, 30)), ("b", dt.date(2025, 4, 1))]
    assert slip.pick_credit(tie, month) == (None, "ambiguous")


def test_a_net_payable_label_with_no_amount_beside_it_is_a_problem() -> None:
    lines = [line for line in gen.slip_lines() if not line.startswith("Rs ")]
    parsed = slip.parse(lines)
    assert parsed.net is None and "The net pay could not be read." in parsed.problems
