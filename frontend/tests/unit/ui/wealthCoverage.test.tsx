import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const send = vi.fn();
let sendProblem: string | null = null;
vi.mock("@/lib/useSend", () => ({ useSend: () => ({ send, problem: sendProblem }) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/" }));
vi.mock("@/components/assets/CoverageText", () => ({ CoverageText: () => <span>cover text</span> }));
vi.mock("@/components/assets/ValueLabel", () => ({ ValueLabel: () => <span>value label</span> }));
vi.mock("@/components/credit/ScoreHistoryChart", () => ({ ScoreHistoryChart: () => <p>score chart</p> }));
vi.mock("@/components/credit/MatchBadge", () => ({ MatchBadge: () => <span>match</span> }));
vi.mock("@/components/insurance/StatusBadge", () => ({ StatusBadge: ({ label }: { label: string }) => <span>{label}</span> }));
vi.mock("@/components/investments/HoldingValueCell", () => ({ HoldingValueCell: () => <span>holding value</span> }));
vi.mock("@/components/investments/PledgeActions", () => ({ PledgeActions: () => <span>pledge actions</span> }));
vi.mock("@/components/investments/ResolveButtons", () => ({
  ResolveButtons: () => <button>resolve</button>,
  MatchButton: ({ lineNo }: { lineNo: number }) => <button>match line {lineNo}</button>,
}));
vi.mock("@/components/investments/AllocationChart", () => ({ AllocationChart: () => <p>allocation chart</p> }));

import { AssetScreen, AssetsScreen, NewAssetScreen, SuggestionsScreen, WarrantiesScreen } from "@/components/wealth/AssetsScreens";
import {
  CreditDisputesScreen,
  CreditEnquiriesScreen,
  CreditHistoryScreen,
  CreditOverviewScreen,
  CreditReportScreen,
  CreditReportsScreen,
  CreditSuggestionsScreen,
} from "@/components/wealth/CreditScreens";
import { GrantTable } from "@/components/wealth/GrantRows";
import {
  ClaimsScreen,
  CoverScreen,
  NewPolicyScreen,
  PoliciesScreen,
  PolicyScreen,
  RenewalsScreen,
  SharingScreen,
} from "@/components/wealth/InsuranceScreens";
import {
  AllocationScreen,
  DifferencesScreen,
  GoldScreen,
  HoldingScreen,
  HoldingsScreen,
  InvestmentsFormScreen,
  kindWords,
  RetirementScreen,
  ReturnsScreen,
  SipsScreen,
  UnmatchedScreen,
} from "@/components/wealth/InvestmentsScreens";

const inr = (amount: string) => ({ amount, currency: "INR" });
const heading = (name: string) => expect(screen.getByRole("heading", { level: 1, name })).toBeInTheDocument();

beforeEach(() => {
  send.mockReset();
  sendProblem = null;
});

const asset = (id: string, over: object = {}) =>
  ({
    id, name: `Asset ${id}`, category: "appliance", state: "active", capitalised: true, cost: inr("1.00"), serial_last4: null,
    purchase_date: null, current_value: { value: null, value_date: null },
    coverage: { has_cover: true, status: "covered", covered_until: "2027-01-01" },
    ...over,
  }) as never;

describe("Assets screens", () => {
  it("lists assets in every state", () => {
    render(
      <AssetsScreen
        totals={{ cost: inr("1.00"), value: inr("1.00"), unknown_value_count: 2, note: "" } as never}
        items={[
          asset("1", { category: "odd_kind", capitalised: false, state: "closed", coverage: { has_cover: false, status: "unknown" } }),
          asset("2", { coverage: { has_cover: true, status: "expired", covered_until: "2020-01-01" } }),
          asset("3", { coverage: { has_cover: false, status: "not_covered", covered_until: null } }),
          asset("4"),
        ]}
      />,
    );
    expect(screen.getByText("2 with no value yet, left out")).toBeInTheDocument();
    expect(screen.getByText("Not counted")).toBeInTheDocument();
    expect(screen.getByText("Unknown")).toBeInTheDocument();
    expect(screen.getByText("Disposed")).toBeInTheDocument();
    expect(screen.getByText(/^Ended/)).toBeInTheDocument();
  });

  it("uses the server's note when everything is valued", () => {
    const view = render(<AssetsScreen totals={{ cost: inr("1"), value: inr("1"), unknown_value_count: 0, note: "As published" } as never} items={[]} />);
    expect(screen.getByText("As published")).toBeInTheDocument();
    view.rerender(<AssetsScreen totals={{ cost: inr("1"), value: inr("1"), unknown_value_count: 0, note: "" } as never} items={[]} />);
    expect(screen.queryByText("As published")).not.toBeInTheDocument();
  });

  it("shows one asset with and without history and disposal", () => {
    const view = render(
      <AssetScreen
        asset={asset("1", { state: "closed", serial_last4: "1234", category: "odd", purchase_date: "2025-05-01", current_value: { value: inr("2.00"), value_date: "2024-01-01" } })}
        valuation={<p>valuation form</p>}
        disposal={<p>disposal form</p>}
      />,
    );
    expect(screen.getByText("odd · Closed · serial ending 1234")).toBeInTheDocument();
    expect(screen.getByText("disposal form")).toBeInTheDocument();
    view.rerender(<AssetScreen asset={asset("2", { capitalised: false, purchase_date: "2025-05-01" })} valuation={null} disposal={null} />);
    expect(screen.getAllByText("Not counted as an asset").length).toBe(2);
    view.rerender(<AssetScreen asset={asset("3")} valuation={null} disposal={null} />);
    expect(screen.getByText("Nothing recorded yet.")).toBeInTheDocument();
    view.rerender(<NewAssetScreen form={<p>new form</p>} />);
    expect(screen.getByText("new form")).toBeInTheDocument();
  });

  it("orders warranties and offers to renew", () => {
    const row = (id: string, until: string | null, status = "covered") => ({ asset_id: id, name: `W${id}`, covered_until: until, status, has_cover: true });
    render(<WarrantiesScreen items={[row("1", null), row("2", "2027-01-01"), row("3", "2020-01-01", "expired"), row("4", null)] as never} dueSoon={[row("2", "2027-01-01")] as never} windowDays={30} />);
    expect(screen.getByRole("table")).toHaveTextContent("1 end in the next 30 days");
    expect(screen.getByRole("link", { name: /^Renew\s*W2$/ })).toBeInTheDocument();
  });

  it("shows no problem until there is one", () => {
    render(
      <>
        <SuggestionsScreen items={[{ id: "s", merchant: "Shop", entry_date: "2026-01-01", reason: "big", amount: inr("1") }] as never} />
        <CreditSuggestionsScreen items={[{ id: "c", text: "Tip", rule_description: "rule", facts: [] }] as never} />
      </>,
    );
    expect(screen.queryByText("Could not")).not.toBeInTheDocument();
  });

  it("names a purchase without a merchant", () => {
    sendProblem = "Could not";
    render(<SuggestionsScreen items={[{ id: "s", merchant: "", entry_date: "2026-01-01", reason: "big", amount: inr("1") }] as never} />);
    expect(screen.getByText(/A purchase,/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(send).toHaveBeenCalledWith("POST", "/asset-suggestions/s/dismiss");
    expect(screen.getByText("Could not")).toBeInTheDocument();
  });
});

const score = { value: 750, min: 300, max: 900, status: "known" };

describe("Credit screens", () => {
  const member = (id: string, over: object = {}) => ({
    member_id: id, display_name: `M${id}`, open_flags_by_kind: {}, open_disputes: 0, reports_in_review: 0, next_refresh_due: null,
    latest: [{ bureau: "cibil", report_id: `r${id}`, report_date: "2026-01-01", score, age_days: 1 }],
    ...over,
  });
  const account = (number: string | null) => ({ bureau_account_type: "credit_card", number_masked: number, lender_name: "Bank", match_state: "matched" });

  it("shows one member's score, accounts and flags", () => {
    render(
      <CreditOverviewScreen
        overview={{ members: [member("1", { open_flags_by_kind: { unknown_account: 2 } })] } as never}
        accounts={[{ member: "M1", rows: [account("XXXX1234"), account(null)] }] as never}
      />,
    );
    expect(screen.getByText("Latest score")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Accounts to check" })).toBeInTheDocument();
    expect(screen.getByText("Open things to look at")).toBeInTheDocument();
  });

  it("names members when there are several, and copes with no reports", () => {
    const view = render(<CreditOverviewScreen overview={{ members: [member("1"), member("2")] } as never} accounts={[{ member: "M2", rows: [account(null)] }] as never} />);
    expect(screen.getByText("Latest score, M2")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Accounts to check, M2" })).toBeInTheDocument();
    view.rerender(<CreditOverviewScreen overview={{ members: [] }} accounts={[]} />);
    expect(screen.getByText(/No credit reports yet/)).toBeInTheDocument();
  });

  it("lists reports in each state", () => {
    const report = (id: string, state: string, date: string | null) => ({ id, bureau: "cibil", state, report_date: date, score });
    render(<CreditReportsScreen items={[report("1", "in_review", null), report("2", "read", "2026-01-01"), report("3", "not_read", "2026-01-01")] as never} />);
    for (const text of ["Needs a look", "Read", "Not read", "Not dated"]) expect(screen.getByText(text)).toBeInTheDocument();
  });

  it("shows one report with its warnings", () => {
    const base = { bureau: "cibil", report_date: "2026-01-01", score, synthetic_only: true, reading_check: { passed: false }, uncovered_kinds: ["gold"] };
    const view = render(<CreditReportScreen report={base as never} flags={<p>flags</p>} accounts={<p>accounts</p>} />);
    expect(screen.getByText(/did not add up/)).toBeInTheDocument();
    expect(screen.getByText(/cannot be checked: gold/)).toBeInTheDocument();
    view.rerender(<CreditReportScreen report={{ ...base, report_date: null, synthetic_only: false, reading_check: { passed: true }, uncovered_kinds: [] } as never} flags={null} accounts={null} />);
    expect(screen.queryByText(/did not add up/)).not.toBeInTheDocument();
  });

  it("charts and lists score history", () => {
    const series = (bureau: string, overdue: boolean, date: string) => ({ member_id: "1", bureau, refresh_overdue: overdue, points: [{ report_id: bureau, report_date: date, score }] });
    const view = render(<CreditHistoryScreen series={[series("cibil", true, "2025-01-01"), series("experian", false, "2026-01-01")] as never} />);
    expect(screen.getByText("A new report is due")).toBeInTheDocument();
    view.rerender(<CreditHistoryScreen series={[]} />);
    expect(screen.getByText("No scored reports yet.")).toBeInTheDocument();
  });

  it("lists enquiries, disputes and suggestions", () => {
    sendProblem = "Failed";
    render(
      <>
        <CreditEnquiriesScreen items={[{ id: "1", enquiry_date: "2026-01-01", lender_name: "L", purpose: null, recognised: "not_sure" }, { id: "2", enquiry_date: "2026-01-01", lender_name: "L", purpose: "Loan", recognised: "yes" }]} />
        <CreditDisputesScreen items={[{ id: "1", bureau: "cibil", raised_on: "2026-01-01", status: "under_review", reference: "R1", resolution_suggested_by_report_id: "x" }, { id: "2", bureau: "cibil", raised_on: "2026-01-01", status: "open", reference: null, resolution_suggested_by_report_id: null }]} />
        <CreditSuggestionsScreen items={[{ id: "s", text: "Pay on time", rule_description: "rule", facts: [{ name: "late_count", value: "1", source: "report" }] }] as never} />
      </>,
    );
    expect(screen.getByText("Purpose not shown")).toBeInTheDocument();
    expect(screen.getByText(/reference R1/)).toBeInTheDocument();
    expect(screen.getByText(/A newer report no longer shows this/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Done\s*Pay on time$/ }));
    fireEvent.click(screen.getByRole("button", { name: /^Dismiss\s*Pay on time$/ }));
    expect(send).toHaveBeenCalledWith("PATCH", "/credit/suggestions/s", { state: "dismissed" });
    expect(screen.getByRole("alert")).toHaveTextContent("Failed");
  });
});

const policy = (id: string, over: object = {}) => ({
  id, insurer_name: `Insurer ${id}`, plan_name: null, policy_type: "term_life", number_last4: null, sum_assured: null, renewal_date: null,
  status: "active", status_label: "Active", term_end_date: null, nominee_note: "", insured: [], ...over,
});

describe("Insurance screens", () => {
  it("lists policies and one policy in full and in part", () => {
    const view = render(<PoliciesScreen items={[policy("1", { plan_name: "Plus", number_last4: "99", sum_assured: "5", renewal_date: "2027-01-01" }), policy("2")] as never} />);
    expect(screen.getByRole("link", { name: "Insurer 1, Plus" })).toBeInTheDocument();
    view.rerender(
      <PolicyScreen
        policy={policy("1", { term_end_date: "2040-01-01", renewal_date: "2027-01-01", nominee_note: "Spouse" }) as never}
        waiting={[{ label: "", kind: "pre_existing", ends_on: "2027-01-01" }, { label: "Maternity", kind: "x", ends_on: "2027-01-01" }] as never}
        premiums={<p>premiums</p>}
      />,
    );
    expect(screen.getByText("pre existing")).toBeInTheDocument();
    expect(screen.getByText("Spouse")).toBeInTheDocument();
    view.rerender(<PolicyScreen policy={policy("2") as never} waiting={[]} premiums={null} />);
    expect(screen.getByText("Not set")).toBeInTheDocument();
    view.rerender(<NewPolicyScreen form={<p>policy form</p>} />);
    heading("Add a policy");
  });

  it("adds up cover, or says it is unknown", () => {
    const line = (sum: string | null, status = "Known") => ({ sum_assured: sum, sum_assured_status: status });
    const person = (name: string, over: object) => ({ name, life: [], health: [], personal_accident: [], critical_illness: [], no_health_cover: false, no_health_cover_text: null, ...over });
    const view = render(
      <CoverScreen
        data={{
          people: [person("A", { life: [line("1"), line("2")], health: [line(null)], personal_accident: [line("1", "Unknown")], no_health_cover: true, no_health_cover_text: "No health cover" })],
          assets: [
            { label: "Car", insured: true, until: "2027-01-01" },
            { label: "Bike", insured: true, until: null },
            { label: "House", insured: false, uninsured_since: "2025-01-01" },
            { label: "Boat", insured: false, uninsured_since: null },
          ],
          targets: [
            { label: "Life", target_status: "Unknown", missing_inputs: ["income"], target_amount: null, cover: "1", difference: null },
            { label: "Health", target_status: "Known", missing_inputs: [], target_amount: "1", cover: "1", difference: "0" },
          ],
          excluded_note: "Employer cover is not counted.",
        } as never}
      />,
    );
    expect(screen.getByText("No health cover")).toBeInTheDocument();
    expect(screen.getByText("Until not set")).toBeInTheDocument();
    expect(screen.getByText("Not insured")).toBeInTheDocument();
    expect(screen.getByText(/Unknown until we have: income/)).toBeInTheDocument();
    view.rerender(<CoverScreen data={{ people: [], assets: [], targets: [], excluded_note: "" } as never} />);
    expect(screen.getByText("No targets set.")).toBeInTheDocument();
  });

  it("lists claims with who they are for", () => {
    const claim = (policy_id: string, over: object = {}) => ({ policy_id, provider_name: "", event_date: "2026-01-01", claimed_amount: "1", settled_amount: null, out_of_pocket: null, status: "filed", ...over });
    const policies = new Map([["1", policy("1", { insured: [{ name: "Asha" }, { name: null }] })], ["2", policy("2")]]) as never;
    render(<ClaimsScreen policies={policies} claims={[claim("1"), claim("2", { settled_amount: "1", out_of_pocket: "0", status: "odd" }), claim("3", { provider_name: "Clinic" }), claim("3")] as never} />);
    expect(screen.getByText("Asha")).toBeInTheDocument();
    expect(screen.getByText("Clinic")).toBeInTheDocument();
    expect(screen.getAllByText("A policy").length).toBeGreaterThan(0);
    expect(screen.getByText("odd")).toBeInTheDocument();
  });

  it("lists renewals and sharing", () => {
    render(
      <>
        <RenewalsScreen rows={[{ policy_id: "1", insurer_name: "I", renewal_date: "2027-01-01", days_left: 3 }]} />
        <SharingScreen table={<p>grants</p>} />
      </>,
    );
    expect(screen.getByText("grants")).toBeInTheDocument();
  });

  it("lists grants and removes an active one", () => {
    sendProblem = "Nope";
    render(
      <GrantTable
        names={{ p1: "Asha" }}
        grants={
          [
            { id: "g1", grantee_person_id: "p1", status: "active", areas: [{ area: "policies", access: "read" }], expires_at: "2027-01-01T00:00:00Z" },
            { id: "g2", grantee_person_id: "zz", status: "revoked", areas: [], expires_at: null },
            { id: "g3", grantee_person_id: "zz", status: "active", areas: [{ area: "claims", access: "write" }], expires_at: null },
          ] as never
        }
      />,
    );
    expect(screen.getByText("Nothing")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Nope");
    fireEvent.click(screen.getByRole("button", { name: /^Remove\s*Asha$/ }));
    expect(screen.getByRole("button", { name: /^Remove\s*access$/ })).toBeInTheDocument();
    expect(send).toHaveBeenCalledWith("POST", "/insurance/grants/g1/revoke");
  });
});

const holding = (id: string, over: object = {}) => ({
  id, kind: "stock", display_name: `H${id}`, cost: inr("1"), value: inr("2"), unvalued: false, value_date: "2026-01-01", stale: false,
  metal_item_id: null, pledged: false, ...over,
});

describe("Investments screens", () => {
  it("words kinds", () => {
    expect(kindWords("ppf")).toBe("PPF");
    expect(kindWords("odd_thing")).toBe("odd thing");
  });

  it("notes nothing when all is valued", () => {
    render(<HoldingsScreen summary={{ holdings: [holding("1")], total_cost: inr("1"), total_value: inr("2"), total_gain: inr("1"), unvalued_count: 0, label: "L" } as never} />);
    expect(screen.queryByText(/not valued yet/)).not.toBeInTheDocument();
  });

  it("compares allocation in every case", () => {
    render(
      <AllocationScreen
        editor={null}
        allocation={{
          classes: [{ asset_class: "equity", percent: "70", value: inr("1") }, { asset_class: "debt", percent: "30", value: inr("1") }],
          drift: [
            { asset_class: "equity", actual_percent: "70", target_percent: "60" },
            { asset_class: "debt", actual_percent: "30", target_percent: "30" },
            { asset_class: "gold", actual_percent: "0", target_percent: undefined },
          ],
          target: {},
          unvalued: [{}],
        } as never}
      />,
    );
    expect(screen.getByText("allocation chart")).toBeInTheDocument();
    expect(screen.getByText("+10.00%")).toBeInTheDocument();
    expect(screen.getByText("0.00%")).toBeInTheDocument();
    expect(screen.getByText(/1 holding\(s\) have no value/)).toBeInTheDocument();
  });

  it("has an empty allocation", () => {
    render(<AllocationScreen editor={null} allocation={{ classes: [], drift: [], target: {}, unvalued: [] } as never} />);
    expect(screen.getByText(/Nothing to compare yet/)).toBeInTheDocument();
  });

  it("shows returns, known or not", () => {
    const view = render(<ReturnsScreen all={{ xirr: null, xirr_reason: "Too little history", label: "Label" } as never} fy={null} />);
    expect(screen.getByText("Too little history")).toBeInTheDocument();
    view.rerender(<ReturnsScreen all={null} fy={null} />);
    expect(screen.queryByText("Label")).not.toBeInTheDocument();
  });

  it("lists SIPs that are not missed", () => {
    render(<SipsScreen thisMonth="2026-12" sips={[{ holding_name: "F", day_of_month: 1, amount: "1", months_missed: [], status: "active", instalments_made: 1 }] as never} />);
    expect(screen.getByText("Not missed")).toBeInTheDocument();
  });

  it("lists retirement accounts with and without detail", () => {
    render(
      <RetirementScreen
        accounts={[
          { display_name: "PF", scheme: "epf", tier: "1", balance: "1", as_of: "2026-01-01", contributions_this_fy: "1", maturity_or_vesting_date: "2040-01-01" },
          { display_name: "NPS", scheme: "nps", tier: null, balance: null, as_of: null, contributions_this_fy: "0", maturity_or_vesting_date: null },
        ] as never}
      />,
    );
    expect(screen.getByText("EPF, tier 1")).toBeInTheDocument();
    expect(screen.getByText("Not set")).toBeInTheDocument();
  });

  it("lists gold, pledged or not", () => {
    render(<GoldScreen today="2026-01-01" items={[holding("1", { metal_item_id: "m", pledged: true }), holding("2", { metal_item_id: "n" }), holding("3")] as never} />);
    expect(screen.getByText("Pledged")).toBeInTheDocument();
    expect(screen.getByText("Not a physical item")).toBeInTheDocument();
  });

  it("lists differences and unmatched payments", () => {
    const tx = (description: string) => ({ id: description || "t", trade_date: "2026-01-01", description, type: "sip_buy" });
    render(
      <>
        <DifferencesScreen names={new Map([["h1", "Known"]])} rows={[{ id: "1", holding_id: "h1", as_of: "2026-01-01", platform_quantity: "1", statement_quantity: "2" }, { id: "2", holding_id: "zz", as_of: "2026-01-01", platform_quantity: "1", statement_quantity: "2" }] as never} />
        <UnmatchedScreen rows={[
          { transaction: tx(""), auto_linkable: true, candidates: [{ entry_id: "e", line_no: 1 }] },
          { transaction: tx("Two"), auto_linkable: false, candidates: [{ entry_id: "e", line_no: 2 }, { entry_id: "f", line_no: 3 }] },
          { transaction: tx("None"), auto_linkable: false, candidates: [] },
        ] as never} />
        <InvestmentsFormScreen title="Import" current="/investments/import">
          <p>uploader</p>
        </InvestmentsFormScreen>
      </>,
    );
    expect(screen.getByText("A holding")).toBeInTheDocument();
    expect(screen.getByText("sip buy")).toBeInTheDocument();
    expect(screen.getByText(/2 bank lines could match/)).toBeInTheDocument();
    expect(screen.getByText("No bank line found yet.")).toBeInTheDocument();
  });

  it("shows one holding with lots", () => {
    const view = render(
      <HoldingScreen
        holding={holding("1", { stale: true }) as never}
        lots={[{ acquired_on: "2026-01-01", bonus: true, remaining_units: "1", original_units: "2", cost: "1", holding_period_days: 10 }, { acquired_on: "2025-01-01", bonus: false, remaining_units: "1", original_units: "1", cost: "1", holding_period_days: 400 }] as never}
        transactions={<p>tx</p>}
        forms={<p>forms</p>}
      />,
    );
    expect(screen.getByText("This value is out of date")).toBeInTheDocument();
    expect(screen.getByText("bonus units")).toBeInTheDocument();
    view.rerender(<HoldingScreen holding={holding("1") as never} lots={[]} transactions={null} forms={null} />);
    expect(screen.getByText(/No units are held/)).toBeInTheDocument();
  });
});
