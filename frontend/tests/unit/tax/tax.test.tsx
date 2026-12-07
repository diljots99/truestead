import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AdvanceTaxTable } from "@/components/tax/AdvanceTaxTable";
import { AisMatchList } from "@/components/tax/AisMatchList";
import { DeductionRoomBar } from "@/components/tax/DeductionRoomBar";
import { EstimateLabel } from "@/components/tax/EstimateLabel";
import { LineWithSection } from "@/components/tax/LineWithSection";
import { NoRuleSet } from "@/components/tax/NoRuleSet";
import { PackRequest } from "@/components/tax/PackRequest";
import { RegimeComparison } from "@/components/tax/RegimeComparison";
import { RuleSetReview } from "@/components/tax/RuleSetReview";
import { TaxNav } from "@/components/tax/TaxNav";
import { WhatIfPanel } from "@/components/tax/WhatIfPanel";
import {
  type AisItem,
  type Computation,
  type DeductionSection,
  type Estimate,
  type Instalment,
  type RuleSetRef,
  type TaxLine,
  approvalWords,
  currentFinancialYear,
  regimeWords,
  statusWords,
  yearLabel,
} from "@/lib/tax";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), refresh }) }));

const inr = (amount: string) => ({ amount, currency: "INR" });
const ruleSet: RuleSetRef = {
  id: "r1",
  assessment_year: "2091-92",
  version: 2,
  content_hash: "h",
  approval_state: "owner_approved",
};
const line = (over: Partial<TaxLine> = {}): TaxLine => ({
  id: "l1",
  label: "Salary",
  section: "salary",
  section_name: "Salary",
  amount: inr("1200000.00"),
  actual_to_date: null,
  projected: null,
  status: "derived",
  provisional: false,
  available: true,
  source_count: 1,
  ...over,
});
const comp = (regime: "old" | "new", tax: string): Computation => ({
  regime,
  heads: [{ head: "house_property", total: inr("0.00"), lines: [line()] }],
  gross_total_income: inr("1200000.00"),
  deductions: regime === "old" ? [line({ id: "d1", label: "PPF", section_name: "80C" })] : [],
  taxable_income: inr("1000000.00"),
  rebate: inr("0.00"),
  surcharge: inr("0.00"),
  cess: inr("0.00"),
  total_tax: inr(tax),
});
const estimate = (over: Partial<Estimate> = {}): Estimate => ({
  assessment_year: "2091-92",
  financial_year: 2090,
  label: "Estimate, not a tax return",
  rule_set: ruleSet,
  basis_date: "2090-10-01",
  provisional_reasons: [],
  needs_confirmation: [],
  flags_for_ca: [],
  old: comp("old", "90000.00"),
  new: comp("new", "80000.00"),
  comparison: { lower_regime: "new", difference: inr("10000.00") },
  paid_so_far: inr("20000.00"),
  remaining_or_refund: inr("60000.00"),
  expected_refund: false,
  ...over,
});

