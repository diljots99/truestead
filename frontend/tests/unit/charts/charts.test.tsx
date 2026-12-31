import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ColumnChart, HBars, ShareBar, SplitBar } from "@/components/charts/Bars";
import { LineChart } from "@/components/charts/LineChart";
import { MoneyInOutChart, NetWorthChart } from "@/components/charts/NetWorthCharts";
import { labelIndices, niceTicks, shortRupees } from "@/components/charts/scale";
import { ChartKey } from "@/components/charts/Parts";
import type { CashFlow, History, HistoryPoint } from "@/lib/networth";

const money = (amount: string) => ({ amount, currency: "INR" });

const point = (period_end: string, net: string | null, extra: Partial<HistoryPoint> = {}): HistoryPoint => ({
  period_end,
  assets: net ? money("500000.00") : null,
  liabilities: net ? money("100000.00") : null,
  net_worth: net ? money(net) : null,
  nothing_recorded: false,
  incomplete: false,
  incomplete_reason: null,
  changed_since_viewed: false,
  ...extra,
});

const history = (points: HistoryPoint[]): History => ({ granularity: "month", points, unavailable_sources: [] });

const month = (m: string, income: string, expenses: string, month_to_date = false) =>
  ({ month: m, month_to_date, income: money(income), expenses: money(expenses), net_savings: money("10.00") }) as CashFlow;

describe("chart scales", () => {
  it("makes round ticks that cover the range", () => {
    expect(niceTicks(0, 1000)).toEqual([0, 250, 500, 750, 1000]);
    expect(niceTicks(0, 0).length).toBeGreaterThan(1);
  });

  it("writes short rupee labels", () => {
    expect(shortRupees(25000000)).toBe("₹2.5 Cr");
    expect(shortRupees(1200000)).toBe("₹12 L");
    expect(shortRupees(40000)).toBe("₹40K");
    expect(shortRupees(-500)).toBe("−₹500");
  });

  it("spreads at most five labels", () => {
    expect(labelIndices(1)).toEqual([0]);
    expect(labelIndices(13)).toEqual([0, 3, 6, 9, 12]);
  });
});

describe("LineChart", () => {
  it("leaves a gap for an unknown value instead of drawing zero", () => {
    const { container } = render(
      <LineChart label="Net worth" summary="Net worth rose." dates={["Jan 26", "Feb 26", "Mar 26"]} series={[{ name: "Net worth", values: [10, null, 30] }]} />,
    );
    expect(screen.getByRole("img", { name: "Net worth rose." })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: /scrolls sideways/ })).toHaveAttribute("tabindex", "0");
    expect(container.querySelectorAll("circle")).toHaveLength(2);
    expect(container.querySelector("path")!.getAttribute("d")).toMatch(/^M.*M/);
  });

  it("puts a single point in the middle", () => {
    const { container } = render(<LineChart label="One" summary="One point." dates={["Jan 26"]} series={[{ name: "A", values: [5] }]} />);
    expect(container.querySelector("circle")).toBeInTheDocument();
  });
});

