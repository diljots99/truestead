import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh }), usePathname: () => "/" }));
const f05 = vi.fn();
vi.mock("@/lib/f05", async (original) => ({
  ...(await original<typeof import("@/lib/f05")>()),
  f05: (...args: unknown[]) => f05(...args),
}));
const send = vi.fn();
let sendProblem: string | null = null;
vi.mock("@/lib/useSend", () => ({ useSend: () => ({ send, problem: sendProblem }) }));

vi.mock("@/components/forecast/FlagCard", () => ({ FlagCard: ({ flag }: { flag: { account_id: string } }) => <p>flag {flag.account_id}</p> }));
vi.mock("@/components/forecast/ForecastForms", () => ({
  MinimumEditor: ({ accountName }: { accountName: string }) => <p>minimum {accountName}</p>,
  PlannedItemForm: () => <p>planned form</p>,
  ScenarioCreate: () => <p>scenario form</p>,
}));
vi.mock("@/components/forecast/ProjectionChart", () => ({ ProjectionChart: () => <p>chart</p> }));
vi.mock("@/components/forecast/ProjectionLabel", () => ({ ProjectionLabel: () => <p>projection</p> }));
vi.mock("@/components/forecast/RangeText", () => ({ RangeText: () => <span>range</span> }));
vi.mock("@/components/forecast/RefreshButton", () => ({ RefreshButton: () => <button>refresh forecast</button> }));
vi.mock("@/components/forecast/StaleRunAlert", () => ({ StaleRunAlert: () => null }));
vi.mock("@/components/forecast/PositionCard", () => ({ PositionCard: () => <p>position card</p> }));
vi.mock("@/components/forecast/YearEndSavingsCard", () => ({ YearEndSavingsCard: () => <p>year card</p> }));
vi.mock("@/components/tax/AisMatchList", () => ({ AisMatchList: () => <p>match list</p> }));
vi.mock("@/components/tax/DeductionRoomBar", () => ({ DeductionRoomBar: () => <p>room bar</p> }));
vi.mock("@/components/tax/EstimateLabel", () => ({ EstimateLabel: () => <p>estimate label</p> }));
vi.mock("@/components/tax/PackRequest", () => ({ PackRequest: () => <p>pack request</p> }));
vi.mock("@/components/tax/RegimeComparison", () => ({ RegimeComparison: () => <p>regimes</p> }));
vi.mock("@/components/tax/RuleSetReview", () => ({ RuleSetReview: () => <p>rule review</p> }));
vi.mock("@/components/tax/WhatIfPanel", () => ({ WhatIfPanel: () => <p>what if panel</p> }));
vi.mock("@/components/goals/OverviewHeader", () => ({ OverviewHeader: () => <p>goal overview</p> }));
vi.mock("@/components/goals/GoalProgress", () => ({ GoalProgress: ({ goal }: { goal: { name: string } }) => <p>progress {goal.name}</p> }));
for (const name of ["AssumptionsPanel", "CapacityBreakdown", "Evaluator", "LoanCostTable", "PlanView"]) {
  vi.doMock(`@/components/optimizer/${name}`, () => ({ [name]: () => <p>{name}</p> }));
}
vi.mock("@/components/optimizer/SettingsForms", () => ({ RankingSettings: () => <p>ranking</p>, TaxInputForm: () => <p>tax input</p> }));
vi.mock("@/components/budgets/BudgetMeter", () => ({ BudgetMeter: ({ label }: { label: string }) => <p>meter {label}</p> }));

import { BudgetsOverview } from "@/components/budgets/BudgetsOverview";
import { RatesForm } from "@/components/goals/RatesForm";
import { ReorderList } from "@/components/goals/ReorderList";
import { BudgetCard } from "@/components/plan/BudgetCard";
import { BudgetDetailBody } from "@/components/plan/BudgetDetailBody";
import { DisposableBody } from "@/components/plan/DisposableBody";
import {
  AccuracyBody,
  AssumptionsBody,
  FlagsBody,
  ForecastOverviewBody,
  ItemsBody,
  ScenarioCompareBody,
  ScenariosBody,
} from "@/components/plan/ForecastBodies";
import { GoalDetailHead } from "@/components/plan/GoalDetailHead";
import { GoalCard, GoalsBody } from "@/components/plan/GoalsBody";
import { Amt, EstimateChip, PlanToolbar, TitleWithChip } from "@/components/plan/PlanParts";
import { AisBody, AisEmptyBody, DeductionsBody, PackBody, RulesBody, TaxOverviewBody, WhatIfBody } from "@/components/plan/TaxBodies";
import { AdvanceTaxTable } from "@/components/tax/AdvanceTaxTable";

