import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
const refresh = vi.fn();
const f05 = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh }) }));
vi.mock("@/lib/f05", async (original) => ({
  ...(await original<typeof import("@/lib/f05")>()),
  f05: (...args: unknown[]) => f05(...args),
}));

import { type BudgetRow, BudgetMeter } from "@/components/budgets/BudgetMeter";
import { BudgetTransactions } from "@/components/budgets/BudgetTransactions";
import { BudgetsOverview, type OverviewData } from "@/components/budgets/BudgetsOverview";
import { NewPeriodDialog } from "@/components/budgets/NewPeriodDialog";
import { PeriodSummaryCard, type PeriodSummary } from "@/components/budgets/PeriodSummaryCard";
import { RolloverSettings } from "@/components/budgets/RolloverSettings";

const ok = (data: unknown) => Promise.resolve({ ok: true, data });
const bad = (message: string) => Promise.resolve({ ok: false, message });
const CATS = [
  { category_id: "c1", name: "Groceries" },
  { category_id: "c2", name: "Dining out" },
];

function row(over: Partial<BudgetRow> = {}): BudgetRow {
  return {
    id: "b1",
    category_id: "c1",
    plan: "1000.00",
    actual: "400.00",
    remaining: "600.00",
    carry_in: "0.00",
    over: false,
    percent: "40.0",
    warn_percent: 80,
    over_percent: 100,
    ...over,
  };
}

beforeEach(() => {
  f05.mockReset();
  push.mockReset();
  refresh.mockReset();
});

