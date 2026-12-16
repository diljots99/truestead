import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { BandEditor } from "@/components/health/BandEditor";
import { HistoryChart } from "@/components/health/HistoryChart";
import { SettingsForm } from "@/components/health/SettingsForm";
import { ComponentScreen } from "@/components/home/ComponentScreen";
import { HealthHistoryScreen } from "@/components/home/HealthHistoryScreen";
import { HealthScreen } from "@/components/home/HealthScreen";
import { HealthSettingsScreen } from "@/components/home/HealthSettingsScreen";
import { LiquidityScreen } from "@/components/home/LiquidityScreen";
import { NetWorthBreakdown } from "@/components/home/NetWorthBreakdown";
import { leadMonth, SavingsScreen } from "@/components/home/SavingsScreen";
import { DashboardControls } from "@/components/networth/DashboardControls";
import { NewHomeSummary } from "@/components/networth/NewHomeSummary";
import { HistoryScreen } from "@/components/reports/HistoryScreen";
import type { ComponentDetail, Settings } from "@/lib/health";
import { explanationRange } from "@/lib/networth";

import { component, explanation, history, item, score, settings } from "../health/fixtures";
import * as nw from "../networth/fixtures";

const refresh = vi.fn();
const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push }) }));
vi.mock("@/lib/api/client", () => ({ csrfToken: () => "token" }));

const fetchMock = vi.fn();
beforeEach(() => {
  refresh.mockClear();
  fetchMock.mockReset().mockResolvedValue({ ok: true });
  vi.stubGlobal("fetch", fetchMock);
});

const table = (name: string) => screen.getByRole("table", { name });
const region = (name: string) => screen.getByRole("region", { name });

describe("NewHomeSummary extras", () => {
  it("lists overdue rent, appliances and vehicles, and names the kinds behind each total", () => {
    render(
      <NewHomeSummary
        data={nw.dashboard({
          is_past: true,
          not_yet_tracked: ["card"],
          balance_sheet: nw.sheet({ asset_lines: [], liability_lines: [nw.line({ label: "Loans" })] }),
        })}
        waiting={{ uncategorised: null, transfers: null }}
        attention={{ rentOverdue: "5000.00", appliances: 1, vehicles: 2 }}
      />,
    );
    expect(screen.getByRole("link", { name: "See rent" })).toHaveAttribute("href", "/property/rent");
    expect(screen.getByText("1 appliance needs a service or cover renewal")).toBeInTheDocument();
    expect(screen.getByText("2 vehicles need insurance, a certificate or a service")).toBeInTheDocument();
    expect(screen.getByText(/How things stood on/)).toBeInTheDocument();
    expect(region("Net worth (equity)")).toHaveTextContent("Not tracked yet: Credit cards");
    expect(within(region("What you own (assets)")).getByText("Nothing recorded yet")).toBeInTheDocument();
    expect(within(region("What you owe (liabilities)")).getByText("Loans")).toBeInTheDocument();
    expect(within(region("What you owe (liabilities)")).getByRole("link")).toHaveAttribute("href", "/loans");
  });
});

describe("NewHomeSummary rows", () => {
  it("lists bills due and values that are missing", () => {
    const due = { id: "a", label: "Water", due_date: "2026-12-20", amount: nw.inr("10.00"), billed_card: false, link: null };
    render(
      <NewHomeSummary
        data={nw.dashboard({
          liquidity: nw.liquidity({ dues: [due], dues_total: nw.inr("10.00") }),
          balance_sheet: nw.sheet({
            complete: false,
            unknown_items: [{ item_id: "u", source: "accounts", label: "Gold", side: "asset", reason: { code: "no_valuation", message: "", fix_link: null } }],
          }),
        })}
        waiting={{ uncategorised: null, transfers: null }}
        attention={{ rentOverdue: null, appliances: null, vehicles: null }}
      />,
    );
    expect(screen.getByRole("link", { name: "Open bills" })).toHaveAttribute("href", "/upcoming");
    expect(screen.getByRole("link", { name: "Add values" })).toHaveAttribute("href", "/net-worth");
    expect(screen.getByText("Gold.")).toBeInTheDocument();
    expect(region("Net worth (equity)")).toHaveTextContent("Incomplete: 1 value unknown");
  });
});