function respond(ok: boolean, body: unknown = {}) {
  const fetchMock = vi.fn().mockResolvedValue({ ok, json: () => Promise.resolve(body) });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
beforeEach(() => refresh.mockClear());
afterEach(() => vi.unstubAllGlobals());

describe("helpers", () => {
  it("words things plainly", () => {
    expect(regimeWords("old")).toBe("old regime");
    expect(statusWords("derived")).toBe("From your records");
    expect(statusWords("weird")).toBe("Estimate");
    expect(approvalWords("revoked")).toBe("Approval withdrawn");
    expect(approvalWords("odd")).toBe("odd");
    expect(yearLabel(2090)).toBe("2090-91");
    expect(yearLabel(2099)).toBe("2099-00");
    expect(currentFinancialYear(new Date(2090, 5, 1))).toBe(2090);
    expect(currentFinancialYear(new Date(2091, 1, 1))).toBe(2090);
  });
});

describe("labels and navigation", () => {
  it("always says it is an estimate and that nothing is filed", () => {
    const { rerender } = render(<EstimateLabel label="Estimate" ruleSet={ruleSet} />);
    expect(screen.getByText(/does not file anything/)).toBeInTheDocument();
    expect(screen.queryByText(/Worked out as of/)).toBeNull();
    rerender(
      <EstimateLabel label="Estimate" ruleSet={ruleSet} basisDate="2090-10-01" reasons={["No salary yet"]} />,
    );
    expect(screen.getByText(/Worked out as of/)).toBeInTheDocument();
    expect(screen.getByText("No salary yet")).toBeInTheDocument();
  });

  it("explains that no figures exist without approved rules", () => {
    render(<NoRuleSet />);
    expect(screen.getByRole("link", { name: "Tax rules" })).toHaveAttribute("href", "/tax/rules");
  });

  it("keeps the chosen person on every link", () => {
    const { rerender } = render(<TaxNav />);
    expect(screen.getAllByRole("link")[0]).toHaveAttribute("href", "/tax");
    rerender(<TaxNav person="p1" />);
    expect(screen.getAllByRole("link")[0]).toHaveAttribute("href", "/tax?person=p1");
  });
});

describe("the estimate", () => {
  it("shows both regimes and names the lower one in words", () => {
    render(<RegimeComparison estimate={estimate()} />);
    expect(screen.getByText(/The new regime comes out lower by/)).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Under the old regime" })).toBeInTheDocument();
    expect(screen.getAllByText("(lower tax)")).toHaveLength(1);
    expect(screen.getByText(/still to pay/)).toBeInTheDocument();
  });

  it("shows a refund and omits the paid line when nothing is known", () => {
    const { rerender } = render(<RegimeComparison estimate={estimate({ expected_refund: true })} />);
    expect(screen.getByText(/a refund of/)).toBeInTheDocument();
    rerender(
      <RegimeComparison
        estimate={estimate({
          paid_so_far: null,
          comparison: { lower_regime: "old", difference: inr("1.00") },
        })}
      />,
    );
    expect(screen.queryByText(/Paid so far/)).toBeNull();
  });

  it("shows where a line comes from, what was projected and when a regime does not allow it", () => {
    render(
      <ul>
        <LineWithSection line={line({ section_name: "", projected: inr("5000.00"), available: false })} />
      </ul>,
    );
    expect(screen.getByText(/projected for the rest of the year/)).toBeInTheDocument();
    expect(screen.getByText("Not available under this regime")).toBeInTheDocument();
    expect(screen.getByText("From your records")).toBeInTheDocument();
  });
});

describe("deductions", () => {
  const section = (over: Partial<DeductionSection> = {}): DeductionSection => ({
    section: "s",
    name: "Tax-saving investments",
    regimes: ["old"],
    limit: inr("150000.00"),
    claimed: inr("100000.00"),
    allowed: inr("100000.00"),
    excess: inr("0.00"),
    room: inr("50000.00"),
    items: [],
    ...over,
  });
  it("shows the limit used as a bar and in words", () => {
    render(<DeductionRoomBar section={section()} />);
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "67");
    expect(screen.getByText(/room left/)).toBeInTheDocument();
  });
  it("says so when there is no limit", () => {
    render(<DeductionRoomBar section={section({ limit: null, room: null })} />);
    expect(screen.queryByRole("progressbar")).toBeNull();
    expect(screen.getByText(/no limit/)).toBeInTheDocument();
    render(<DeductionRoomBar section={section({ limit: inr("0.00") })} />);
  });
});

describe("advance tax", () => {
  const inst = (over: Partial<Instalment> = {}): Instalment => ({
    id: "i1",
    sequence: 1,
    due_date: "2090-06-15",
    cumulative_percent: "15",
    cumulative_due: inr("15000.00"),
    paid: inr("0.00"),
    shortfall: inr("15000.00"),
    past_due: true,
    interest_estimate: inr("100.00"),
    obligation_ref: null,
    ...over,
  });
  it("lists instalments and adds them to the bills", async () => {
    const fetchMock = respond(true);
    render(
      <AdvanceTaxTable
        schedule={{
          applies: true,
          reason: null,
          label: "e",
          instalments: [
            inst(),
            inst({ id: "i2", past_due: false, interest_estimate: null, obligation_ref: { id: "o" } }),
          ],
        }}
        person="p"
        year={2090}
      />,
    );
    expect(screen.getByText("(date has passed)")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add these dates to your bills" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/tax/people/p/advance-tax?financial_year=2090");
  });
  it("says why a refusal happened", async () => {
    respond(false, { detail: "Not now." });
    render(
      <AdvanceTaxTable
        schedule={{ applies: true, reason: null, label: "e", instalments: [inst()] }}
        person="p"
        year={2090}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Add these dates to your bills" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Not now.");
  });
  it("notes when the dates are already on the bills, and when advance tax does not apply", () => {
    const { rerender } = render(
      <AdvanceTaxTable
        schedule={{
          applies: true,
          reason: null,
          label: "e",
          instalments: [inst({ obligation_ref: { id: "o" } })],
        }}
        person="p"
        year={2090}
      />,
    );
    expect(screen.getByText("These dates are on your bills.")).toBeInTheDocument();
    rerender(
      <AdvanceTaxTable
        schedule={{ applies: false, reason: "Under the limit.", label: "e", instalments: [] }}
        person="p"
        year={2090}
      />,
    );
    expect(screen.getByText("Under the limit.")).toBeInTheDocument();
    rerender(
      <AdvanceTaxTable
        schedule={{ applies: false, reason: null, label: "e", instalments: [] }}
        person="p"
        year={2090}
      />,
    );
    expect(screen.getByText(/does not apply/)).toBeInTheDocument();
  });
});