const { OptimizerBody, PlanBody, PrepaySettingsBody, rankLoans } = await import("@/components/plan/OptimizerBodies");
const { AnalysisList } = await import("@/components/optimizer/AnalysisList");

const inr = (amount: string) => ({ amount, currency: "INR" });

beforeEach(() => {
  push.mockReset();
  refresh.mockReset();
  f05.mockReset();
  send.mockReset();
  sendProblem = null;
});

const budget = { id: "b1", category_id: "c1", plan: "0.00", actual: "5.00", remaining: "-5.00", carry_in: "0.00", over: false, percent: "0", warn_percent: 80, over_percent: 100 };

describe("Budgets", () => {
  it("shows a card with what is left when there is no plan", () => {
    render(<BudgetCard label="Food" row={budget} />);
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "0");
    expect(screen.getByText(/left/)).toBeInTheDocument();
  });

  it("lists what counts toward a budget", () => {
    render(<BudgetDetailBody label="Food" row={{ ...budget, plan: "10.00", over: true }} transactions={[{ entry_id: "e1", date: "2026-04-02", description: "Tea", amount: "5.00" }] as never} />);
    expect(screen.getByRole("link", { name: "Tea" })).toHaveAttribute("href", "/entries/e1");
  });

  it("shows the new design header and cards", () => {
    render(
      <BudgetsOverview
        newDesign
        scope="household"
        categories={[{ category_id: "c1", name: "Food" }] as never}
        data={{ period_start: "2026-04-01", period_end: "2026-04-30", budgets: [budget], unbudgeted: [], uncategorised: null }}
      />,
    );
    expect(screen.getByText("April 2026")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Food" })).toBeInTheDocument();
  });
});

