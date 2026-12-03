import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { BalanceSheetView } from "@/components/networth/BalanceSheetView";
import { CashFlowView } from "@/components/networth/CashFlowView";
import { ChangeExplanation } from "@/components/networth/ChangeExplanation";
import { DashboardControls } from "@/components/networth/DashboardControls";
import { DashboardHome } from "@/components/networth/DashboardHome";
import { FigureCard } from "@/components/networth/FigureCard";
import { FreshnessLine } from "@/components/networth/FreshnessLine";
import { LiquidityView } from "@/components/networth/LiquidityView";
import { NotYetTracked } from "@/components/networth/NotYetTracked";
import { ProjectionFrame } from "@/components/networth/ProjectionFrame";
import { StatusMixBar } from "@/components/networth/StatusMixBar";
import { TrendChart } from "@/components/networth/TrendChart";
import { UnknownPanel } from "@/components/networth/UnknownPanel";

import {
  dashboard,
  explanation,
  flow,
  freshness,
  history,
  inr,
  liquidity,
  line,
  pt,
  sheet,
  split,
} from "./fixtures";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh: vi.fn() }) }));

beforeEach(() => push.mockClear());

describe("StatusMixBar and FigureCard", () => {
  it("shows the mix in words, and unknown items as a count", () => {
    render(
      <StatusMixBar split={split({ verified: inr("100.00"), inferred: inr("50.00"), unknown_count: 2 })} />,
    );
    expect(screen.getByText(/Verified/)).toBeInTheDocument();
    expect(screen.getByText(/Inferred/)).toBeInTheDocument();
    expect(screen.getByText(/2 items not counted/)).toBeInTheDocument();
    expect(screen.queryByText(/Derived/)).toBeNull();
  });

  it("shows no bar when nothing has a value, and says one unknown item in the singular", () => {
    const { container } = render(<StatusMixBar split={split({ unknown_count: 1 })} />);
    expect(container.querySelector("[data-part]")).toBeNull();
    expect(screen.getByText(/1 item not counted/)).toBeInTheDocument();
  });

  it("a figure card shows the value, a note, a link and an optional label", () => {
    render(
      <FigureCard
        title="Net worth"
        value={inr("130000.00")}
        note="Some note"
        href="/net-worth"
        label="Estimate"
        split={split()}
      />,
    );
    expect(screen.getByRole("heading", { name: "Net worth" })).toBeInTheDocument();
    expect(screen.getByText("Estimate")).toBeInTheDocument();
    expect(screen.getByText("Some note")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /See breakdown/ })).toHaveAttribute("href", "/net-worth");
  });

  it("a figure card with no value says Unknown, never zero", () => {
    render(<FigureCard title="Available" value={null} />);
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    expect(screen.queryByText(/₹0/)).toBeNull();
    expect(screen.queryByRole("link")).toBeNull();
  });
});