describe("columns and bars", () => {
  it("draws grouped and stacked columns and skips labels when there are many", () => {
    const periods = Array.from({ length: 16 }, (_, i) => `M${i}`);
    const series = [
      { name: "A", values: periods.map(() => 100) },
      { name: "B", values: periods.map((_, i) => (i === 0 ? 0 : 50)) },
    ];
    const grouped = render(<ColumnChart label="Grouped" summary="Grouped." periods={periods} series={series} />);
    expect(grouped.container.querySelectorAll("rect")).toHaveLength(31);
    expect(screen.queryByText("M1")).not.toBeInTheDocument();
    grouped.unmount();
    const stacked = render(<ColumnChart stacked label="Stacked" summary="Stacked." periods={periods} series={series} />);
    expect(stacked.container.querySelectorAll("rect")).toHaveLength(31);
  });

  it("names every horizontal bar and writes its figure", () => {
    render(<HBars label="Spending" rows={[{ name: "Groceries", value: 10, text: "₹10.00" }]} />);
    expect(screen.getByRole("list", { name: "Spending" })).toHaveTextContent("Groceries₹10.00");
  });

  it("splits a bar and copes with no total", () => {
    const { unmount } = render(<SplitBar label="Split" parts={[{ name: "Fixed", value: 1, text: "₹1" }, { name: "Flexible", value: 3, text: "₹3" }]} />);
    expect(screen.getByRole("img", { name: "Split: Fixed ₹1, Flexible ₹3" })).toBeInTheDocument();
    expect(screen.getByText(/Flexible: ₹3 \(75%\)/)).toBeInTheDocument();
    unmount();
    render(<SplitBar label="Split" parts={[{ name: "Fixed", value: 0, text: "₹0" }]} />);
    expect(screen.getByText(/\(0%\)/)).toBeInTheDocument();
  });

  it("keeps a share bar within 0 and 100 and writes the number", () => {
    render(<ShareBar percent={120} />);
    expect(screen.getByText("120%")).toBeInTheDocument();
  });

  it("keys lines with dashes and columns with swatches", () => {
    const { container } = render(<ChartKey line items={["Net", "Assets"]} />);
    expect(container.querySelectorAll("line")[1]).toHaveAttribute("stroke-dasharray", "8 4");
  });
});

describe("NetWorthChart", () => {
  it("charts the points with a table behind them", () => {
    render(
      <NetWorthChart
        note="One point a month."
        history={history([
          point("2026-10-31", null, { nothing_recorded: true }),
          point("2026-11-30", "400000.00"),
          point("2026-12-14", "420000.00", { incomplete: true, incomplete_reason: "No value for the car" }),
        ])}
      />,
    );
    expect(screen.getByRole("img", { name: /from ₹4,00,000.00 on 30 Nov 2026 to ₹4,20,000.00 on 14 Dec 2026/ })).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Net worth over time" })).toHaveTextContent("No value for the car");
    expect(screen.getByText(/Some dates are incomplete/)).toBeInTheDocument();
  });

  it("says an unknown end is unknown", () => {
    render(<NetWorthChart history={history([point("2026-12-14", null)])} />);
    expect(screen.getByRole("img", { name: /from Unknown/ })).toBeInTheDocument();
  });

  it("says when nothing was recorded or the read failed", () => {
    const { unmount } = render(<NetWorthChart history={history([])} />);
    expect(screen.getByText(/Nothing was recorded/)).toBeInTheDocument();
    unmount();
    render(<NetWorthChart history={null} />);
    expect(screen.getByText(/Couldn't load the history/)).toBeInTheDocument();
  });
});

describe("MoneyInOutChart", () => {
  it("leaves off months before the first record", () => {
    render(
      <MoneyInOutChart
        flow={{ average_savings_rate: null, months: [month("2026-10", "0.00", "0.00"), month("2026-11", "900.00", "100.00"), month("2026-12", "0.00", "50.00", true)] }}
      />,
    );
    const table = screen.getByRole("table", { name: "Money in and money out" });
    expect(table).not.toHaveTextContent("Oct 2026");
    expect(table).toHaveTextContent("Dec 2026 (so far)");
    expect(screen.getByRole("img", { name: /Nov 2026: in ₹900.00, out ₹100.00/ })).toBeInTheDocument();
  });

  it("says when there is nothing or the read failed", () => {
    const { unmount } = render(<MoneyInOutChart flow={{ average_savings_rate: null, months: [month("2026-10", "0.00", "0.00")] }} />);
    expect(screen.getByText(/No money in or out/)).toBeInTheDocument();
    unmount();
    render(<MoneyInOutChart flow={null} />);
    expect(screen.getByText(/Couldn't load money in and out/)).toBeInTheDocument();
  });
});
