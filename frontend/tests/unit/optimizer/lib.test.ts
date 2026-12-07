import { describe, expect, it } from "vitest";

import {
  type AdjustmentRow,
  type Objective,
  assessmentYear,
  eligibilityWords,
  limitingWords,
  moveObjective,
  overrideBody,
  pointsWords,
  ratePercent,
  typedTotal,
  weightsBody,
} from "@/lib/optimizer";
import { dateWords } from "@/lib/networth";

import { capacity, cost } from "./fixtures";

const ORDER: Objective[] = [
  "interest_saved",
  "debt_free_date",
  "emi_freed",
  "loans_closed",
  "liquidity_kept",
];

describe("rates and differences", () => {
  it("writes a fraction as a percentage without trailing zeros", () => {
    expect(ratePercent("0.0595")).toBe("5.95%");
    expect(ratePercent("0.135")).toBe("13.5%");
    expect(ratePercent("0.15")).toBe("15%");
    expect(ratePercent("0")).toBe("0%");
  });
  it("never turns an unknown into zero", () => {
    expect(ratePercent(null)).toBe("Unknown");
    expect(ratePercent(undefined)).toBe("Unknown");
    expect(pointsWords(null)).toBe("Unknown");
    expect(pointsWords(undefined)).toBe("Unknown");
  });
  it("signs a difference in points with a true minus", () => {
    expect(pointsWords("0.0087")).toBe("+0.87 points");
    expect(pointsWords("-0.0055")).toBe("−0.55 points");
  });
});

describe("ranking", () => {
  it("moves an objective and leaves the ends alone", () => {
    expect(moveObjective(ORDER, 1, -1)[0]).toBe("debt_free_date");
    expect(moveObjective(ORDER, 0, 1)[1]).toBe("interest_saved");
    expect(moveObjective(ORDER, 0, -1)).toBe(ORDER);
    expect(moveObjective(ORDER, 4, 1)).toBe(ORDER);
  });
  it("turns typed percentages into fractions only when they add up to 100", () => {
    const ok = {
      interest_saved: "40",
      debt_free_date: "20",
      emi_freed: "20",
      loans_closed: "10",
      liquidity_kept: "10",
    };
    expect(weightsBody(ok)).toEqual({
      interest_saved: "0.4",
      debt_free_date: "0.2",
      emi_freed: "0.2",
      loans_closed: "0.1",
      liquidity_kept: "0.1",
    });
    expect(weightsBody({ ...ok, liquidity_kept: "15" })).toBeNull();
    expect(weightsBody({ ...ok, liquidity_kept: "" })).toBeNull();
    expect(weightsBody({ ...ok, liquidity_kept: "ten" })).toBeNull();
  });
});

describe("words", () => {
  it("explains why a loan cannot take a prepayment", () => {
    expect(eligibilityWords(cost(), dateWords)).toBeNull();
    const locked = cost({
      eligibility: { status: "not_eligible", reason: "Locked in.", eligible_from: "2027-03-01" },
    });
    expect(eligibilityWords(locked, dateWords)).toBe("Locked in. Possible from 1 Mar 2027.");
    const blocked = cost({ eligibility: { status: "not_eligible", reason: null, eligible_from: null } });
    expect(eligibilityWords(blocked, dateWords)).toBe("This loan can't take a prepayment right now.");
  });
  it("says what limits the capacity", () => {
    expect(
      limitingWords(capacity({ limiting_reason: "forecast", limiting_date: "2026-12-20" }), dateWords),
    ).toContain("20 Dec 2026");
    expect(limitingWords(capacity({ limiting_reason: "tier" }), dateWords)).toContain("reserve");
    expect(limitingWords(capacity({ limiting_reason: "none" }), dateWords)).toContain("Nothing limits");
    expect(
      limitingWords(capacity({ limiting_reason: "forecast", limiting_date: null }), dateWords),
    ).toContain("Nothing limits");
  });
  it("names the assessment year", () => {
    expect(assessmentYear(new Date(2026, 11, 4))).toBe("2027-28");
    expect(assessmentYear(new Date(2027, 1, 1))).toBe("2027-28");
    expect(assessmentYear(new Date(2027, 3, 1))).toBe("2028-29");
  });
});

describe("adjusting", () => {
  const rows: AdjustmentRow[] = [
    { loanId: "a", amountText: "1,50,000", option: "reduce_tenure" },
    { loanId: "b", amountText: "  ", option: "reduce_emi" },
    { loanId: "c", amountText: "2,500.50", option: "reduce_emi" },
  ];
  it("builds the override from what is typed, skipping blanks", () => {
    expect(overrideBody(rows)).toEqual([
      { loan_id: "a", amount: "150000.00", option: "reduce_tenure" },
      { loan_id: "c", amount: "2500.50", option: "reduce_emi" },
    ]);
  });
  it("sends nothing while an amount is not an amount", () => {
    expect(overrideBody([{ loanId: "a", amountText: "12x", option: "reduce_tenure" }])).toBeNull();
  });
  it("totals the typed amounts exactly", () => {
    expect(typedTotal(rows)).toBe("152500.5");
    expect(typedTotal([{ loanId: "a", amountText: "x", option: "reduce_tenure" }])).toBe("0");
  });
});
