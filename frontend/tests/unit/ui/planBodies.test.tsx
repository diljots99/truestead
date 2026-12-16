import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }),
  usePathname: () => "/",
}));

import { BudgetCard } from "@/components/plan/BudgetCard";
import { AccuracyBody, FlagsBody, ItemsBody, ScenariosBody } from "@/components/plan/ForecastBodies";
import { GoalsBody } from "@/components/plan/GoalsBody";
import { OptimizerBody, rankLoans } from "@/components/plan/OptimizerBodies";
import { AisBody, DeductionsBody, PackBody, RulesBody } from "@/components/plan/TaxBodies";
import type { Goal } from "@/lib/goals";
import type { LoanCost } from "@/lib/optimizer";

const inr = (amount: string) => ({ amount, currency: "INR" });
const range = (n: string) => ({ expected: inr(n), low: inr(n), high: inr(n) });

describe("Budgets", () => {
  const row = { id: "b1", category_id: "c", plan: "14000.00", actual: "16000.00", remaining: "-2000.00", carry_in: "0.00", over: true, percent: "114", warn_percent: 80, over_percent: 100 };
  it("says how far over and links to the transactions", () => {
    render(<BudgetCard label="Groceries" row={row} />);
    const card = screen.getByRole("region", { name: "Groceries" });
    expect(within(card).getByText(/Over by/)).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: /See transactions/ })).toHaveAttribute("href", "/budgets/b1");
    expect(within(card).getByRole("progressbar")).toHaveAttribute("aria-valuenow", "100");
  });
});

describe("Goals", () => {
  const goal = {
    id: "g1", name: "Emergency fund", type: "emergency_fund", scope: "household", shared: false, status: "active",
    target_kind: "fixed", priority: 1, achieved_on: null, closed_on: null, version: 1, visible_progress: true,
    effective_target: inr("600000.00"), target_date: "2027-12-31",
    progress_summary: { counted: inr("315000.00"), percent: "52.5", fact_status: "Verified", source_count: 1, has_unknown_sources: false, over_earmarked: false, no_money_linked: false },
  } as unknown as Goal;
  it("shows a card per goal with its percent and the two header actions", () => {
    render(<GoalsBody goals={[goal]} overview={null} />);
    expect(screen.getByRole("link", { name: "New goal" })).toHaveAttribute("href", "/goals/new");
    expect(screen.getByRole("link", { name: "Growth assumptions" })).toBeInTheDocument();
    expect(screen.getByText(/53% saved/)).toBeInTheDocument();
  });
  it("says what a goal is when there are none", () => {
    render(<GoalsBody goals={[]} overview={null} />);
    expect(screen.getByText("No goals yet")).toBeInTheDocument();
  });
});

describe("Forecast bodies", () => {
  it("lists expected items with the prototype's columns", () => {
    render(
      <ItemsBody
        accounts={[]}
        items={[{ date: "2027-01-05", account_id: "a", direction: "out", name: "Home loan EMI", amount: range("32500.00"), exactness: "exact", status: "x", source_kind: "loan_schedule", source_ref: "r", commitment_class: "c" }]}
      />,
    );
    for (const h of ["Date", "What", "Amount", "Source"]) expect(screen.getByRole("columnheader", { name: h })).toBeInTheDocument();
    expect(screen.getByText("Out: Home loan EMI")).toBeInTheDocument();
    expect(screen.getByText("loan schedule")).toBeInTheDocument();
  });
  it("says when no shortfall is projected", () => {
    render(<FlagsBody flags={[]} accounts={[]} names={new Map()} />);
    expect(screen.getByText("No shortfalls are projected.")).toBeInTheDocument();
  });
  it("says when there are no scenarios", () => {
    render(<ScenariosBody scenarios={[]} />);
    expect(screen.getByText("No scenarios yet.")).toBeInTheDocument();
  });
  it("explains thin history instead of figures", () => {
    render(<AccuracyBody summary={{ label: "x", comparisons: 3, enough_history: false, message: "Not enough history yet" }} records={[]} />);
    expect(screen.getByText(/3 so far/)).toBeInTheDocument();
  });
});

describe("Tax bodies", () => {
  it("lists each deduction with its state in words", () => {
    render(
      <DeductionsBody
        sections={[{ section: "80C", name: "Section 80C", regimes: ["old"], limit: inr("150000.00"), claimed: inr("150000.00"), allowed: inr("150000.00"), excess: inr("0.00"), room: inr("0.00"), items: [{ source_ref: { module: "m", kind: "k", id: "1" }, label: "EPF and PPF", amount: inr("150000.00"), state: "needs_confirmation" }] }]}
      />,
    );
    expect(screen.getByText("EPF and PPF")).toBeInTheDocument();
    expect(screen.getAllByText("Please confirm").length).toBeGreaterThan(0);
  });
  it("marks an AIS line that differs", () => {
    render(
      <AisBody items={[{ id: "1", category: "interest", source_name: "Bank interest", reported_amount: inr("8210.00"), platform_amount: inr("7940.00"), match_status: "differs", suggestion: null, explained: false, note: null }]} />,
    );
    expect(screen.getByRole("cell", { name: "Check" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add the AIS file" })).toHaveAttribute("href", "/documents");
  });
  it("shows no pack contents until there is an estimate", () => {
    render(<PackBody person="p" year={2026} estimate={null} />);
    expect(screen.getByText(/once the tax rules for this year are approved/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Make the pack" })).toBeInTheDocument();
  });
  it("says when no rules are published", () => {
    render(<RulesBody versions={[]} drafts={[]} owner />);
    expect(screen.getAllByText("No rules have been published yet.").length).toBeGreaterThan(0);
  });
});

describe("Prepayment", () => {
  const cost = (id: string, label: string, eff: string | null) => ({ loan_id: id, label, nominal_rate: "0.09", effective_rate: eff }) as unknown as LoanCost;
  it("ranks loans by cost after tax, highest first", () => {
    const order = rankLoans([cost("a", "Home loan", "0.069"), cost("b", "Car loan", "0.094"), cost("c", "Card", null)]);
    expect(order.get("b")).toBe("First");
    expect(order.get("a")).toBe("Second");
    expect(order.has("c")).toBe(false);
  });
  it("says Unknown when a part of the safe amount is missing", () => {
    const capacity = { unknown_parts: ["dues_30d"], capacity: inr("0.00"), emergency_target: inr("0.00") } as never;
    render(<OptimizerBody capacity={capacity} costs={{ loan_costs: [], assumptions: [], disclaimer: "", notes: [] } as never} />);
    expect(screen.getByRole("region", { name: "Safe to prepay" })).toHaveTextContent("Unknown");
    expect(screen.getByText(/Truestead does not move money/)).toBeInTheDocument();
  });
});