describe("UnknownPanel, FreshnessLine, NotYetTracked", () => {
  it("lists unknown items with why and a way to fix", () => {
    render(
      <UnknownPanel
        items={[
          {
            item_id: "1",
            source: "accounts",
            label: "Old savings",
            side: "asset",
            reason: { code: "unknown_opening_balance", message: "", fix_link: "/accounts/1" },
          },
          {
            item_id: "2",
            source: "accounts",
            label: "Other",
            side: "asset",
            reason: { code: "x", message: "Custom reason", fix_link: null },
          },
        ]}
      />,
    );
    expect(screen.getByText("The opening balance isn't known yet")).toBeInTheDocument();
    expect(screen.getByText("Custom reason")).toBeInTheDocument();
    expect(screen.getAllByRole("link")).toHaveLength(1);
  });

  it("says when everything is counted", () => {
    render(<UnknownPanel items={[]} />);
    expect(screen.getByText(/Everything you have recorded is counted/)).toBeInTheDocument();
  });

  it("shows how current things are and what needs attention", () => {
    render(
      <FreshnessLine
        freshness={freshness({
          stale_accounts: [
            {
              account_id: "a",
              label: "Salary",
              last_reconciled_through: "2026-09-30",
              reason: "old",
              coverage_link: "/coverage",
            },
            {
              account_id: "b",
              label: "Wallet",
              last_reconciled_through: null,
              reason: "none",
              coverage_link: "/coverage",
            },
          ],
          uncategorised_count: 3,
          triage_link: "/categorisation",
        })}
      />,
    );
    expect(screen.getByText("Complete through 31 Oct 2026")).toBeInTheDocument();
    expect(screen.getByText(/last checked to 30 Sep 2026/)).toBeInTheDocument();
    expect(screen.getByText(/no checked statement/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "3 uncategorised entries" })).toBeInTheDocument();
  });

  it("lists a stale account without any uncategorised entries", () => {
    render(
      <FreshnessLine
        freshness={freshness({
          stale_accounts: [
            {
              account_id: "a",
              label: "Salary",
              last_reconciled_through: null,
              reason: "x",
              coverage_link: "/c",
            },
          ],
        })}
      />,
    );
    expect(screen.queryByText(/uncategorised/)).toBeNull();
  });

  it("handles no checked statement at all, one entry, and no link", () => {
    const { rerender } = render(<FreshnessLine freshness={freshness({ complete_to: null })} />);
    expect(screen.getByText("No account has a checked statement yet")).toBeInTheDocument();
    expect(screen.queryByText("Needs attention")).toBeNull();
    rerender(<FreshnessLine freshness={freshness({ uncategorised_count: 1, triage_link: null })} />);
    expect(screen.getByText("1 uncategorised entries")).toBeInTheDocument();
    rerender(<FreshnessLine freshness={freshness({ uncategorised_count: 1, triage_link: "/t" })} />);
    expect(screen.getByRole("link", { name: "1 uncategorised entry" })).toBeInTheDocument();
  });

  it("names what is not yet tracked, or nothing", () => {
    const { container, rerender } = render(<NotYetTracked kinds={[]} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<NotYetTracked kinds={["card", "loan"]} />);
    expect(screen.getByText(/Not yet tracked: Credit cards, Loans/)).toBeInTheDocument();
  });
});

describe("TrendChart", () => {
  it("shows a skeleton while loading and an alert on failure", () => {
    const { rerender } = render(<TrendChart history={null} loading />);
    expect(screen.getByText("Loading the chart")).toBeInTheDocument();
    rerender(<TrendChart history={null} />);
    expect(screen.getByText("Couldn't load the history")).toBeInTheDocument();
  });

  it("says plainly when nothing was recorded", () => {
    render(<TrendChart history={history([pt("2026-10-31", null)])} />);
    expect(screen.getByText(/Nothing was recorded in this period/)).toBeInTheDocument();
  });

  it("draws the line, marks incomplete dates and gives a table of the same numbers", async () => {
    render(
      <TrendChart
        history={history([
          pt("2026-09-30", "100000.00"),
          pt("2026-10-31", null),
          pt("2026-11-30", "130000.00", {
            incomplete: true,
            incomplete_reason: "Accounts that start later: Wallet",
            changed_since_viewed: true,
          }),
          pt("2026-12-31", "140000.00"),
        ])}
      />,
    );
    expect(screen.getByRole("img", { name: /from 30 Sep 2026 to 31 Dec 2026/ })).toBeInTheDocument();
    expect(document.querySelectorAll("polyline")).toHaveLength(1);
    expect(document.querySelectorAll("[data-incomplete]")).toHaveLength(1);
    expect(screen.getByText(/hollow ring/)).toBeInTheDocument();
    await userEvent.click(screen.getByText("View as table"));
    const table = screen.getByRole("table");
    expect(
      within(table).getByText("Accounts that start later: Wallet Changed since you last looked."),
    ).toBeInTheDocument();
    expect(within(table).getAllByText("Nothing recorded")).toHaveLength(3);
  });

  it("copes with one point and complete data", () => {
    render(<TrendChart history={history([pt("2026-11-30", "5.00")])} title="My chart" />);
    expect(screen.queryByText(/hollow ring/)).toBeNull();
    expect(document.querySelectorAll("polyline")).toHaveLength(0);
  });
});