describe("AIS", () => {
  const item = (over: Partial<AisItem> = {}): AisItem => ({
    id: "a1",
    category: "interest",
    source_name: "Bank A",
    reported_amount: inr("1000.00"),
    platform_amount: inr("900.00"),
    match_status: "differs",
    suggestion: "Check the second account.",
    explained: false,
    note: null,
    ...over,
  });
  it("says when nothing was read", () => {
    render(<AisMatchList items={[]} />);
    expect(screen.getByText("Nothing was read from this document.")).toBeInTheDocument();
  });
  it("explains a difference, and reopens an explained one", async () => {
    const fetchMock = respond(true);
    const { rerender } = render(
      <AisMatchList
        items={[
          item(),
          item({ id: "a2", match_status: "matched", suggestion: null, platform_amount: inr("1000.00") }),
        ]}
      />,
    );
    expect(screen.getByText("Matches your records")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("How do you explain this?"), "sold early");
    await userEvent.click(screen.getByRole("button", { name: "Mark as explained" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ state: "explained", note: "sold early" });
    rerender(
      <AisMatchList
        items={[
          item({
            explained: true,
            note: "sold early",
            match_status: "missing_in_platform",
            platform_amount: null,
          }),
        ]}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Reopen" }));
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ state: "reopened" });
  });
  it("shows a refusal", async () => {
    respond(false, { detail: "Say how you explained it." });
    render(<AisMatchList items={[item()]} />);
    await userEvent.click(screen.getByRole("button", { name: "Mark as explained" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Say how you explained it.");
  });
});

describe("what if", () => {
  const sections = [{ id: "s_invest", name: "Tax-saving investments" }];
  const result = {
    scenario_label: "Scenario, not a plan",
    regimes: [
      {
        regime: "old",
        base_tax: inr("100.00"),
        scenario_tax: inr("80.00"),
        change: inr("-20.00"),
        unavailable_items: [],
      },
      {
        regime: "new",
        base_tax: inr("90.00"),
        scenario_tax: inr("90.00"),
        change: inr("0.00"),
        unavailable_items: ["ELSS"],
      },
    ],
    lower_regime_base: "new",
    lower_regime_scenario: "old",
    lower_regime_changed: true,
    no_benefit: [{ label: "ELSS", amount: inr("5.00"), reason: "Limit already used." }],
  };
  it("works out a scenario and says nothing is saved", async () => {
    const fetchMock = respond(true, result);
    render(<WhatIfPanel person="p" year={2090} sections={sections} />);
    await userEvent.type(screen.getByLabelText("Amount in rupees"), "50,000");
    await userEvent.click(screen.getByRole("button", { name: "Work it out" }));
    expect(await screen.findByText("Scenario, not a plan")).toBeInTheDocument();
    expect(screen.getByText(/instead of the/)).toBeInTheDocument();
    expect(screen.getByText(/Not available here: ELSS/)).toBeInTheDocument();
    expect(screen.getByText(/Limit already used/)).toBeInTheDocument();
    expect(JSON.parse(fetchMock.mock.calls[0][1].body).items[0]).toEqual({
      kind: "deduction",
      section: "s_invest",
      amount: { amount: "50000.00", currency: "INR" },
    });
  });
  it("lets you pick another section", async () => {
    const fetchMock = respond(true, { ...result, no_benefit: [] });
    render(
      <WhatIfPanel
        person="p"
        year={2090}
        sections={[...sections, { id: "s_health", name: "Health insurance" }]}
      />,
    );
    await userEvent.selectOptions(screen.getByLabelText("Section"), "s_health");
    await userEvent.type(screen.getByLabelText("Amount in rupees"), "5");
    await userEvent.click(screen.getByRole("button", { name: "Work it out" }));
    await screen.findByText("Scenario, not a plan");
    expect(JSON.parse(fetchMock.mock.calls[0][1].body).items[0].section).toBe("s_health");
  });
  it("sends extra income without a section and hides the unchanged line", async () => {
    const fetchMock = respond(true, { ...result, lower_regime_changed: false, no_benefit: [] });
    render(<WhatIfPanel person="p" year={2090} sections={sections} />);
    await userEvent.selectOptions(screen.getByLabelText("What would you add?"), "income");
    expect(screen.queryByLabelText("Section")).toBeNull();
    await userEvent.type(screen.getByLabelText("Amount in rupees"), "1000");
    await userEvent.click(screen.getByRole("button", { name: "Work it out" }));
    await screen.findByText("Scenario, not a plan");
    expect(JSON.parse(fetchMock.mock.calls[0][1].body).items[0].section).toBeNull();
    expect(screen.queryByText(/instead of the/)).toBeNull();
  });
  it("asks for a usable amount and shows a refusal", async () => {
    render(<WhatIfPanel person="p" year={2090} sections={[]} />);
    await userEvent.click(screen.getByRole("button", { name: "Work it out" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Enter the amount as a number");
    respond(false, { detail: "No approved rules." });
    await userEvent.selectOptions(screen.getByLabelText("What would you add?"), "exemption");
    await userEvent.type(screen.getByLabelText("Amount in rupees"), "10");
    await userEvent.click(screen.getByRole("button", { name: "Work it out" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("No approved rules."));
  });
  it("falls back to plain words when the refusal has no detail", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: false, json: () => Promise.reject(new Error("x")) }),
    );
    render(<WhatIfPanel person="p" year={2090} sections={sections} />);
    await userEvent.type(screen.getByLabelText("Amount in rupees"), "10");
    await userEvent.click(screen.getByRole("button", { name: "Work it out" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't work that out");
  });
});

describe("rules", () => {
  const version = (over = {}) => ({
    ...ruleSet,
    published_at: "2090-04-01T00:00:00Z",
    change_summary: "First version",
    approved_at: null,
    ca_verifications: [{ id: "c1", verifier_name: "A. Rao", verified_on: "2090-05-01" }],
    ...over,
  });
  const draft = (over = {}) => ({
    id: "d1",
    assessment_year: 2091,
    status: "checked_passed",
    schema_errors: [],
    rules_without_source: [],
    examples: [{ name: "Example 1", passed: true }],
    ...over,
  });
  it("lets the owner approve a draft whose checks passed", async () => {
    const fetchMock = respond(true);
    render(<RuleSetReview versions={[version()]} drafts={[draft()]} owner />);
    expect(screen.getByText(/Verified by A. Rao/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("What changed?"), "limit raised");
    await userEvent.click(screen.getByRole("button", { name: "Approve these rules" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/tax/rule-set-drafts/d1/approve");
  });
  it("shows what failed, and offers no approval for a failed draft or to a member", () => {
    render(
      <RuleSetReview
        versions={[]}
        drafts={[
          draft({
            status: "checked_failed",
            schema_errors: ["bad slab"],
            rules_without_source: ["advance_tax"],
            examples: [{ name: "E", passed: false }],
          }),
        ]}
        owner
      />,
    );
    expect(screen.getByText("bad slab")).toBeInTheDocument();
    expect(screen.getByText(/does not match the worked example/)).toBeInTheDocument();
    expect(screen.getByText("No rules have been published yet.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve these rules" })).toBeNull();
    render(<RuleSetReview versions={[version()]} drafts={[draft()]} owner={false} />);
    expect(screen.queryByRole("button", { name: "Withdraw approval" })).toBeNull();
  });
  it("shows no drafts section when there are none", () => {
    render(<RuleSetReview versions={[version()]} drafts={[]} owner />);
    expect(screen.queryByText("Drafts waiting for review")).toBeNull();
  });
  it("withdraws an approval, and shows why a step was refused", async () => {
    respond(false, { detail: "Sign in again first." });
    render(
      <RuleSetReview
        versions={[version(), version({ id: "r2", approval_state: "revoked" })]}
        drafts={[draft()]}
        owner
      />,
    );
    expect(screen.getAllByRole("button", { name: "Withdraw approval" })).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: "Withdraw approval" }));
    expect(await screen.findAllByRole("alert")).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: "Approve these rules" }));
    await waitFor(() => expect(screen.getAllByRole("alert")).toHaveLength(2));
  });
});

describe("pack", () => {
  it("asks for the pack and shows a refusal", async () => {
    const fetchMock = respond(false, { detail: "Sign in again first." });
    render(<PackRequest person="p" year={2090} />);
    await userEvent.click(screen.getByRole("button", { name: "Make the pack" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Sign in again first.");
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/tax/people/p/packs");
  });
  it("refreshes on success", async () => {
    respond(true);
    render(<PackRequest person="p" year={2090} />);
    await userEvent.click(screen.getByRole("button", { name: "Make the pack" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
  });
});
