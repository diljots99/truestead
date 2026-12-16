import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Decimal from "decimal.js";
import { afterEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh: vi.fn() }) }));

import { CreditHistoryScreen } from "@/components/wealth/CreditScreens";
import { AllocationScreen } from "@/components/wealth/InvestmentsScreens";
import { InsightsReport } from "@/components/insights/InsightsReport";
import { WhatIf } from "@/components/insights/WhatIf";
import { DashboardControls } from "@/components/networth/DashboardControls";
import { categoryLines, share } from "@/components/reports/categoryMath";
import { CategoryScreen, monthChoices } from "@/components/records/CategoryScreen";
import { FullPictureScreen } from "@/components/reports/FullPictureScreen";
import { HistoryScreen } from "@/components/reports/HistoryScreen";
import { findings, payees, payments, percentChange, stacked, unusual, type MonthSpend, type Payment } from "@/lib/insights";
import type { Dashboard, Explanation } from "@/lib/networth";
import { chartFrom, monthsIn, periodFor } from "@/lib/reportPeriods";
import type { TransactionRow } from "@/lib/transactions";

const money = (amount: string) => ({ amount, currency: "INR" });
const d = (n: number | string) => new Decimal(n);
const row = (category_id: string, name: string, kind: string, amount: string) => ({ category_id, name, kind, total: money(amount) });
const TODAY = "2026-12-14";

const pay = (id: string, amount: number, category = "Shopping", description = "Shop"): Payment => ({
  id,
  date: "2026-12-01",
  description,
  category,
  amount: d(amount),
});
const month = (label: string, spent: number, earned: number, byCategory: Record<string, number> = {}): MonthSpend => ({
  label,
  spent: d(spent),
  earned: d(earned),
  byCategory: Object.fromEntries(Object.entries(byCategory).map(([k, v]) => [k, d(v)])),
});

const sheet = {
  assets_total: money("900000.00"),
  liabilities_total: money("100000.00"),
  net_worth: money("800000.00"),
  complete: false,
  asset_lines: [{ key: "bank", label: "Bank accounts", amount: money("900000.00"), item_count: 2 }],
  liability_lines: [{ key: "loan", label: "Loans", amount: money("100000.00"), item_count: 1 }],
  unknown_items: [{ label: "Car" }],
};
const liquidity = (after: string, dues: { due_date: string; amount: { amount: string; currency: string } | null }[] = []) =>
  ({
    immediately_available: money("60000.00"),
    dues_total: money("5000.00"),
    available_after_dues: money(after),
    dues_window_days: 30,
    dues,
  }) as unknown as Dashboard["liquidity"];
const data = { as_of: TODAY, balance_sheet: sheet } as unknown as Dashboard;

afterEach(() => push.mockClear());

describe("report periods", () => {
  it("works out each period and the one before it", () => {
    expect(periodFor(TODAY, "month")).toMatchObject({ from: "2026-12-01", to: TODAY, previous: { from: "2026-11-01", to: "2026-11-30" } });
    expect(periodFor(TODAY, "last")).toMatchObject({ from: "2026-11-01", to: "2026-11-30", previous: { from: "2026-10-01", to: "2026-10-31" } });
    expect(periodFor(TODAY, undefined)).toMatchObject({ key: "fy", from: "2026-04-01", previous: { from: "2025-04-01", to: "2025-12-14" } });
    expect(periodFor("2027-02-10", "nonsense")).toMatchObject({ from: "2026-04-01" });
    expect(periodFor(TODAY, "all")).toMatchObject({ from: "2017-01-01", previous: null });
    expect(periodFor(TODAY, "custom", "2026-12-01", "2027-01-01")).toMatchObject({ from: "2026-12-01", to: TODAY, previous: { from: "2026-11-17", to: "2026-11-30" } });
    expect(periodFor(TODAY, "custom", "bad", TODAY).key).toBe("fy");
  });

  it("lists months and charts at least six of them", () => {
    expect(monthsIn("2026-11-15", "2027-01-02")).toEqual(["2026-11", "2026-12", "2027-01"]);
    expect(chartFrom({ from: "2026-12-01", to: TODAY })).toBe("2026-07-01");
    expect(chartFrom({ from: "2025-04-01", to: TODAY })).toBe("2025-04-01");
  });
});