describe("LiquidityView", () => {
  it("shows tiers, dues and what is left", () => {
    render(
      <LiquidityView
        liquidity={liquidity({
          tiers: {
            immediately_available: { amount: inr("1.00"), item_count: 1, unknown_count: 0 },
            accessible_with_notice: { amount: inr("2.00"), item_count: 2, unknown_count: 1 },
            locked: { amount: inr("3.00"), item_count: 1, unknown_count: 2 },
          },
          dues: [
            {
              id: "d1",
              label: "Rent",
              due_date: "2026-12-05",
              amount: inr("5000.00"),
              billed_card: false,
              link: "/dues/1",
            },
            {
              id: "d2",
              label: "Card",
              due_date: "2026-12-10",
              amount: inr("100.00"),
              billed_card: true,
              link: null,
            },
          ],
          dues_unknown: [
            { id: "d3", label: "Tax", due_date: "2026-12-20", amount: null, billed_card: false, link: null },
          ],
          unbilled_card_note: inr("900.00"),
        })}
      />,
    );
    expect(screen.getByRole("link", { name: "Rent" })).toBeInTheDocument();
    expect(screen.getByText("(billed card)")).toBeInTheDocument();
    expect(screen.getByText(/amount is not known yet/)).toBeInTheDocument();
    expect(screen.getByText(/Not counting 2 items/)).toBeInTheDocument();
    expect(screen.getByText(/Not counting 1 item with/)).toBeInTheDocument();
    expect(screen.getByText(/not taken off until the bill arrives/)).toBeInTheDocument();
  });

  it("says when nothing is due", () => {
    render(<LiquidityView liquidity={liquidity()} />);
    expect(screen.getByText(/Nothing is recorded as due/)).toBeInTheDocument();
  });
});

describe("CashFlowView", () => {
  it("shows the month, the rate and where it went", () => {
    render(
      <CashFlowView
        flow={flow({
          month_to_date: true,
          savings_rate_take_home_only: "0.1000",
          contributions: [
            {
              kind: "epf_employee",
              amount: inr("1800.00"),
              counted: true,
              status: "Derived",
              source_ref: null,
            },
            { kind: "nps_employee", amount: null, counted: false, status: "Unknown", source_ref: null },
          ],
          includes_uncategorised: inr("500.00"),
          triage_link: "/categorisation",
          unknown_contribution_notice: "Nov 2026: nothing yet",
          where_it_went: {
            net_invested: inr("10000.00"),
            loan_principal_repaid: null,
            change_in_cash: inr("15000.00"),
            difference: inr("0.00"),
            difference_causes: [{ cause: "not_explained", amount: inr("0.00") }],
          },
        })}
      />,
    );
    expect(screen.getByText(/Saved so far in/)).toBeInTheDocument();
    expect(screen.getByText(/10% counting take-home pay only/)).toBeInTheDocument();
    expect(screen.getAllByText("Unknown")).toHaveLength(2);
    expect(screen.getByRole("link", { name: "Categorise it" })).toBeInTheDocument();
    expect(screen.getByText("Some contributions are not counted")).toBeInTheDocument();
    expect(screen.getByText("Where it went")).toBeInTheDocument();
  });

  it("is quiet when everything is simple", () => {
    render(<CashFlowView flow={flow({ savings_rate: null, savings_rate_take_home_only: null })} />);
    expect(screen.getByText("Not applicable")).toBeInTheDocument();
    expect(screen.queryByText("Where it went")).toBeNull();
    expect(screen.queryByText(/not categorised yet/)).toBeNull();
  });

  it("omits the take-home note when the rates match, and the link when there is none", () => {
    render(<CashFlowView flow={flow({ includes_uncategorised: inr("5.00") })} />);
    expect(screen.queryByText(/counting take-home pay only/)).toBeNull();
    expect(screen.queryByRole("link")).toBeNull();
  });
});