describe("NewHomeSummary with nothing recorded", () => {
  it("says so, and passes on a missing payroll notice", () => {
    render(
      <NewHomeSummary
        data={nw.dashboard({
          balance_sheet: nw.sheet({ nothing_recorded: true }),
          cash_flow: nw.flow({ unknown_contribution_notice: "Payslips missing" }),
        })}
        waiting={{ uncategorised: null, transfers: null }}
        attention={{ rentOverdue: null, appliances: null, vehicles: null }}
      />,
    );
    expect(screen.getByText(/Nothing is recorded yet/)).toBeInTheDocument();
    expect(screen.getByText("Payslips missing")).toBeInTheDocument();
  });

  it("goes back to the plain address when nothing is chosen", () => {
    render(<DashboardControls path="/" scope="household" basis="legal" asOf="" people={[{ id: "p1", name: "Asha" }]} canChooseScope />);
    fireEvent.change(screen.getByLabelText("Whose money"), { target: { value: "p1" } });
    expect(push).toHaveBeenLastCalledWith("/?scope=p1&basis=legal");
    fireEvent.change(screen.getByLabelText("Counted by"), { target: { value: "" } });
    fireEvent.change(screen.getByLabelText("Whose money"), { target: { value: "household" } });
    expect(push).toHaveBeenLastCalledWith("/");
  });
});