describe("category maths", () => {
  it("keeps one kind, biggest first, beside the previous period", () => {
    const rows = [row("1", "Food", "expense", "100.00"), row("2", "Rent", "expense", "300.00"), row("3", "Pay", "income", "900.00"), row("4", "Nil", "expense", "0.00")];
    const lines = categoryLines(rows, "expense", [row("1", "Food", "expense", "50.00")]);
    expect(lines.map((l) => [l.name, l.previous!.toNumber()])).toEqual([["Rent", 0], ["Food", 50]]);
    expect(categoryLines(rows, "income", null)[0].previous).toBeNull();
    expect(share(d(1), d(0))).toBe(0);
  });
});

describe("insights working out", () => {
  it("takes only money paid out, and groups payees", () => {
    const rows = [
      { id: "a", date: TODAY, description: "Shop", category: "Food", direction: "out", draft: false, amount: money("10.00") },
      { id: "b", date: null, description: "Shop", category: "Food", direction: "out", draft: false, amount: money("5.00") },
      { id: "c", date: TODAY, description: "Pay", category: "Salary", direction: "in", draft: false, amount: money("99.00") },
      { id: "e", date: TODAY, description: "Draft", category: "Food", direction: "out", draft: true, amount: money("1.00") },
    ] as unknown as TransactionRow[];
    const list = payments(rows);
    expect(list.map((p) => p.id)).toEqual(["a", "b"]);
    expect(payees(list)).toEqual([{ name: "Shop", amount: d(15), count: 2 }]);
  });

  it("finds a payment far above the usual one", () => {
    const list = [pay("1", 1000), pay("2", 1000), pay("3", 1200), pay("4", 9000), pay("5", 500, "Once")];
    expect(unusual(list).map((p) => p.id)).toEqual(["4"]);
    expect(unusual([pay("1", 1), pay("2", 2), pay("3", 3)])).toEqual([]);
  });

  it("stacks four categories and everything else", () => {
    const lines = ["A", "B", "C", "D", "E"].map((name) => ({ id: name, name, amount: d(1), previous: null }));
    const series = stacked(lines, [month("Dec 26", 6, 0, { A: 1, B: 1, C: 1, D: 1, E: 2 })]);
    expect(series.map((s) => s.name)).toEqual(["A", "B", "C", "D", "Everything else"]);
    expect(series[4].values[0].toNumber()).toBe(2);
    expect(stacked(lines.slice(0, 1), [month("Dec 26", 1, 0, { A: 1 })])).toHaveLength(1);
    expect(stacked(lines.slice(0, 1), [month("Dec 26", 0, 0)])[0].values[0].toNumber()).toBe(0);
  });

  it("says what changed and what to look at", () => {
    const text = findings({
      spending: [
        { id: "u", name: "Travel", amount: d(8000), previous: d(2000) },
        { id: "v", name: "Food", amount: d(1000), previous: d(4000) },
      ],
      earned: d(5000),
      months: [month("Nov 26", 100, 0), month("Dec 26", 100, 0), month("Jan 27", 100, 0), month("Feb 27", 100, 0), month("Mar 27", 100, 0)],
      cash: d(9000),
      average: d(9000),
      large: [{ ...pay("9", 9000), usual: d(100) }],
      uncategorised: true,
      overdue: d(10),
      from: "2026-12-01",
      to: TODAY,
    }).map((f) => f.text);
    expect(text.join(" | ")).toMatch(/Travel is up 300%.*Food is down 75%.*Travel is 89%.*spent more than you earned.*5 of 5 months.*and more.*much larger.*no category.*1.0 months.*overdue/);
    const calm = findings({ spending: [], earned: d(100), months: [], cash: d(700), average: d(100), large: [], uncategorised: false, overdue: d(0), from: "a", to: "b" });
    expect(calm.map((f) => f.level)).toEqual(["ok", "ok"]);
    const middling = findings({
      spending: [{ id: "a", name: "A", amount: d(85), previous: null }],
      earned: d(100),
      months: [],
      cash: d(400),
      average: d(100),
      large: [],
      uncategorised: false,
      overdue: d(0),
      from: "a",
      to: "b",
    });
    expect(middling.map((f) => f.level)).toEqual(["info", "info", "info"]);
    const thin = findings({ spending: [{ id: "a", name: "A", amount: d(95), previous: null }], earned: d(100), months: [], cash: null, average: d(1), large: [], uncategorised: false, overdue: d(0), from: "a", to: "b" });
    expect(thin.some((f) => f.text.includes("20% or more"))).toBe(true);
    expect(percentChange(d(1), d(0))).toBe("New");
  });
});