describe("ChangeExplanation", () => {
  it("lists the causes and the total", () => {
    render(<ChangeExplanation explanation={explanation()} />);
    expect(screen.getByText("Total change")).toBeInTheDocument();
    expect(screen.getByText("Other changes")).toBeInTheDocument();
    expect(screen.queryByText(/not known yet/)).toBeNull();
  });

  it("warns when investment flows are not known", () => {
    render(<ChangeExplanation explanation={explanation({ investment_flows_known: false })} />);
    expect(screen.getByText(/not known yet/)).toBeInTheDocument();
  });
});

describe("BalanceSheetView", () => {
  it("shows lines, nested lines, costs and unknown counts", () => {
    const child = line({
      key: "fd",
      label: "Deposits",
      cost: inr("90.00"),
      unknown_count: 1,
      newest_valuation_date: "2026-12-01",
    });
    render(
      <BalanceSheetView
        sheet={sheet({
          asset_lines: [line({ children: [child], oldest_valuation_date: null })],
          liability_lines: [
            line({ side: "liability", key: "home_loan", label: "Home loan", unknown_count: 2 }),
          ],
        })}
      />,
    );
    expect(screen.getByText("Deposits")).toBeInTheDocument();
    expect(screen.getByText(/1 item not counted/)).toBeInTheDocument();
    expect(screen.getByText(/2 items not counted/)).toBeInTheDocument();
    expect(screen.getByText(/Valued 30 Nov 2026 to 1 Dec 2026/)).toBeInTheDocument();
  });

  it("shows an empty side in words", () => {
    render(<BalanceSheetView sheet={sheet({ asset_lines: [], liability_lines: [] })} />);
    expect(screen.getAllByText("Nothing recorded here yet.")).toHaveLength(2);
  });

  it("indents deeper levels without going past the deepest style", () => {
    const deep = line({ key: "c", label: "C" });
    const mid = line({ key: "b", label: "B", children: [deep] });
    const top = line({ key: "a", label: "A", children: [line({ key: "x", label: "X", children: [mid] })] });
    render(<BalanceSheetView sheet={sheet({ asset_lines: [top] })} />);
    expect(screen.getByText("C").closest("th")).toHaveClass("pl-12");
  });
});

