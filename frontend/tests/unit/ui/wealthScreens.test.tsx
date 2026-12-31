import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/lib/useSend", () => ({ useSend: () => ({ send: vi.fn(), problem: null }) }));
vi.mock("@/lib/investmentsClient", () => ({ searchInstruments: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/" }));

import { AssetsScreen, SuggestionsScreen, WarrantiesScreen } from "@/components/wealth/AssetsScreens";
import { CreditHistoryScreen, CreditReportsScreen } from "@/components/wealth/CreditScreens";
import { GrantTable } from "@/components/wealth/GrantRows";
import { CoverScreen, PoliciesScreen, RenewalsScreen } from "@/components/wealth/InsuranceScreens";
import { AllocationScreen, HoldingsScreen, RetirementScreen, SipsScreen } from "@/components/wealth/InvestmentsScreens";
import { WealthSubNav } from "@/components/wealth/WealthSubNav";
import type { PortfolioSummary } from "@/lib/investments";

const inr = (amount: string) => ({ amount, currency: "INR" });

const holding = (over: Record<string, unknown>) =>
  ({
    id: "h1",
    kind: "mutual_fund",
    display_name: "Sample Index Fund",
    state: "active",
    currency: "INR",
    instrument_id: null,
    last4: null,
    foreign_asset: false,
    asset_class: "equity",
    quantity: "10",
    cost: inr("100.00"),
    value: inr("150.00"),
    gain: inr("50.00"),
    value_status: null,
    value_source: null,
    value_date: "2026-12-11",
    value_note: null,
    stale: false,
    unvalued: false,
    value_inr: inr("150.00"),
    ...over,
  }) as PortfolioSummary["holdings"][number];

describe("Wealth sub-navigation", () => {
  it("marks the page you are on", () => {
    render(<WealthSubNav tab="investments" current="/investments/sips" />);
    expect(screen.getByRole("link", { name: "SIPs" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Returns" })).not.toHaveAttribute("aria-current");
  });
});

describe("Investments screens", () => {
  it("lists holdings and says Unknown, with an Add value link, when one has no value", () => {
    const summary: PortfolioSummary = {
      as_of: "2026-12-14",
      holdings: [holding({}), holding({ id: "h2", display_name: "Sample gold coins", kind: "physical_metal", value: null, unvalued: true, value_date: null })],
      total_cost: inr("200.00"),
      total_value: inr("150.00"),
      total_gain: null,
      valued_count: 1,
      unvalued_count: 1,
      unvalued: [],
      stale_count: 0,
      label: "Values are as published.",
    };
    render(<HoldingsScreen summary={summary} />);
    const table = screen.getByRole("table", { name: "Holdings" });
    expect(within(table).getByText("Mutual fund")).toBeInTheDocument();
    expect(within(table).getByText("Never")).toBeInTheDocument();
    expect(within(table).getByRole("link", { name: /Add value/ })).toHaveAttribute("href", "/investments/holdings/h2");
    expect(screen.getByRole("link", { name: "Add a holding" })).toHaveAttribute("href", "/investments/holdings/new");
  });

  it("shows a friendly empty state with no holdings", () => {
    render(
      <HoldingsScreen
        summary={{ as_of: "", holdings: [], total_cost: null, total_value: null, total_gain: null, valued_count: 0, unvalued_count: 0, unvalued: [], stale_count: 0, label: "" }}
      />,
    );
    expect(screen.getByText("No holdings yet")).toBeInTheDocument();
  });

  it("shows the difference from target in points, and Unknown when a class has no value", () => {
    render(
      <AllocationScreen
        allocation={{
          as_of: "2026-12-14",
          view: "all",
          total: inr("100.00"),
          classes: [{ asset_class: "equity", value: inr("45.00"), percent: "45.00" }],
          unvalued: [],
          target: { equity: "60", gold: "5" },
          drift: [
            { asset_class: "equity", actual_percent: "45.00", target_percent: "60" },
            { asset_class: "gold", actual_percent: "0", target_percent: "5" },
          ],
        }}
        editor={<p>editor here</p>}
      />,
    );
    const table = screen.getByRole("table");
    expect(within(table).getByText("−15.00%")).toBeInTheDocument();
    expect(within(table).getAllByText("Unknown").length).toBeGreaterThan(0);
    expect(screen.getByText("editor here")).toBeInTheDocument();
  });

  it("marks a missed SIP month in words", () => {
    render(
      <SipsScreen
        thisMonth="2026-12"
        sips={[
          { id: "s1", holding_name: "Sample Index Fund", amount: "10000.00", day_of_month: 7, status: "active", origin: "detected", start_date: "2024-01-07", end_date: null, instalments_made: 20, months_missed: ["2026-12"], status_source: "x", note: null },
        ]}
      />,
    );
    expect(screen.getByText("Missed")).toBeInTheDocument();
    expect(screen.getByText(/not stored yet/i)).toBeInTheDocument();
  });

  it("says Unknown for a retirement balance that cannot be worked out", () => {
    render(
      <RetirementScreen
        accounts={[{ holding_id: "r1", scheme: "epf", tier: null, display_name: "EPF", balance: null, balance_status: null, as_of: null, contributions_this_fy: "82560.00", maturity_or_vesting_date: null }]}
      />,
    );
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    expect(screen.getByText("Not set")).toBeInTheDocument();
  });
});

describe("Assets screens", () => {
  const asset = (over: Record<string, unknown>) => ({
    id: "a1",
    name: "Sample fridge",
    category: "appliance",
    brand: null,
    model: null,
    state: "active",
    capitalised: true,
    serial_last4: null,
    purchase_date: "2022-03-12",
    seller: null,
    cost: inr("38000.00"),
    my_cost: inr("38000.00"),
    current_value: { unknown: true, method: null, label: "", source: null, value_date: null, stale: false, status: "unknown", reason: "No valuation yet" },
    coverage: { status: "covered", text: "", covered_until: "2028-06-02", has_cover: true },
    ...over,
  });

  it("shows the register with cover until and a Dispose action", () => {
    render(<AssetsScreen items={[asset({}) as never]} totals={{ cost: inr("38000.00"), value: null, unknown_value_count: 1, note: "" }} />);
    const table = screen.getByRole("table", { name: "Things you own" });
    expect(within(table).getByText("2 Jun 2028")).toBeInTheDocument();
    expect(within(table).getByText("Appliance")).toBeInTheDocument();
    expect(within(table).getByRole("link", { name: /Dispose/ })).toHaveAttribute("href", "/assets/a1");
    expect(screen.getByRole("link", { name: "Add asset" })).toBeInTheDocument();
  });

  it("offers Renew only for cover that has ended or is ending", () => {
    const row = (id: string, status: "covered" | "expired", until: string) => ({ asset_id: id, name: `Item ${id}`, status, text: "", covered_until: until, has_cover: true });
    render(<WarrantiesScreen items={[row("1", "covered", "2030-01-01"), row("2", "expired", "2026-01-01")]} dueSoon={[]} windowDays={60} />);
    expect(screen.getAllByRole("link", { name: /Renew/ })).toHaveLength(1);
  });

  it("says when no purchase looks like an asset", () => {
    render(<SuggestionsScreen items={[]} />);
    expect(screen.getByText("No purchases look like assets right now.")).toBeInTheDocument();
  });
});

describe("Insurance screens", () => {
  it("lists policies and links to each", () => {
    render(
      <PoliciesScreen
        items={[
          { id: "p1", policy_type: "health_floater", insurer_name: "Sample Health", plan_name: "Family", number_last4: "1234", term_start_date: null, term_end_date: null, renewal_date: "2027-06-01", sum_assured: "1000000.00", sum_assured_status: "Known", status: "active", status_label: "Active", voided: false, insured: [] },
        ]}
      />,
    );
    expect(screen.getByRole("link", { name: "Sample Health, Family" })).toHaveAttribute("href", "/insurance/p1");
    expect(screen.getByText("1 Jun 2027")).toBeInTheDocument();
  });

  it("shows None when nobody has a kind of cover, not zero", () => {
    render(
      <CoverScreen
        data={{
          as_of: "2026-12-14",
          people: [{ person_id: "x", name: "Asha", life: [], health: [{ policy_id: "p", label: "Health", kind: "health", sum_assured: "1000000.00", sum_assured_status: "Known", note: null }], personal_accident: [], critical_illness: [], no_health_cover: false, no_health_cover_text: null }],
          assets: [],
          targets: [],
          excluded_note: null,
        }}
      />,
    );
    const table = screen.getByRole("table", { name: "Who and what is covered" });
    expect(within(table).getAllByText("None")).toHaveLength(3);
  });

  it("shows the renewal date and days left", () => {
    render(<RenewalsScreen rows={[{ policy_id: "p1", insurer_name: "Sample Life", renewal_date: "2027-02-15", days_left: 61 }]} />);
    expect(screen.getByText("15 Feb 2027")).toBeInTheDocument();
    expect(screen.getByText("61")).toBeInTheDocument();
  });

  it("offers to remove only active access", () => {
    render(
      <GrantTable
        names={{ g1: "Ravi", g2: "Meena" }}
        grants={[
          { id: "1", grantee_person_id: "g1", expires_at: null, status: "active", areas: [{ policy_id: "p", area: "details", access: "read" }] },
          { id: "2", grantee_person_id: "g2", expires_at: null, status: "revoked", areas: [] },
        ]}
      />,
    );
    expect(screen.getAllByRole("button", { name: /Remove/ })).toHaveLength(1);
    expect(screen.getByText("Withdrawn")).toBeInTheDocument();
  });
});

describe("Credit screens", () => {
  it("lists reports newest first with an Open link", () => {
    render(
      <CreditReportsScreen
        items={[{ id: "r1", member_id: "m", bureau: "cibil", report_date: "2026-09-30", score: { status: "scored", value: 768, scale_min: 300, scale_max: 900 }, state: "in_review", age_days: 10 }]}
      />,
    );
    expect(screen.getByText("Needs a look")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open CIBIL report/ })).toHaveAttribute("href", "/credit/reports/r1");
  });

  it("flattens score history into dated rows", () => {
    render(
      <CreditHistoryScreen
        series={[
          { member_id: "m", bureau: "cibil", scale_min: 300, scale_max: 900, refresh_overdue: false, latest_report_age_days: 3, points: [
            { report_id: "a", report_date: "2026-03-31", score: { status: "scored", value: 751, scale_min: 300, scale_max: 900 } },
            { report_id: "b", report_date: "2026-09-30", score: { status: "scored", value: 768, scale_min: 300, scale_max: 900 } },
          ] },
        ]}
      />,
    );
    const rows = screen.getAllByRole("row");
    expect(rows[1]).toHaveTextContent("30 Sep 2026");
    expect(rows[2]).toHaveTextContent("751");
  });
});