describe("InsightsReport", () => {
  it("shows tiles, findings, bars, tables and what is committed", () => {
    const spending = Array.from({ length: 12 }, (_, i) => ({ id: `c${i}`, name: i === 0 ? "Utilities" : `Cat ${i}`, amount: d(1000 - i), previous: i === 1 ? null : d(500) }));
    render(
      <InsightsReport
        period={periodFor(TODAY, "custom", "2026-11-01", TODAY)}
        today={TODAY}
        income={[{ id: "s", name: "Salary", amount: d(50000), previous: null }]}
        spending={spending}
        months={[month("Nov 26", 6000, 30000, { Utilities: 1000 }), month("Dec 26", 5922, 20000)]}
        rows={[pay("1", 100)]}
        cut
        liquidity={liquidity("55000.00", [{ due_date: "2026-12-01", amount: money("10.00") }, { due_date: "2026-12-30", amount: null }])}
      >
        <p>Found already</p>
      </InsightsReport>,
    );
    expect(screen.getByRole("img", { name: /Spending by category for each month/ })).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Every category, biggest first" })).toHaveTextContent("Utilities (fixed)");
    expect(screen.getByText(/2 smaller categories/)).toBeInTheDocument();
    expect(screen.getByText(/more transactions than this page reads/)).toBeInTheDocument();
    expect(screen.getByText("Comfortable")).toBeInTheDocument();
    expect(screen.getByText(/of bills are overdue/)).toBeInTheDocument();
    expect(screen.getByText("Found already")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /See them ?in Utilities/ })).toHaveAttribute("href", `/transactions?category=c0&from=2026-11-01&to=${TODAY}`);
  });

  it("says when there is nothing to show", () => {
    render(<InsightsReport period={periodFor(TODAY, "all")} today={TODAY} income={[]} spending={[]} months={[]} rows={[]} cut={false} liquidity={null} />);
    expect(screen.getByText("Nothing stands out in this period.")).toBeInTheDocument();
    expect(screen.getByText("No income recorded in this period.")).toBeInTheDocument();
    expect(screen.getByText("Cash and dues could not be read.")).toBeInTheDocument();
    expect(screen.getByText("No spending to plan with.")).toBeInTheDocument();
  });

  it.each([
    ["-10.00", "Short"],
    ["10.00", "Tight"],
  ])("labels %s left after dues as %s", (after, label) => {
    render(
      <InsightsReport
        period={periodFor(TODAY, "month")}
        today={TODAY}
        income={[]}
        spending={[{ id: "a", name: "A", amount: d(100), previous: d(100) }]}
        months={[month("Dec 26", 100, 0, { A: 100 })]}
        rows={[]}
        cut={false}
        liquidity={liquidity(after)}
      />,
    );
    expect(screen.getByText(label)).toBeInTheDocument();
  });
});