describe("BudgetMeter states", () => {
  it("default: plan, actual, remaining and a word", () => {
    render(<BudgetMeter label="Groceries" row={row()} />);
    expect(screen.getByText("On track")).toBeInTheDocument();
    expect(screen.getByText("Plan")).toBeInTheDocument();
    expect(screen.getByText("Actual")).toBeInTheDocument();
    expect(screen.getByText("600.00 left")).toBeInTheDocument();
    const meter = screen.getByRole("meter");
    expect(meter).toHaveAttribute("aria-valuenow", "40");
    expect(meter).toHaveAttribute("aria-label", expect.stringContaining("plan 1000.00, actual 400.00, 600.00 left"));
    expect(screen.getByRole("link")).toHaveAttribute("href", "/budgets/b1");
  });

  it("near the limit says so in words", () => {
    render(<BudgetMeter label="Groceries" row={row({ percent: "85.0" })} />);
    expect(screen.getByText("Close to the limit")).toBeInTheDocument();
  });

  it("over budget: icon word, over-by text and a full bar", () => {
    render(<BudgetMeter label="Groceries" row={row({ over: true, percent: "130.0", remaining: "-300.00" })} />);
    expect(screen.getByText("Over")).toBeInTheDocument();
    expect(screen.getByText("Over by 300.00")).toBeInTheDocument();
    expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "100");
  });

  it("a budget of zero has no percentage and an empty bar", () => {
    render(<BudgetMeter label="Groceries" row={row({ percent: null, plan: "0.00", remaining: "0.00" })} />);
    expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "0");
  });

  it("empty: invites setting a budget", () => {
    render(<BudgetMeter label="Groceries" row={null} setHref="/budgets?new=1" />);
    expect(screen.getByText(/No budget set/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Set one" })).toHaveAttribute("href", "/budgets?new=1");
    render(<BudgetMeter label="Fuel" row={null} />);
    expect(screen.getAllByRole("link", { name: "Set one" })[1]).toHaveAttribute("href", "/budgets");
  });

  it("loading: a skeleton with a label", () => {
    render(<BudgetMeter label="Groceries" row={null} loading />);
    expect(screen.getByText("Loading the Groceries budget")).toBeInTheDocument();
  });

  it("error: says so and offers Retry when it can", async () => {
    const onRetry = vi.fn();
    const { rerender } = render(<BudgetMeter label="Groceries" row={null} error="Offline." onRetry={onRetry} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn't load this budget. Offline.");
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalled();
    rerender(<BudgetMeter label="Groceries" row={null} error="Offline." />);
    expect(screen.queryByRole("button", { name: "Retry" })).toBeNull();
  });
});

describe("BudgetsOverview", () => {
  const DATA: OverviewData = {
    period_start: "2026-11-01",
    period_end: "2026-11-30",
    budgets: [row()],
    unbudgeted: [{ category_id: "c2", name: "Dining out", actual: "250.00" }],
    uncategorised: "75.00",
  };

  it("shows meters, unbudgeted spending and the uncategorised amount", () => {
    render(<BudgetsOverview data={DATA} categories={CATS} scope="household" />);
    expect(screen.getByRole("link", { name: /Groceries/ })).toBeInTheDocument();
    expect(screen.getByText("Spending with no budget")).toBeInTheDocument();
    expect(screen.getByText(/is not in any budget until you categorise it/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Household" })).toHaveAttribute("aria-pressed", "true");
  });

  it("an unknown category reads generically; nothing unbudgeted or uncategorised hides those sections", () => {
    render(
      <BudgetsOverview
        data={{ ...DATA, budgets: [row({ category_id: "zz" })], unbudgeted: [], uncategorised: null }}
        categories={CATS}
        scope="personal"
      />,
    );
    expect(screen.getByRole("link", { name: /Category/ })).toBeInTheDocument();
    expect(screen.queryByText("Spending with no budget")).toBeNull();
    expect(screen.queryByText(/Uncategorised:/)).toBeNull();
  });

  it("empty: explains how to start", () => {
    render(<BudgetsOverview data={{ ...DATA, budgets: [] }} categories={CATS} scope="household" />);
    expect(screen.getByText("No budgets for this month")).toBeInTheDocument();
  });

  it("the scope switch goes to the other view", async () => {
    render(<BudgetsOverview data={DATA} categories={CATS} scope="household" />);
    await userEvent.click(screen.getByRole("button", { name: "Mine" }));
    expect(push).toHaveBeenCalledWith("/budgets?scope=personal");
  });

  it("sets a budget, then refreshes", async () => {
    f05.mockReturnValueOnce(ok({}));
    render(<BudgetsOverview data={DATA} categories={CATS} scope="household" />);
    expect(screen.getByRole("button", { name: "Save budget" })).toBeDisabled();
    await userEvent.selectOptions(screen.getByLabelText("Category"), "c2");
    await userEvent.type(screen.getByLabelText("Plan for the month (₹)"), "5000");
    await userEvent.click(screen.getByRole("button", { name: "Save budget" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(f05.mock.calls[0][2]).toEqual({ category_id: "c2", amount: "5000", period_start: "2026-11-01", scope: "household" });
  });

  it("shows why a budget was not saved", async () => {
    f05.mockReturnValueOnce(bad("You already have a budget for that."));
    render(<BudgetsOverview data={DATA} categories={CATS} scope="household" />);
    await userEvent.selectOptions(screen.getByLabelText("Category"), "c1");
    await userEvent.type(screen.getByLabelText("Plan for the month (₹)"), "1");
    await userEvent.click(screen.getByRole("button", { name: "Save budget" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("You already have a budget for that.");
  });
});

describe("BudgetTransactions", () => {
  it("lists the lines behind a figure", () => {
    render(<BudgetTransactions rows={[{ entry_id: "e1", line_id: "l1", date: "2026-11-03", description: "Corner shop", amount: "450.00" }]} />);
    expect(screen.getByRole("link", { name: "Corner shop" })).toHaveAttribute("href", "/entries/e1");
  });
  it("empty", () => {
    render(<BudgetTransactions rows={[]} />);
    expect(screen.getByText(/No transactions in this budget/)).toBeInTheDocument();
  });
});

describe("NewPeriodDialog", () => {
  it("proposes labelled suggestions, lets you edit, and saves them together", async () => {
    const onSaved = vi.fn();
    f05.mockReturnValueOnce(
      ok({
        results: [
          { category_id: "c1", amount: "900.00", basis: "last month's budget" },
          { category_id: "c2", amount: "300.00", basis: "last month's budget" },
        ],
      }),
    );
    f05.mockReturnValueOnce(ok(null));
    render(<NewPeriodDialog periodStart="2026-12-01" categories={CATS} onSaved={onSaved} />);
    await userEvent.click(screen.getByRole("button", { name: "Copy from last month" }));
    expect((await screen.findAllByText("Suggested: last month's budget")).length).toBe(2);
    await userEvent.clear(screen.getByLabelText("Groceries"));
    await userEvent.type(screen.getByLabelText("Groceries"), "950.00");
    await userEvent.click(screen.getByRole("button", { name: "Save 2 budgets" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalledWith(2));
    expect(f05.mock.calls[1][2]).toEqual({
      budgets: [
        { category_id: "c1", amount: "950.00", period_start: "2026-12-01" },
        { category_id: "c2", amount: "300.00", period_start: "2026-12-01" },
      ],
    });
    expect(screen.queryByText(/Suggestions\./)).toBeNull();
  });

  it("offers the averages, and says when there is nothing to suggest", async () => {
    f05.mockReturnValue(ok({ results: [] }));
    render(<NewPeriodDialog periodStart="2026-12-01" categories={CATS} onSaved={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "3-month average" }));
    expect(await screen.findByText("Nothing to suggest from that month.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "6-month average" }));
    expect(f05.mock.calls[1][2]).toEqual({ method: "avg6", period_start: "2026-12-01" });
  });

  it("a category the page does not know reads generically; failures show why", async () => {
    f05.mockReturnValueOnce(bad("Couldn't work out suggestions. Try again."));
    render(<NewPeriodDialog periodStart="2026-12-01" categories={CATS} onSaved={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Copy from last month" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't work out suggestions");
    f05.mockReturnValueOnce(ok({ results: [{ category_id: "zz", amount: "1.00", basis: "b" }] }));
    f05.mockReturnValueOnce(bad("Nothing was saved. Check the amounts and try again."));
    await userEvent.click(screen.getByRole("button", { name: "Copy from last month" }));
    await userEvent.click(await screen.findByRole("button", { name: "Save 1 budgets" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing was saved");
    expect(screen.getByLabelText("Category")).toBeInTheDocument();
  });
});

describe("RolloverSettings", () => {
  it("empty, then saves a rule that applies from next month", async () => {
    f05.mockReturnValueOnce(ok({ id: "r1", effective_from_period: "2026-12-01" }));
    render(<RolloverSettings rules={[]} categories={CATS} canSetHousehold />);
    expect(screen.getByText("Nothing carries over yet.")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Category"), "c1");
    await userEvent.click(screen.getByRole("button", { name: "Save rollover" }));
    expect(await screen.findByText("Saved. It applies from 1 Dec 2026.")).toBeInTheDocument();
    expect(f05.mock.calls[0][2]).toEqual({ scope: "household", mode: "on", category_id: "c1" });
    expect(screen.getByText(/Groceries: carry over from 1 Dec 2026/)).toBeInTheDocument();
  });

  it("members can only set their own, and 'start fresh' reads that way", async () => {
    f05.mockReturnValueOnce(ok({ id: "r2", effective_from_period: "2026-12-01" }));
    render(
      <RolloverSettings
        rules={[{ id: "r0", scope: "household", category_id: null, mode: "off", effective_from_period: "2026-10-01" }]}
        categories={CATS}
        canSetHousehold={false}
      />,
    );
    expect(screen.getByText("Every category: start fresh from 1 Oct 2026")).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Household" })).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText("For"), "personal");
    await userEvent.selectOptions(screen.getByLabelText("Leftovers"), "off");
    await userEvent.click(screen.getByRole("button", { name: "Save rollover" }));
    await screen.findByText(/Saved/);
    expect(f05.mock.calls[0][2]).toEqual({ scope: "personal", mode: "off", category_id: null });
  });

  it("shows why a change failed", async () => {
    f05.mockReturnValueOnce(bad("Only the owner changes household rollover."));
    render(<RolloverSettings rules={[]} categories={CATS} canSetHousehold />);
    await userEvent.click(screen.getByRole("button", { name: "Save rollover" }));
    expect(await screen.findByText("Only the owner changes household rollover.")).toBeInTheDocument();
  });
});

describe("PeriodSummaryCard", () => {
  const SUMMARY: PeriodSummary = {
    period_start: "2026-10-01",
    ready: true,
    acknowledged: false,
    rows: [
      { budget_id: "b1", category_id: "c1", plan: "1000.00", actual: "1200.00", result: "over", difference: "200.00", carried_forward: "-200.00" },
      { budget_id: "b2", category_id: "zz", plan: "500.00", actual: "300.00", result: "under", difference: "200.00", carried_forward: null },
    ],
  };

  it("summarises each budget once and goes away when acknowledged", async () => {
    f05.mockReturnValueOnce(ok(null));
    render(<PeriodSummaryCard summary={SUMMARY} categories={CATS} />);
    expect(screen.getByText(/Groceries:/)).toHaveTextContent("over by");
    expect(screen.getByText(/Groceries:/)).toHaveTextContent("carried forward");
    expect(screen.getByText(/Category:/)).toHaveTextContent("under by");
    await userEvent.click(screen.getByRole("button", { name: "Got it" }));
    await waitFor(() => expect(screen.queryByText("How last month went")).toBeNull());
    expect(f05.mock.calls[0][2]).toEqual({ period_start: "2026-10-01" });
  });

  it("stays hidden when not ready, already acknowledged or empty", () => {
    for (const s of [{ ...SUMMARY, ready: false }, { ...SUMMARY, acknowledged: true }, { ...SUMMARY, rows: [] }]) {
      const { container } = render(<PeriodSummaryCard summary={s} categories={CATS} />);
      expect(container).toBeEmptyDOMElement();
    }
  });

  it("shows why acknowledging failed", async () => {
    f05.mockReturnValueOnce(bad("Couldn't save. Try again."));
    render(<PeriodSummaryCard summary={SUMMARY} categories={CATS} />);
    await userEvent.click(screen.getByRole("button", { name: "Got it" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't save");
  });
});