describe("Disposable income", () => {
  it("switches view and notes planned investing", () => {
    const range = { expected: inr("1.00"), low: inr("1.00"), high: inr("1.00") };
    const month = (planned: unknown[]) => ({ month: "2026-04-01", income: range, committed: { total: inr("1.00") }, disposable_income: range, planned_investing: planned }) as never;
    const view = render(<DisposableBody months={[month([{}])]} view="actual_month" />);
    expect(screen.getByText(/Planned investing is not counted/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Show yearly payments"), { target: { value: "monthly_equivalent" } });
    expect(push).toHaveBeenCalledWith("/forecast/disposable-income?view=monthly_equivalent");
    view.rerender(<DisposableBody months={[month([])]} view="actual_month" />);
    expect(screen.queryByText(/Planned investing/)).not.toBeInTheDocument();
  });
});

const flag = { account_id: "a1", first_breach_date: "2026-05-01", lowest_balance: inr("-1.00"), cause: { name: "Rent" }, suggestion: { text: "Move money" } } as never;

describe("Forecast", () => {
  const overview = {
    warnings: [{ code: "w", account_id: "a1", text: "Watch out" }],
    flags: [flag],
    horizons: [{ key: "1m", date: "2026-05-01" }],
  } as never;

  it("shows the overview with and without extras", () => {
    const view = render(<ForecastOverviewBody overview={overview} points={[]} position={{} as never} year={{} as never} />);
    expect(screen.getByText("flag a1")).toBeInTheDocument();
    expect(screen.getByText("position card")).toBeInTheDocument();
    expect(screen.getByText("year card")).toBeInTheDocument();
    view.rerender(<ForecastOverviewBody overview={{ warnings: [], flags: [], horizons: [] } as never} points={[]} position={null} year={null} />);
    expect(screen.getByText("No shortfalls are projected")).toBeInTheDocument();
  });

  it("lists expected items, in and out", () => {
    const item = (direction: string) => ({ date: "2026-05-01", direction, name: direction, amount: {}, exactness: "estimated", source_kind: "planned_item" });
    render(<ItemsBody items={[item("in"), item("out")] as never} accounts={[]} />);
    expect(screen.getByText("In: in")).toBeInTheDocument();
    expect(screen.getByText("Out: out")).toBeInTheDocument();
  });

  it("lists assumptions, dated or not, known kind or not", () => {
    render(
      <AssumptionsBody assumptions={[{ text: "a", kind: "balance", as_of: "2026-04-01" }, { text: "b", kind: "odd", as_of: "2026-04-01" }, { text: "c", kind: "income" }, { text: "d", kind: "odder" }] as never}>
        <p>more</p>
      </AssumptionsBody>,
    );
    expect(screen.getByText("Money coming in")).toBeInTheDocument();
    expect(screen.getByText("odder")).toBeInTheDocument();
    expect(screen.getByText(/^odd, as of/)).toBeInTheDocument();
  });

  it("names accounts in shortfalls and offers minimums", () => {
    const view = render(
      <FlagsBody flags={[flag, { ...(flag as object), account_id: "zz", suggestion: null } as never]} accounts={[{ id: "a1", name: "Savings" }]} names={new Map([["a1", "Savings"]])}>
        <p>kid</p>
      </FlagsBody>,
    );
    expect(screen.getByText("An account")).toBeInTheDocument();
    expect(screen.getByText("Rent. Move money")).toBeInTheDocument();
    expect(screen.getByText("minimum Savings")).toBeInTheDocument();
    view.rerender(<FlagsBody flags={[]} accounts={[]} names={new Map()} />);
    expect(screen.getByText("No accounts yet.")).toBeInTheDocument();
  });

  it("lists scenarios with and without a note", () => {
    render(<ScenariosBody scenarios={[{ id: "s1", name: "One", note: "raise" }, { id: "s2", name: "Two", note: null }]} />);
    expect(screen.getByText("raise")).toBeInTheDocument();
    expect(screen.getByText("Open it to see what it changes")).toBeInTheDocument();
  });

  it("compares a scenario with the forecast", () => {
    const horizons = [{ key: "1m", base: {}, scenario: {}, difference: inr("1.00") }];
    const view = render(
      <ScenarioCompareBody comparison={{ not_applying: [{}], horizons, new_flags: [flag], cleared_flags: [flag] } as never}>
        <p>kid</p>
      </ScenarioCompareBody>,
    );
    expect(screen.getByText("Some changes no longer apply")).toBeInTheDocument();
    expect(screen.getByText(/It would clear 1/)).toBeInTheDocument();
    view.rerender(<ScenarioCompareBody comparison={{ not_applying: [], horizons: [], new_flags: [], cleared_flags: [] } as never} />);
    expect(screen.getByText("None")).toBeInTheDocument();
  });

  it("words accuracy with and without enough history", () => {
    const record = (status: string, within: boolean, actual: unknown, reason: string | null) =>
      ({ made_on: "2026-01-01", due_on: "2026-02-01", projected: { expected: inr("1.00") }, actual, status, within_range: within, reason }) as never;
    const view = render(
      <AccuracyBody
        summary={{ enough_history: true, typical_error: inr("2.00"), within_range_share: "0.5", comparisons: 9 } as never}
        records={[record("measured", true, inr("1.00"), null), record("measured", false, inr("1.00"), null), record("pending", false, null, null), record("x", false, null, "gone"), record("x", false, null, null)]}
      />,
    );
    for (const text of ["Within range", "Outside the range", "Waiting", "Could not be measured: gone", "Could not be measured: no data"])
      expect(screen.getByText(text)).toBeInTheDocument();
    view.rerender(<AccuracyBody summary={{ enough_history: false, comparisons: 1, message: "Too early" } as never} records={[]} />);
    expect(screen.getByText(/Too early/)).toBeInTheDocument();
    view.rerender(<AccuracyBody summary={{ enough_history: false, comparisons: 1 } as never} records={[]} />);
    expect(screen.getByText(/Not enough history yet/)).toBeInTheDocument();
  });
});

const goal = (over: object = {}) =>
  ({
    id: "g1", name: "Car", status: "active", priority: 1, visible_progress: true, target_date: null, closed_on: null,
    effective_target: inr("10.00"), status_estimate: null,
    progress_summary: { counted: inr("1.00"), percent: null, no_money_linked: false },
    ...over,
  }) as never;

describe("Goals", () => {
  it("words each state of a goal card", () => {
    const view = render(<GoalCard goal={goal()} />);
    expect(screen.getByText("No target amount yet")).toBeInTheDocument();
    view.rerender(<GoalCard goal={goal({ progress_summary: { counted: inr("1.00"), percent: "10", no_money_linked: false }, target_date: "2027-01-01", status_estimate: { status: "on_track" } })} />);
    expect(screen.getByText("10% saved")).toBeInTheDocument();
    view.rerender(<GoalCard goal={goal({ progress_summary: { no_money_linked: true } })} />);
    expect(screen.getByText(/No money linked yet/)).toBeInTheDocument();
    view.rerender(<GoalCard goal={goal({ visible_progress: false, status: "achieved", closed_on: "2026-01-01" })} />);
    expect(screen.getByText(/^Reached on/)).toBeInTheDocument();
    view.rerender(<GoalCard goal={goal({ progress_summary: null, status: "spent" })} />);
    expect(screen.getByText("Spent")).toBeInTheDocument();
    view.rerender(<GoalCard goal={goal({ status: "closed" })} />);
    expect(screen.getByText("Closed")).toBeInTheDocument();
  });

  it("shows an empty list and several goals to order", () => {
    const view = render(<GoalsBody goals={[]} overview={{} as never} />);
    expect(screen.getByText("goal overview")).toBeInTheDocument();
    expect(screen.getByText("No goals yet")).toBeInTheDocument();
    view.rerender(<GoalsBody goals={[goal(), goal({ id: "g2", name: "Home" })]} overview={null} />);
    expect(screen.getByText("Order of goals")).toBeInTheDocument();
  });

  it("moves a goal and says so only when it worked", async () => {
    const user = userEvent.setup();
    send.mockResolvedValueOnce(false).mockResolvedValue(true);
    sendProblem = "No";
    render(<ReorderList goals={[goal(), goal({ id: "g2", name: "Home" })]} canReorder />);
    expect(screen.getByText("progress Car")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Move Car down" }));
    expect(screen.getByRole("status")).toHaveTextContent("");
    await user.click(screen.getByRole("button", { name: "Move Car down" }));
    expect(screen.getByRole("status")).toHaveTextContent("Car moved down.");
    await user.click(screen.getByRole("button", { name: "Move Home up" }));
    expect(screen.getByRole("status")).toHaveTextContent("Home moved up.");
  });

  it("heads a goal with its figures", () => {
    const progress = { counted: inr("1.00"), percent: "25", target: { effective: inr("4.00") } } as never;
    const view = render(<GoalDetailHead goal={goal({ status_estimate: { status: "on_track" }, target_date: "2027-01-01" })} progress={progress} />);
    expect(screen.getByText("25% saved")).toBeInTheDocument();
    view.rerender(<GoalDetailHead goal={goal()} progress={{ ...(progress as object), percent: null } as never} />);
    expect(screen.getByText("Not estimated")).toBeInTheDocument();
    expect(screen.getByText("No target date")).toBeInTheDocument();
    view.rerender(<GoalDetailHead goal={goal()} progress={null} />);
    expect(screen.getByText(/Only your own contributions/)).toBeInTheDocument();
  });

  it("saves rate assumptions after checking them", async () => {
    const settings = {
      rates: [{ asset_type: "equity", annual_rate: "0.10" }, { asset_type: "odd", annual_rate: "0.05" }],
      default_emergency_months: 6, average_window_months: 3, min_history_months: 3, note: "Planning only",
    };
    send.mockResolvedValue(true);
    const view = render(<RatesForm settings={settings} canEdit newDesign />);
    expect(screen.getByText("Expected yearly return (%): odd")).toBeInTheDocument();
    const [equity, odd] = screen.getAllByRole("textbox");
    fireEvent.change(odd, { target: { value: "abc" } });
    fireEvent.submit(equity.closest("form")!);
    expect(await screen.findByText(/Write odd as a percent/)).toBeInTheDocument();
    fireEvent.change(odd, { target: { value: "5" } });
    fireEvent.change(equity, { target: { value: "x" } });
    fireEvent.submit(equity.closest("form")!);
    expect(await screen.findByText(/Write Shares and equity funds/)).toBeInTheDocument();
    fireEvent.change(equity, { target: { value: "8" } });
    fireEvent.submit(equity.closest("form")!);
    await waitFor(() => expect(send).toHaveBeenCalled());
    sendProblem = "Server said no";
    view.rerender(<RatesForm settings={settings} canEdit={false} />);
    expect(screen.getByText("Server said no")).toBeInTheDocument();
    expect(screen.getByText("odd: yearly growth, in percent")).toBeInTheDocument();
    expect(screen.getByText(/Only the household owner/)).toBeInTheDocument();
  });

  it("has the small plan parts", () => {
    render(
      <PlanToolbar>
        <EstimateChip />
        <TitleWithChip title="T" chip="chip" />
        <Amt value={null} />
      </PlanToolbar>,
    );
    expect(screen.getByText("Estimate")).toBeInTheDocument();
  });
});

const loan = (loan_id: string, effective_rate: string | null) => ({ loan_id, label: loan_id, nominal_rate: effective_rate, effective_rate });

describe("Prepayment", () => {
  it("ranks more than ten loans and leaves unknown rates out", () => {
    const loans = [...Array.from({ length: 11 }, (_, i) => loan(`l${i}`, String(20 - i))), loan("u", null)];
    const order = rankLoans(loans as never);
    expect(order.get("l0")).toBe("First");
    expect(order.get("l10")).toBe("11th");
    expect(order.has("u")).toBe(false);
  });

  const costs = { loan_costs: [loan("l1", "8"), loan("l2", null)], assumptions: [], disclaimer: "d" } as never;

  it("shows what is safe to prepay, or Unknown", () => {
    const view = render(<OptimizerBody capacity={{ unknown_parts: [], capacity: inr("5.00"), emergency_target: inr("1.00") } as never} costs={costs} />);
    expect(screen.getByText("Evaluator")).toBeInTheDocument();
    view.rerender(<OptimizerBody capacity={{ unknown_parts: ["x"], capacity: inr("5.00") } as never} costs={costs} />);
    expect(screen.getByText("Some figures are missing")).toBeInTheDocument();
  });

  it("has the settings and one plan", () => {
    render(
      <>
        <PrepaySettingsBody ranking={[]} personId="p" assessmentYear="2027" />
        <PlanBody plan={{} as never} nameOf={(id) => id} />
      </>,
    );
    expect(screen.getByText("ranking")).toBeInTheDocument();
    expect(screen.getByText("PlanView")).toBeInTheDocument();
  });

  const analyses = [{ id: "a1", title: "Plan A", mode: "lump_sum", as_of: "2026-04-01" }] as never;

  it("compares a saved analysis with today", async () => {
    const user = userEvent.setup();
    const saved = { capacity: { capacity: inr("1.00") } };
    const data = (engine: boolean, changed: unknown[]) => ({ ok: true, json: async () => ({ engine_changed: engine, changed_inputs: changed, saved, current: saved }) });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ ok: false, json: async () => Promise.reject(new Error("x")) })
      .mockResolvedValueOnce(data(true, [{ field: "f", loan_id: "l", explanation: "Rate moved" }]))
      .mockResolvedValueOnce(data(false, []));
    vi.stubGlobal("fetch", fetchMock);
    render(<AnalysisList analyses={analyses} />);
    const button = screen.getByRole("button", { name: "Compare with today" });
    await user.click(button);
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't redo that comparison");
    await user.click(button);
    expect(await screen.findByText("Rate moved")).toBeInTheDocument();
    expect(screen.getByText(/has changed since you saved it/)).toBeInTheDocument();
    await user.click(button);
    expect(await screen.findByText("Nothing it was based on has changed.")).toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it("lists analyses as a table in the new design", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, json: async () => ({ detail: "Gone" }) }));
    render(<AnalysisList analyses={analyses} newDesign />);
    await userEvent.click(screen.getByRole("button", { name: /Compare with today/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Gone");
    vi.unstubAllGlobals();
  });
});

describe("Tax", () => {
  const estimate = (over: object = {}) =>
    ({
      label: "l", rule_set: { assessment_year: "2027" }, basis_date: "2026-04-01", provisional_reasons: [], needs_confirmation: [], flags_for_ca: [],
      comparison: { lower_regime: "old", difference: inr("1.00") },
      old: { total_tax: inr("1.00"), deductions: [] }, new: { total_tax: inr("2.00"), gross_total_income: inr("3.00") },
      expected_refund: false, paid_so_far: null, remaining_or_refund: inr("1.00"),
      ...over,
    }) as never;

  it("shows the overview in both directions", () => {
    const view = render(<TaxOverviewBody estimate={estimate()} />);
    expect(screen.getByText("No tax paid is recorded yet")).toBeInTheDocument();
    expect(screen.getByText("Still to pay")).toBeInTheDocument();
    view.rerender(
      <TaxOverviewBody
        estimate={estimate({
          comparison: { lower_regime: "new", difference: inr("1.00") }, expected_refund: true, paid_so_far: inr("5.00"),
          needs_confirmation: [{ message: "Confirm rent" }], flags_for_ca: [{ message: "Ask about gains" }],
        })}
      />,
    );
    expect(screen.getByText("Refund expected")).toBeInTheDocument();
    expect(screen.getByText("Confirm rent")).toBeInTheDocument();
    expect(screen.getByText("Ask about gains")).toBeInTheDocument();
  });

  it("lists deductions and AIS lines", () => {
    render(
      <>
        <DeductionsBody sections={[{ section: "80C", name: "80C", items: [{ label: "PF", amount: inr("1.00"), state: "needs_confirmation" }, { label: "LIC", amount: inr("1.00"), state: "confirmed" }] }] as never} />
        <AisBody items={[{ source_name: "Bank", match_status: "matched", reported_amount: inr("1.00"), platform_amount: inr("1.00") }] as never} />
        <AisEmptyBody />
        <WhatIfBody person="p" year={2026} sections={[]} />
      </>,
    );
    expect(screen.queryByText("match list")).not.toBeInTheDocument();
    expect(screen.getByText("room bar")).toBeInTheDocument();
    expect(screen.getByText("what if panel")).toBeInTheDocument();
  });

  it("offers to explain AIS lines that differ", () => {
    render(<AisBody items={[{ source_name: "Bank", match_status: "differs", reported_amount: inr("1.00"), platform_amount: null }] as never} />);
    expect(screen.getByText("match list")).toBeInTheDocument();
  });

  it("summarises what goes into the pack", () => {
    const view = render(<PackBody person="p" year={2026} estimate={estimate()} />);
    expect(screen.getAllByText("Ready")).toHaveLength(2);
    expect(screen.getByText("None")).toBeInTheDocument();
    view.rerender(<PackBody person="p" year={2026} estimate={estimate({ provisional_reasons: ["x"], needs_confirmation: [{}], flags_for_ca: [{}, {}] })} />);
    expect(screen.getByText("Provisional")).toBeInTheDocument();
    expect(screen.getByText("1 to confirm")).toBeInTheDocument();
    expect(screen.getByText("2 items")).toBeInTheDocument();
    view.rerender(<PackBody person="p" year={2026} estimate={null} />);
    expect(screen.getByText(/The contents show once/)).toBeInTheDocument();
  });

  it("lists drafts and published rules", () => {
    render(
      <RulesBody
        owner
        drafts={[{ assessment_year: "2027", status: "checked_passed" }, { assessment_year: "2027", status: "checked_failed" }] as never}
        versions={[{ version: 2, assessment_year: "2027", approval_state: "approved", published_at: "2026-04-01T00:00:00Z" }] as never}
      />,
    );
    expect(screen.getByText("Draft waiting for review")).toBeInTheDocument();
    expect(screen.getByText("checked failed")).toBeInTheDocument();
    expect(within(screen.getByRole("table")).getByText("Rules, version 2")).toBeInTheDocument();
  });

  const schedule = (unlinked: boolean) =>
    ({
      applies: true,
      instalments: [
        { id: "1", due_date: "2026-06-15", past_due: true, cumulative_percent: 15, cumulative_due: inr("1.00"), paid: inr("0.00"), shortfall: inr("1.00"), interest_estimate: inr("0.00"), obligation_ref: unlinked ? null : "o" },
        { id: "2", due_date: "2026-09-15", past_due: false, cumulative_percent: 45, cumulative_due: inr("2.00"), paid: inr("0.00"), shortfall: inr("2.00"), interest_estimate: inr("0.00"), obligation_ref: "o" },
      ],
    }) as never;

  it("shows the instalments and adds them to bills", async () => {
    const user = userEvent.setup();
    sendProblem = "Could not add";
    render(<AdvanceTaxTable schedule={schedule(true)} person="p" year={2026} newDesign />);
    expect(screen.getByText(/date has passed/)).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Could not add");
    await user.click(screen.getByRole("button", { name: "Add these dates to your bills" }));
    expect(send).toHaveBeenCalledWith("POST", "/tax/people/p/advance-tax?financial_year=2026", {});
  });

  it("has the old table and says when dates are on your bills or tax does not apply", () => {
    const view = render(<AdvanceTaxTable schedule={schedule(false)} person="p" year={2026} />);
    expect(screen.getByText("These dates are on your bills.")).toBeInTheDocument();
    expect(screen.getByText("(date has passed)")).toBeInTheDocument();
    view.rerender(<AdvanceTaxTable schedule={{ applies: false, reason: "Too small", instalments: [] } as never} person="p" year={2026} />);
    expect(screen.getByText("Too small")).toBeInTheDocument();
    view.rerender(<AdvanceTaxTable schedule={{ applies: false, instalments: [] } as never} person="p" year={2026} />);
    expect(screen.getByText("Advance tax does not apply to this estimate.")).toBeInTheDocument();
  });
});