describe("WhatIf", () => {
  it("shows what spending less on one category would keep", async () => {
    render(<WhatIf categories={[{ name: "Food", monthly: "1000.00" }, { name: "Fun", monthly: "500.00" }]} average="1500.00" income="3000.00" cash="6000.00" />);
    expect(screen.getByRole("status")).toHaveTextContent("Spending 10% less on Food keeps ₹100.00");
    expect(screen.getByRole("status")).toHaveTextContent("keep 53% of income instead of 50%");
    await userEvent.selectOptions(screen.getByLabelText("Category"), "Fun");
    await userEvent.clear(screen.getByLabelText(/Spend this much less/));
    await userEvent.type(screen.getByLabelText(/Spend this much less/), "400");
    expect(screen.getByRole("status")).toHaveTextContent("Spending 100% less on Fun");
  });

  it("leaves out what it cannot work out", () => {
    render(<WhatIf categories={[{ name: "Food", monthly: "0.00" }]} average="0.00" income="0.00" cash={null} />);
    expect(screen.getByRole("status")).not.toHaveTextContent("of income");
  });
});

describe("FullPictureScreen", () => {
  const props = {
    data,
    today: TODAY,
    controls: <p>controls</p>,
    history: null,
    flow: null,
  };
  const explanation = { period_start: "2026-03-31", change: money("5000.00"), opening_net_worth: money("795000.00") } as Explanation;

  it("shows the report with categories, properties, checks and print", async () => {
    const print = vi.fn();
    vi.stubGlobal("print", print);
    render(
      <FullPictureScreen
        {...props}
        period={periodFor(TODAY, "custom", "2026-04-01", TODAY)}
        explanation={explanation}
        categories={[row("1", "Food", "expense", "100.00"), row("u", "Uncategorised", "expense", "50.00"), row("s", "Salary", "income", "900.00")]}
        previous={[row("1", "Food", "expense", "100.00")]}
        properties={[
          { id: "p1", name: "Green House", pnl: { rental_income: "2000.00", expenses: { repairs: "100.00" }, loan_interest: "0.00", after_interest: "1900.00" } },
          { id: "p2", name: "Shop", pnl: null },
        ]}
      />,
    );
    expect(screen.getByRole("table", { name: "Expenses, custom dates" })).toHaveTextContent("No change");
    expect(screen.getByRole("table", { name: "Each property in this period" })).toHaveTextContent("₹1,900.00");
    expect(screen.getByRole("region", { name: "Net worth change" })).toBeInTheDocument();
    expect(screen.getByText(/No current value, so not counted: Car/)).toBeInTheDocument();
    expect(screen.getByText(/have no category/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Print or save as PDF" }));
    expect(print).toHaveBeenCalled();
    vi.unstubAllGlobals();
  });

  it("is honest when categories and properties cannot be read", () => {
    render(<FullPictureScreen {...props} period={periodFor(TODAY, "all")} explanation={null} categories={null} previous={null} properties={null} />);
    expect(screen.getByText(/Only the household owner can see it/)).toBeInTheDocument();
    expect(screen.getByText("The properties could not be read.")).toBeInTheDocument();
  });

  it("copes with empty lists and a complete sheet", () => {
    const complete = { ...data, balance_sheet: { ...sheet, complete: true, unknown_items: [] } } as unknown as Dashboard;
    render(<FullPictureScreen {...props} data={complete} period={periodFor(TODAY, "month")} explanation={null} categories={[]} previous={null} properties={[]} />);
    expect(screen.getByText("Nothing left out")).toBeInTheDocument();
    expect(screen.getByText("No property to report.")).toBeInTheDocument();
  });
});

describe("history and controls", () => {
  it("shows the date range and both charts", () => {
    render(
      <HistoryScreen
        controls={null}
        history={null}
        flow={null}
        from="2026-01-01"
        to={TODAY}
        today={TODAY}
        chosen={{ scope: "household", basis: "legal", as_of: "" }}
        explanation={null}
      />,
    );
    expect(screen.getByLabelText("From")).toHaveValue("2026-01-01");
    expect(screen.getByRole("region", { name: "Money in and money out" })).toBeInTheDocument();
  });

  it("keeps the report's period when the scope changes", async () => {
    render(<DashboardControls path="/full-picture" scope="household" basis="legal" asOf="" people={[]} canChooseScope={false} keep={{ period: "last" }} />);
    await userEvent.selectOptions(screen.getByLabelText("Counted by"), "responsibility");
    expect(push).toHaveBeenCalledWith("/full-picture?basis=responsibility&period=last");
  });
});

describe("charts on the report screens", () => {
  it("links a category to its transactions", () => {
    render(<CategoryScreen rows={[row("g", "Groceries", "expense", "100.00")]} month="2026-12" months={monthChoices(TODAY)} />);
    const table = screen.getByRole("table", { name: "Spending by category" });
    expect(within(table).getByRole("link", { name: "Groceries" })).toHaveAttribute("href", "/transactions?category=g&from=2026-12-01&to=2026-12-31");
  });

  it("shows the allocation bars in the new design", () => {
    const allocation = { total: money("100.00"), classes: [{ asset_class: "equity", value: money("100.00"), percent: "100.00" }], unvalued: [], target: {}, drift: [] };
    render(<AllocationScreen allocation={allocation as never} editor={null} />);
    expect(screen.getByText("Where your money is")).toBeInTheDocument();
  });

  it("shows a score chart for each bureau", () => {
    const series = [{ member_id: "m", bureau: "cibil", scale_min: 300, scale_max: 900, refresh_overdue: false, latest_report_age_days: 1, points: [] }];
    render(<CreditHistoryScreen series={series} />);
    expect(screen.getByRole("region", { name: /score history/ })).toBeInTheDocument();
  });
});

describe("edges", () => {
  it("takes the middle of an odd number of payments, and names every overspent month up to four", () => {
    const list = [pay("1", 1000), pay("2", 1000), pay("3", 1000), pay("4", 1000), pay("5", 9000)];
    expect(unusual(list)[0].usual.toNumber()).toBe(1000);
    const out = findings({ spending: [], earned: d(0), months: [month("Nov 26", 5, 0), month("Dec 26", 0, 0)], cash: null, average: d(0), large: [], uncategorised: false, overdue: d(0), from: "a", to: "b" });
    expect(out[0].text).toBe("In 1 of 2 months you spent more than came in: Nov 26.");
    expect(monthsIn("2026-12-01", "2026-12-02")).toEqual(["2026-12"]);
    expect(periodFor(TODAY, "custom", "2026-12-10", "2026-12-01").key).toBe("fy");
  });

  it("shows categories with nothing to compare, an explanation and an undated payment", () => {
    const { unmount } = render(
      <FullPictureScreen data={data} today={TODAY} controls={null} history={null} flow={null} period={periodFor(TODAY, "all")} explanation={null} categories={[row("1", "Food", "expense", "100.00")]} previous={null} properties={[]} />,
    );
    expect(screen.getByRole("table", { name: "Expenses, everything recorded" })).not.toHaveTextContent("Previous period");
    unmount();
    const explanation = { period_start: "2026-01-01", period_end: TODAY, opening_net_worth: money("1.00"), closing_net_worth: money("2.00"), change: money("1.00"), net_savings: money("1.00"), investment_value_change: money("0.00"), other_changes: [], investment_flows_known: true, check: money("0.00") } as Explanation;
    const second = render(<HistoryScreen controls={null} history={null} flow={null} from="2026-01-01" to={TODAY} today={TODAY} chosen={{ scope: "", basis: "", as_of: "" }} explanation={explanation} />);
    expect(screen.getByRole("region", { name: "Why it changed" })).toBeInTheDocument();
    second.unmount();
    render(<InsightsReport period={periodFor(TODAY, "month")} today={TODAY} income={[]} spending={[]} months={[]} rows={[{ ...pay("1", 1), date: "" }]} cut={false} liquidity={null} />);
    expect(screen.getByText("Not dated")).toBeInTheDocument();
  });

  it("falls back to the first category when the chosen one has gone", () => {
    const { rerender } = render(<WhatIf categories={[{ name: "Food", monthly: "1.00" }]} average="1.00" income="0.00" cash={null} />);
    rerender(<WhatIf categories={[{ name: "Fun", monthly: "1.00" }]} average="1.00" income="0.00" cash={null} />);
    expect(screen.getByRole("status")).toHaveTextContent("less on Fun");
  });
});