describe("LiquidityScreen", () => {
  it("takes tenant deposits off what is available and lists what is due", () => {
    const base = nw.liquidity();
    render(
      <LiquidityScreen
        controls={null}
        deposits="100.00"
        liquidity={nw.liquidity({
          available_after_dues: nw.inr("1000.00"),
          dues: [{ id: "a", label: "Water", due_date: "2026-12-20", amount: nw.inr("10.00"), billed_card: false, link: "/occurrences/a" }],
          dues_unknown: [{ id: "b", label: "Gas", due_date: "2026-12-21", amount: null, billed_card: false, link: null }],
          unbilled_card_note: nw.inr("5.00"),
          tiers: { ...base.tiers, locked: { amount: nw.inr("1.00"), item_count: 1, unknown_count: 1 } },
        })}
      />,
    );
    expect(region("Available after dues")).toHaveTextContent("900.00");
    expect(within(region("Deposits owed back")).getByText("Held from tenants")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Water" })).toHaveAttribute("href", "/occurrences/a");
    expect(screen.getByText("Not counting 1 item with no value yet.")).toBeInTheDocument();
    expect(screen.getByText(/Card spending not billed yet/)).toBeInTheDocument();
    expect(screen.getByText("Amounts that are not known yet are not taken off.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "What is available" })).toHaveAttribute("aria-current", "page");
  });

  it("says when deposits or the figures can't be read", () => {
    const base = nw.liquidity();
    const tier = { amount: nw.inr("1.00"), item_count: 2, unknown_count: 1 };
    const { rerender } = render(
      <LiquidityScreen
        controls={null}
        deposits={null}
        liquidity={nw.liquidity({ dues: [], dues_unknown: [], unbilled_card_note: null, tiers: { ...base.tiers, locked: tier, immediately_available: tier } })}
      />,
    );
    expect(screen.getByText("Couldn't read the property records")).toBeInTheDocument();
    rerender(<LiquidityScreen controls={null} deposits={null} liquidity={nw.liquidity({ tiers: { immediately_available: { ...tier, unknown_count: 0 }, accessible_with_notice: { ...tier, unknown_count: 0 }, locked: { ...tier, unknown_count: 0 } } })} />);
    expect(screen.queryByText(/Not counting/)).toBeNull();
    rerender(<LiquidityScreen controls={null} deposits={null} liquidity={nw.liquidity({ dues: [], dues_unknown: [], unbilled_card_note: null, tiers: { ...base.tiers, locked: tier, immediately_available: tier } })} />);
    expect(screen.getByText("Estimate, before tenant deposits")).toBeInTheDocument();
    expect(screen.getByText("Not counting 2 items with no value yet.")).toBeInTheDocument();
    expect(screen.getByText("Nothing is recorded as due in this time.")).toBeInTheDocument();
    rerender(<LiquidityScreen controls={null} deposits={null} liquidity={null} />);
    expect(screen.getByText("Couldn't load what is available")).toBeInTheDocument();
  });
});

describe("SavingsScreen", () => {
  const full = nw.flow({ month: "2026-11", month_to_date: false, savings_rate: "0.25", unknown_contribution_notice: null });
  const current = nw.flow({ month: "2026-12", month_to_date: true, savings_rate: null });

  it("leads with the latest full month, else the month so far, else nothing", () => {
    expect(leadMonth({ months: [full, current], average_savings_rate: null })?.month).toBe("2026-11");
    expect(leadMonth({ months: [current], average_savings_rate: null })?.month).toBe("2026-12");
    expect(leadMonth({ months: [], average_savings_rate: null })).toBeNull();
  });

  it("shows where it went and each month", () => {
    render(
      <SavingsScreen
        controls={null}
        series={{
          months: [
            {
              ...full,
              triage_link: "/categorisation",
              where_it_went: {
                net_invested: nw.inr("1.00"),
                loan_principal_repaid: null,
                change_in_cash: nw.inr("2.00"),
                difference: nw.inr("0.00"),
                difference_causes: [{ cause: "not_explained", amount: nw.inr("0.00") }],
              },
            },
            current,
          ],
          average_savings_rate: "0.2",
        }}
        categories={[{ category_id: "g", name: "Groceries", kind: "expense", total: nw.inr("120.00") }]}
      />,
    );
    expect(within(region("Savings rate")).getByText("25%")).toBeInTheDocument();
    expect(screen.getByText("Average over full months: 20%")).toBeInTheDocument();
    expect(within(table("Spending by category, Nov 2026")).getByText("Groceries")).toBeInTheDocument();
    expect(table("What happened to the money you saved, Nov 2026")).toBeInTheDocument();
    expect(within(table("Month by month")).getByText("Dec 2026 (so far)")).toBeInTheDocument();
    expect(within(table("Month by month")).getByText("Unknown")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Categorise what is left to do" })).toHaveAttribute("href", "/review");
  });

  it("says unknown, and says what failed", () => {
    const { rerender } = render(
      <SavingsScreen controls={null} categories={null} series={{ months: [{ ...current, unknown_contribution_notice: null, triage_link: null, where_it_went: null }], average_savings_rate: null }} />,
    );
    expect(screen.getByText("No income is recorded for this month")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Saved so far in Dec 2026" })).toBeInTheDocument();
    expect(screen.getByText("Couldn't load where it went")).toBeInTheDocument();
    rerender(<SavingsScreen controls={null} categories={[]} series={{ months: [{ ...current, unknown_contribution_notice: "Payslips missing" }], average_savings_rate: null }} />);
    expect(screen.getByText("Payslips missing")).toBeInTheDocument();
    expect(screen.getByText("No spending recorded in this month.")).toBeInTheDocument();
    rerender(<SavingsScreen controls={null} categories={[]} series={{ months: [], average_savings_rate: null }} />);
    expect(screen.getByText("No months recorded yet.")).toBeInTheDocument();
    rerender(<SavingsScreen controls={null} categories={null} series={null} />);
    expect(screen.getByText("Couldn't load what you saved")).toBeInTheDocument();
  });
});

describe("HealthScreen", () => {
  it("shows the score and one row for each part", () => {
    render(
      <HealthScreen
        score={score({
          is_month_to_date: true,
          facts_changed: true,
          components: [
            component({
              key: "debt",
              title: "Loans",
              window: { start: "2026-09-01", end: "2026-11-29" },
              notes: ["Averaged over 3 months"],
              gap: { next_threshold: null, next_score: null, input_key: null, change: null, change_unit: null, statement: "Repay a little more." },
              is_stale: true,
              stale_accounts: [
                { account_id: "1", name: "Bank", last_reconciled: "2026-10-31" },
                { account_id: "2", name: "Card", last_reconciled: null },
              ],
            }),
            component({ key: "savings", title: "Savings", status: "unknown", unknown_reason: "no_income" }),
            component({ key: "credit_score", title: "Credit score", status: "not_weighted" }),
          ],
        })}
      />,
    );
    expect(screen.getByText("83 / 100")).toBeInTheDocument();
    expect(screen.getByText("Strong. Based on all four parts. This month so far")).toBeInTheDocument();
    const parts = table("Score from your own records");
    expect(within(parts).getByRole("link", { name: "Loans" })).toHaveAttribute("href", "/health-score/debt");
    expect(within(parts).getByText("29 Nov 2026")).toBeInTheDocument();
    expect(within(parts).getByText("Unknown")).toBeInTheDocument();
    expect(within(parts).getByText("Not counted: its weight is 0%")).toBeInTheDocument();
    expect(within(parts).getByText("Weakest part")).toBeInTheDocument();
    expect(screen.getByText("Loans: out of date (Bank checked 31 Oct 2026, Card never checked).")).toBeInTheDocument();
    expect(screen.getByText("Some recorded facts changed after this month ended.")).toBeInTheDocument();
  });

  it("says no score yet, or that it failed", () => {
    const { rerender } = render(<HealthScreen score={score({ status: "none", score_display: null })} />);
    expect(screen.getByText("No score yet")).toBeInTheDocument();
    expect(within(table("Score from your own records")).getByText("30 Nov 2026")).toBeInTheDocument();
    rerender(<HealthScreen score={null} />);
    expect(screen.getByText("Couldn't load your score")).toBeInTheDocument();
  });
});

describe("ComponentScreen", () => {
  const input = { key: "i", label: "Income", value: "100.00", unit: "inr", fact_status: "verified", source_module: "accounts", drill_down: "/accounts", as_of: "2026-11-30", held_by_other: false };
  const detail = (over: Partial<ComponentDetail> = {}): ComponentDetail => ({
    result: component(),
    bands: [{ threshold: "0", score: "0" }],
    settings: score().settings,
    inputs: [input, { ...input, key: "j", label: "Spend", value: null, drill_down: null, as_of: null, held_by_other: true }],
    ...over,
  });

  it("shows the figures and what went into them", () => {
    render(<ComponentScreen detail={detail()} />);
    expect(screen.getByText("80.0 / 100")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to the score" })).toHaveAttribute("href", "/health-score");
    const inputs = table("What went into it");
    expect(within(inputs).getByRole("link", { name: "Open accounts" })).toBeInTheDocument();
    expect(within(inputs).getByText("accounts (held by someone else)", { exact: false })).toBeInTheDocument();
    expect(within(inputs).getByText("Not dated")).toBeInTheDocument();
  });

  it("says unknown, and says what failed", () => {
    const { rerender } = render(
      <ComponentScreen detail={detail({ result: component({ status: "unknown", unknown_reason: "no_income", effective_weight_pct: null }) })} />,
    );
    expect(screen.getByText("No income is recorded for this period.")).toBeInTheDocument();
    expect(screen.getByText("25%")).toBeInTheDocument();
    rerender(<ComponentScreen detail={null} />);
    expect(screen.getByText("Couldn't load this part of the score")).toBeInTheDocument();
  });
});

describe("HealthHistoryScreen", () => {
  it("lists month ends newest first with why it changed", () => {
    render(
      <HealthHistoryScreen
        view="at_time"
        explanation={explanation()}
        history={history([
          item(),
          item({ month_end: "2026-11-30", status: "partial" }),
          item({ month_end: "2026-09-30", score_display: null, facts_changed: true }),
        ])}
      />,
    );
    const rows = within(table("Score at each month end")).getAllByRole("row");
    expect(rows[1]).toHaveTextContent("30 Nov 2026");
    expect(rows[1]).toHaveTextContent("Part of the data");
    expect(rows[3]).toHaveTextContent("No score");
    expect(rows[3]).toHaveTextContent("Facts changed since");
    expect(screen.queryByText("View as table")).toBeNull();
    expect(screen.getByRole("link", { name: "Show every month with today's settings" })).toHaveAttribute("href", "?settings_view=current");
  });

  it("says when there is nothing, or it failed", () => {
    const { rerender } = render(<HealthHistoryScreen view="current" explanation={null} history={history([])} />);
    expect(screen.getByText("No month-end scores yet.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Show each month with the settings it had" })).toBeInTheDocument();
    rerender(<HealthHistoryScreen view="current" explanation={null} history={null} />);
    expect(screen.getByText("Couldn't load the history")).toBeInTheDocument();
  });

  it("keeps the chart's own table on the old page", () => {
    render(<HistoryChart history={history([item()])} />);
    expect(screen.getByText("View as table")).toBeInTheDocument();
  });
});

describe("score settings", () => {
  const four: Settings = {
    ...settings(),
    weights: { investments: "25", savings: "25", debt: "25", liquidity: "25" },
    bands: [{ component_key: "savings", points: [{ threshold: "0", score: "0" }] }],
  };
  const titles = { savings: "Savings rate", investments: "Share invested", debt: "Loan repayments", liquidity: "Money you can reach" };

  it("asks for weights in the prototype's order and will not save a wrong total", async () => {
    render(<SettingsForm settings={four} titles={titles} prototype />);
    expect(screen.getAllByRole("textbox").slice(0, 4).map((i) => i.closest("label")?.textContent)).toEqual([
      "Emergency cover weight (%)",
      "Debt weight (%)",
      "Savings weight (%)",
      "Share invested weight (%)",
    ]);
    const debt = screen.getByLabelText("Debt weight (%)");
    fireEvent.change(debt, { target: { value: "30" } });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(screen.getByText("These must total 100. They total 105.")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
    fireEvent.change(debt, { target: { value: "25" } });
    fireEvent.change(screen.getByLabelText("Score for point 1 of Savings rate"), { target: { value: "10" } });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(JSON.parse(fetchMock.mock.calls[0][1].body).bands[0].points[0].score).toBe("10");
    fireEvent.click(screen.getByRole("button", { name: "Go back to the defaults" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(fetchMock.mock.calls[1][0]).toContain("/reset");
  });

  it("lays out the page with earlier versions, or says it failed", () => {
    const versions = [
      { version_no: 1, effective_from: "2026-01-01T00:00:00Z", origin: "default", note: null },
      { version_no: 2, effective_from: "2026-11-01T00:00:00Z", origin: "edited", note: "Raised debt" },
    ];
    const s = score({ components: [component()] });
    const { rerender } = render(<HealthSettingsScreen settings={settings()} score={s} versions={versions} />);
    expect(screen.getByText("Version 2, from 1 Nov 2026: Raised debt")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Settings" })).toHaveAttribute("aria-current", "page");
    rerender(<HealthSettingsScreen settings={settings()} score={s} versions={null} />);
    expect(screen.queryByText(/Version 2/)).toBeNull();
    rerender(<HealthSettingsScreen settings={null} score={s} versions={null} />);
    expect(screen.getByText("Couldn't load your settings")).toBeInTheDocument();
  });

  it("keeps the weight table in the band editor unless told not to", () => {
    render(<BandEditor titles={titles} weights={{ savings: "100" }} bands={{}} onWeight={() => {}} onBand={() => {}} />);
    expect(screen.getByLabelText("Weight for Savings rate")).toBeInTheDocument();
  });
});

describe("net worth pages", () => {
  it("covers the period of the recorded points", () => {
    expect(explanationRange(null)).toBeNull();
    expect(explanationRange(nw.history([nw.pt("2026-10-31", "1.00")]))).toBeNull();
    expect(
      explanationRange(
        nw.history([nw.pt("2026-09-30", null, { nothing_recorded: true }), nw.pt("2026-10-31", "1.00"), nw.pt("2026-11-30", "2.00")]),
      ),
    ).toEqual({ from: "2026-10-31", to: "2026-11-30" });
  });

  it("puts the breakdown under the charts", () => {
    render(
      <HistoryScreen
        controls={null}
        history={null}
        flow={null}
        from="2026-01-01"
        to="2026-12-01"
        today="2026-12-01"
        chosen={{ scope: "household", basis: "legal", as_of: "" }}
        explanation={null}
        path="/net-worth"
      >
        <NetWorthBreakdown sheet={nw.sheet()} />
      </HistoryScreen>,
    );
    expect(region("What you own and what you owe")).toBeInTheDocument();
    expect(screen.getByRole("form", { name: "Choose your own dates" })).toHaveAttribute("action", "/net-worth");
    expect(screen.getByRole("link", { name: "Over time" })).toHaveAttribute("aria-current", "page");
  });

  it("says when the breakdown can't be read", () => {
    render(<NetWorthBreakdown sheet={null} />);
    expect(screen.getByText("Couldn't load the balance sheet")).toBeInTheDocument();
  });

  it("says what the totals cover in the new design", () => {
    const people = [{ id: "p1", name: "Asha" }];
    const props = { path: "/", basis: "legal", people, canChooseScope: true, note: { today: "2026-12-16" } };
    const { unmount } = render(<DashboardControls {...props} scope="household" asOf="" />);
    expect(screen.getByLabelText("Whose")).toBeInTheDocument();
    expect(screen.getByText("Everything the household has, as of 16 Dec 2026.")).toBeInTheDocument();
    unmount();
    const second = render(<DashboardControls {...props} scope="p1" asOf="2026-11-30" />);
    expect(screen.getByText("Asha's part, counted by legal ownership, as of 30 Nov 2026.")).toBeInTheDocument();
    second.unmount();
    render(<DashboardControls {...props} scope="p1" basis="responsibility" asOf="" />);
    expect(screen.getByText(/counted by who is responsible for it/)).toBeInTheDocument();
  });
});