describe("ProjectionFrame", () => {
  it("renders nothing on a past date", () => {
    const { container } = render(<ProjectionFrame tile={null} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("labels a projection as an estimate with its assumptions", () => {
    render(
      <ProjectionFrame
        tile={{
          available: true,
          reason: null,
          projection: true,
          projected_net_worth: inr("200000.00"),
          projected_available_money: inr("1.00"),
          horizon_date: "2027-05-30",
          forecast_as_of: "2026-11-30",
          assumptions_link: "/forecast",
        }}
      />,
    );
    expect(screen.getAllByText("Estimate").length).toBeGreaterThan(1);
    expect(screen.getByRole("link", { name: "See the assumptions" })).toBeInTheDocument();
  });

  it("copes with missing dates and links", () => {
    render(
      <ProjectionFrame
        tile={{
          available: true,
          reason: null,
          projection: true,
          projected_net_worth: inr("1.00"),
          projected_available_money: inr("1.00"),
          horizon_date: null,
          forecast_as_of: null,
          assumptions_link: null,
        }}
      />,
    );
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("says why there is no projection", () => {
    const { rerender } = render(
      <ProjectionFrame tile={{ available: false, reason: "no_forecast_yet", projection: false }} />,
    );
    expect(screen.getByText(/No forecast has been made yet/)).toBeInTheDocument();
    rerender(
      <ProjectionFrame tile={{ available: false, reason: "forecast_not_built", projection: false }} />,
    );
    expect(screen.getByText(/not available yet/)).toBeInTheDocument();
  });
});

describe("DashboardHome", () => {
  it("shows the five questions", () => {
    render(<DashboardHome data={dashboard()} />);
    for (const name of ["What you own", "What you owe", "Net worth", "Available now"]) {
      expect(screen.getAllByRole("region", { name }).length).toBeGreaterThan(0);
    }
    expect(screen.getByText(/Saved in/)).toBeInTheDocument();
  });

  it("says nothing is recorded yet, never zero", () => {
    render(<DashboardHome data={dashboard({ balance_sheet: sheet({ nothing_recorded: true }) })} />);
    expect(screen.getByText(/Nothing is recorded yet/)).toBeInTheDocument();
    expect(screen.queryByText("What you own")).toBeNull();
  });

  it("explains a past date, locked records, changes, gaps and failed sources", () => {
    render(
      <DashboardHome
        data={dashboard({
          is_past: true,
          locked_through: "2026-09-30",
          changed_since_viewed: [{ kind: "entry", id: "1", dated: "2026-10-01", created_at: "x" }],
          balance_sheet: sheet({
            complete: false,
            excludes_assets: 1,
            excludes_liabilities: 3,
            unavailable_sources: ["loans"],
          }),
          not_yet_tracked: ["card"],
        })}
      />,
    );
    expect(screen.getByText("Showing 30 Nov 2026")).toBeInTheDocument();
    expect(screen.getByText(/locked/)).toBeInTheDocument();
    expect(screen.getByText(/1 record was added or corrected/)).toBeInTheDocument();
    expect(screen.getByText(/Some items are not counted yet/)).toBeInTheDocument();
    expect(screen.getByText(/Not counting 1 item with no value yet/)).toBeInTheDocument();
    expect(screen.getByText(/Not counting 3 items with no amount yet/)).toBeInTheDocument();
    expect(screen.getByText("Some sources couldn't be read")).toBeInTheDocument();
    expect(screen.getByText(/Not yet tracked: Credit cards/)).toBeInTheDocument();
  });

  it("says several changes in the plural and omits the lock note when none", () => {
    render(
      <DashboardHome
        data={dashboard({
          is_past: true,
          changed_since_viewed: [
            { kind: "entry", id: "1", dated: "2026-10-01", created_at: "x" },
            { kind: "entry", id: "2", dated: "2026-10-02", created_at: "x" },
          ],
        })}
      />,
    );
    expect(screen.getByText(/2 records were added/)).toBeInTheDocument();
    expect(screen.queryByText(/locked/)).toBeNull();
  });
});

describe("DashboardControls", () => {
  const people = [{ id: "p1", name: "Asha" }];

  it("changes scope, basis and date through the address", async () => {
    render(
      <DashboardControls path="/" scope="household" basis="legal" asOf="" people={people} canChooseScope />,
    );
    await userEvent.selectOptions(screen.getByLabelText("Whose money"), "p1");
    expect(push).toHaveBeenLastCalledWith("/?scope=p1&basis=legal");
    await userEvent.selectOptions(screen.getByLabelText("Counted by"), "responsibility");
    expect(push).toHaveBeenLastCalledWith("/?scope=p1&basis=responsibility");
    const date = screen.getByLabelText("As of");
    await userEvent.type(date, "2026-11-30");
    expect(push).toHaveBeenLastCalledWith("/?scope=p1&basis=responsibility&as_of=2026-11-30");
    await userEvent.clear(date);
  });

  it("hides the scope choice from a member and ignores Enter", async () => {
    render(
      <DashboardControls
        path="/net-worth"
        scope="household"
        basis="legal"
        asOf="2026-11-30"
        people={[]}
        canChooseScope={false}
      />,
    );
    expect(screen.queryByLabelText("Whose money")).toBeNull();
    fireEvent.submit(screen.getByRole("form", { name: "Choose what to show" }));
    expect(push).not.toHaveBeenCalled();
  });
});
