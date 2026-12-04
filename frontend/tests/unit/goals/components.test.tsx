import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AssumptionsList } from "@/components/goals/AssumptionsList";
import { CloseGoal } from "@/components/goals/CloseGoal";
import { ContributionTable } from "@/components/goals/ContributionTable";
import { EarmarkDialog } from "@/components/goals/EarmarkDialog";
import { EmergencyFundMethod, type EmergencyMethod } from "@/components/goals/EmergencyFundMethod";
import { FactBadge } from "@/components/goals/FactBadge";
import { FreeBalanceNote } from "@/components/goals/FreeBalanceNote";
import { GoalForm } from "@/components/goals/GoalForm";
import { GoalProgress } from "@/components/goals/GoalProgress";
import { GoalTabs, type GoalDetail } from "@/components/goals/GoalTabs";
import { OverviewHeader } from "@/components/goals/OverviewHeader";
import { ProjectionCard } from "@/components/goals/ProjectionCard";
import { RatesForm } from "@/components/goals/RatesForm";
import { ReorderList } from "@/components/goals/ReorderList";
import { SourceTable } from "@/components/goals/SourceTable";

import { goal, progress, projection, source } from "./fixtures";

const refresh = vi.fn();
const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push }) }));
vi.mock("@/lib/api/client", () => ({ csrfToken: () => "token" }));

const money = (amount: string) => ({ amount, currency: "INR" });
let fetchMock: ReturnType<typeof vi.fn>;

function reply(ok: boolean, body: unknown = {}) {
  fetchMock.mockResolvedValue({ ok, json: async () => body });
}

beforeEach(() => {
  refresh.mockClear();
  push.mockClear();
  fetchMock = vi.fn();
  reply(true);
  vi.stubGlobal("fetch", fetchMock);
  vi.stubGlobal("crypto", { randomUUID: () => "key" });
});

const lastBody = () => JSON.parse(fetchMock.mock.calls.at(-1)?.[1].body as string);

describe("GoalProgress", () => {
  it("shows facts, the percent in words, and a labelled estimate", () => {
    render(<GoalProgress goal={goal()} />);
    expect(screen.getByRole("progressbar", { name: "Home down payment progress" })).toHaveAttribute("aria-valuenow", "30");
    expect(screen.getByText("30.0% of the target")).toBeInTheDocument();
    expect(screen.getByText(/Estimate:/)).toBeInTheDocument();
    expect(screen.getByText(/target 1 Dec 2029/)).toBeInTheDocument();
    expect(screen.getByRole("link")).toHaveAttribute("href", "/goals/g1");
  });

  it("has loading, error, empty and disabled states", () => {
    const { rerender } = render(<GoalProgress goal={goal()} state="loading" />);
    expect(screen.getByText("Loading Home down payment")).toBeInTheDocument();
    rerender(<GoalProgress goal={goal()} state="error" />);
    expect(screen.getByRole("alert")).toHaveTextContent(/couldn't load/);
    rerender(<GoalProgress goal={goal()} state="empty" />);
    expect(screen.getByText(/No money linked yet/)).toBeInTheDocument();
    rerender(<GoalProgress goal={goal()} state="disabled" />);
    expect(screen.getByRole("link", { name: "Open Home down payment" })).toBeInTheDocument();
  });

  it("says no money is linked, and flags unknown sources and over-earmarks", () => {
    const base = goal().progress_summary!;
    const { rerender } = render(<GoalProgress goal={goal({ progress_summary: { ...base, no_money_linked: true } })} />);
    expect(screen.getByText(/No money linked yet/)).toBeInTheDocument();
    rerender(
      <GoalProgress
        goal={goal({ progress_summary: { ...base, has_unknown_sources: true, over_earmarked: true, percent: null } })}
      />,
    );
    expect(screen.getByText(/Leaves out sources whose value is Unknown/)).toBeInTheDocument();
    expect(screen.getByText(/more than the account holds/)).toBeInTheDocument();
    expect(screen.getByText("No target amount yet")).toBeInTheDocument();
  });

  it("shows only own contributions on a goal the member can't fully see", () => {
    render(<GoalProgress goal={goal({ visible_progress: false, progress_summary: undefined })} />);
    expect(screen.getByText(/Only your own contributions/)).toBeInTheDocument();
  });

  it("writes closed and reached goals plainly, and works without an estimate or target date", () => {
    const { rerender } = render(<GoalProgress goal={goal({ status: "achieved" })} />);
    expect(screen.getByText("Reached")).toBeInTheDocument();
    rerender(<GoalProgress goal={goal({ status: "spent", closed_on: "2026-11-20" })} />);
    expect(screen.getByText("Spent on 20 Nov 2026")).toBeInTheDocument();
    rerender(<GoalProgress goal={goal({ status: "abandoned", closed_on: null })} />);
    expect(screen.getByText("Closed")).toBeInTheDocument();
    rerender(<GoalProgress goal={goal({ status_estimate: undefined, target_date: null })} />);
    expect(screen.queryByText(/Estimate:/)).not.toBeInTheDocument();
    rerender(<GoalProgress goal={goal({ target_date: null })} />);
    expect(screen.queryByText(/target 1 Dec/)).not.toBeInTheDocument();
  });
});

describe("tables and notes", () => {
  it("lists sources, with Unknown, shortfalls and ineligible reasons", () => {
    render(
      <SourceTable
        sources={[
          source(),
          source({ source_id: "a2", name: "Mystery", last4: null, counted: null, balance: null, as_of: null, unknown_reason: "no_balance", value_status: "Unknown", held_in_other_name: true }),
          source({ source_id: "a3", earmark_id: "e1", shortfall: money("40.00"), ineligible: true }),
          source({ source_id: "a4", earmark_id: "e2", shortfall: money("0.00") }),
        ]}
      />,
    );
    expect(screen.getAllByText("Unknown").length).toBeGreaterThan(0);
    expect(screen.getByText(/No balance has been recorded/)).toBeInTheDocument();
    expect(screen.getByText(/Short by/)).toBeInTheDocument();
    expect(screen.getByText(/No longer eligible/)).toBeInTheDocument();
    expect(screen.getByText("Held in another name.")).toBeInTheDocument();
  });

  it("says when nothing is linked", () => {
    render(<SourceTable sources={[]} />);
    expect(screen.getByText(/No money is linked/)).toBeInTheDocument();
  });

  it("writes the free balance, over-earmarks, and an unknown balance", () => {
    const { rerender } = render(
      <FreeBalanceNote summary={{ balance_share: money("100.00"), free_balance: money("60.00"), over_earmarked: false, over_earmark_amount: null }} />,
    );
    expect(screen.getByText(/free to use/)).toBeInTheDocument();
    rerender(
      <FreeBalanceNote summary={{ balance_share: money("100.00"), free_balance: money("0.00"), over_earmarked: true, over_earmark_amount: money("30.00") }} />,
    );
    expect(screen.getByText(/more than your share/)).toBeInTheDocument();
    rerender(<FreeBalanceNote summary={{ balance_share: null, free_balance: null, over_earmarked: false, over_earmark_amount: null }} />);
    expect(screen.getByText(/isn't known yet/)).toBeInTheDocument();
  });

  it("badges each fact status with words", () => {
    render(
      <>
        {(["Verified", "Derived", "Inferred", "Unknown"] as const).map((s) => (
          <FactBadge key={s} status={s} />
        ))}
      </>,
    );
    expect(screen.getByText(/Verified: matches/)).toBeInTheDocument();
    expect(screen.getByText(/Unknown: not enough/)).toBeInTheDocument();
  });

  it("lists assumptions, falling back to the structured fields", () => {
    render(<AssumptionsList assumptions={projection().projections[0].assumptions} />);
    expect(screen.getByText("Savings grows 3% a year.")).toBeInTheDocument();
    expect(screen.getByText("horizon: 600 months (model)")).toBeInTheDocument();
    render(<AssumptionsList assumptions={[{ kind: "k", subject: "s", value: null, origin: "o", text: "" }]} />);
    expect(screen.getByText("s: unknown (o)")).toBeInTheDocument();
  });

  it("shows contributions, own rows only, unknown months, and the empty state", () => {
    const avg = { months_used: 2, amount: money("1500.00") };
    const months = [
      { month: "2026-10", net_contribution: money("2000.00"), growth: money("50.00"), unknown: false, by_member: [] },
      { month: "2026-09", net_contribution: money("0.00"), growth: money("0.00"), unknown: true, by_member: [] },
    ];
    const { rerender } = render(<ContributionTable months={months} average={avg} ownRowsOnly={false} />);
    expect(screen.getByText("Oct 2026")).toBeInTheDocument();
    expect(screen.getAllByText("Unknown").length).toBe(2);
    rerender(
      <ContributionTable
        months={[{ month: "2026-10", by_member: [{ person_id: "p", net_contribution: money("700.00") }] }, { month: "2026-09", by_member: [] }]}
        average={{ months_used: 0, amount: null }}
        ownRowsOnly
      />,
    );
    expect(screen.getByText(/Only your own contributions/)).toBeInTheDocument();
    rerender(<ContributionTable months={[{ month: "2026-08", by_member: [] }]} average={avg} ownRowsOnly={false} />);
    expect(screen.getAllByText("Unknown").length).toBeGreaterThan(0);
    rerender(<ContributionTable months={[]} average={avg} ownRowsOnly={false} />);
    expect(screen.getByText(/No full month/)).toBeInTheDocument();
  });

  it("shows the estimate apart from facts, with and without projections", () => {
    const { rerender } = render(<ProjectionCard set={projection()} />);
    expect(screen.getByRole("region", { name: "Estimate" })).toBeInTheDocument();
    expect(screen.getByText("At your recent average")).toBeInTheDocument();
    expect(screen.getByText(/Not reached within 50 years/)).toBeInTheDocument();
    rerender(<ProjectionCard set={projection({ projections: [], not_projectable_reason: "needs_two_months_history" })} />);
    expect(screen.getByText(/enough history/)).toBeInTheDocument();
    rerender(
      <ProjectionCard
        set={projection({ projections: [], not_projectable_reason: null, required: { ...projection().required, with_assumptions: null, no_growth: null } })}
      />,
    );
    expect(screen.getByText(/Nothing to estimate yet/)).toBeInTheDocument();
    expect(screen.getByText(/No monthly amount can be worked out/)).toBeInTheDocument();
  });

  it("shows the all-goals overview with a shortfall, a surplus, none, and left-out goals", () => {
    const base = {
      required_monthly_total: money("30000.00"),
      savings: { average_monthly_savings: money("20000.00"), monthly_disposable_income: null, fact_status: "Derived" },
      difference: { kind: "shortfall" as const, amount: money("10000.00") },
      excluded: [{ goal_id: "x", reason: "overdue" }, { goal_id: "y", reason: "odd" }],
    };
    const { rerender } = render(<OverviewHeader overview={base} />);
    expect(screen.getByText(/a shortfall of/)).toBeInTheDocument();
    expect(screen.getByText(/2 goals/)).toBeInTheDocument();
    rerender(<OverviewHeader overview={{ ...base, difference: { kind: "none", amount: money("0.00") }, excluded: [{ goal_id: "x", reason: "overdue" }] }} />);
    expect(screen.getByText(/1 goal \(/)).toBeInTheDocument();
    rerender(<OverviewHeader overview={{ ...base, difference: null, excluded: [] }} />);
    expect(screen.queryByText(/Left out/)).not.toBeInTheDocument();
  });
});

describe("forms", () => {
  it("creates a goal with an inflation rate", async () => {
    render(<GoalForm canCreateHousehold />);
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: " Trip " } });
    fireEvent.change(screen.getByLabelText(/Target amount/), { target: { value: "100000" } });
    fireEvent.change(screen.getByLabelText("Target date"), { target: { value: "2028-01-01" } });
    fireEvent.change(screen.getByLabelText(/Yearly price rise/), { target: { value: "6" } });
    expect(screen.getByText(/raised by this rate/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Create goal" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/goals"));
    expect(lastBody()).toMatchObject({ name: "Trip", target_amount: { amount: "100000" }, inflation_rate: "0.06", scope: "household" });
  });

  it("creates an emergency fund by months, and a personal goal for a member", async () => {
    render(<GoalForm canCreateHousehold={false} />);
    expect(screen.queryByLabelText("Whose goal is it?")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("What is it for?"), { target: { value: "emergency_fund" } });
    fireEvent.change(screen.getByLabelText("Months of cover"), { target: { value: "9" } });
    fireEvent.click(screen.getByRole("button", { name: "Create goal" }));
    await waitFor(() => expect(push).toHaveBeenCalled());
    expect(lastBody()).toMatchObject({ type: "emergency_fund", emergency_months: 9, scope: "personal" });
  });

  it("refuses a bad inflation rate and shows the server's refusal", async () => {
    render(<GoalForm canCreateHousehold />);
    fireEvent.change(screen.getByLabelText(/Yearly price rise/), { target: { value: "lots" } });
    fireEvent.click(screen.getByRole("button", { name: "Create goal" }));
    expect(await screen.findByText(/as a percent/)).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText(/Yearly price rise/), { target: { value: "" } });
    fireEvent.change(screen.getByLabelText("Whose goal is it?"), { target: { value: "personal" } });
    reply(false, { detail: "Give the goal a target date." });
    fireEvent.click(screen.getByRole("button", { name: "Create goal" }));
    expect(await screen.findByText(/target date/)).toBeInTheDocument();
    expect(push).not.toHaveBeenCalled();
  });

  it("saves rates and settings, and refuses a bad rate", async () => {
    const settings = {
      rates: [{ asset_type: "equity", annual_rate: "0.10" }, { asset_type: "odd", annual_rate: "0.01" }],
      default_emergency_months: 6, average_window_months: 6, min_history_months: 2, note: "Planning assumptions.",
    };
    render(<RatesForm settings={settings} canEdit />);
    fireEvent.change(screen.getByLabelText(/Shares and equity funds/), { target: { value: "11" } });
    fireEvent.change(screen.getByLabelText(/Default months of cover/), { target: { value: "8" } });
    fireEvent.click(screen.getByRole("button", { name: "Save assumptions" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(lastBody().rates[0]).toEqual({ asset_type: "equity", annual_rate: "0.11" });
    fireEvent.change(screen.getByLabelText(/Shares and equity funds/), { target: { value: "x" } });
    fireEvent.click(screen.getByRole("button", { name: "Save assumptions" }));
    expect(await screen.findByText(/as a percent/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/^odd/), { target: { value: "x" } });
    fireEvent.change(screen.getByLabelText(/Shares and equity funds/), { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "Save assumptions" }));
    expect(await screen.findByText(/Write odd as a percent/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/^odd/), { target: { value: "1" } });
    reply(false, { detail: "Server said no" });
    fireEvent.click(screen.getByRole("button", { name: "Save assumptions" }));
    expect(await screen.findByText("Server said no")).toBeInTheDocument();
  });

  it("is read-only for a member", () => {
    render(<RatesForm settings={{ rates: [], default_emergency_months: 6, average_window_months: 6, min_history_months: 2, note: "n" }} canEdit={false} />);
    expect(screen.getByText(/Only the household owner/)).toBeInTheDocument();
  });

  it("earmarks and changes an earmark, closes on Esc, and shows refusals", async () => {
    const { rerender } = render(<EarmarkDialog goalId="g1" accountId="a1" />);
    fireEvent.click(screen.getByRole("button", { name: "Earmark an amount" }));
    const input = screen.getByLabelText(/Amount to earmark/);
    expect(input).toHaveFocus();
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Enter" });
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Earmark an amount" }));
    fireEvent.change(screen.getByLabelText(/Amount to earmark/), { target: { value: " 500 " } });
    reply(false, { detail: "You can earmark at most your share." });
    fireEvent.click(screen.getByRole("button", { name: "Earmark this amount" }));
    expect(await screen.findByText(/at most your share/)).toBeInTheDocument();
    await new Promise((r) => setTimeout(r, 0));
    reply(true);
    fireEvent.click(screen.getByRole("button", { name: "Earmark this amount" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(lastBody()).toEqual({ account_id: "a1", amount: "500" });
    rerender(<EarmarkDialog goalId="g1" accountId="a1" earmarkId="e1" current="500" />);
    fireEvent.click(screen.getByRole("button", { name: "Change earmark" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    fireEvent.click(screen.getByRole("button", { name: "Change earmark" }));
    reply(false, { detail: "No" });
    fireEvent.click(screen.getByRole("button", { name: "Save earmark" }));
    expect(await screen.findByText("No")).toBeInTheDocument();
    await new Promise((r) => setTimeout(r, 0));
    reply(true);
    fireEvent.click(screen.getByRole("button", { name: "Save earmark" }));
    await waitFor(() => expect(lastBody()).toEqual({ amount_after: "500" }));
  });

  it("records a goal as spent, or closes it without spending", async () => {
    render(<CloseGoal goalId="g1" today="2026-11-30" />);
    fireEvent.click(screen.getByRole("button", { name: "Record as spent" }));
    fireEvent.change(screen.getByLabelText(/Expense entries/), { target: { value: "e1, e2\ne3" } });
    fireEvent.click(screen.getByRole("button", { name: "Record as spent" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(lastBody()).toEqual({ spent_on: "2026-11-30", entries: [{ entry_id: "e1" }, { entry_id: "e2" }, { entry_id: "e3" }] });
    fireEvent.change(screen.getByLabelText(/Date it was spent/), { target: { value: "2026-11-20" } });
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    fireEvent.click(screen.getByRole("button", { name: "Close goal" }));
    expect(screen.getByText(/Close this goal without spending it/)).toBeInTheDocument();
    reply(false, { detail: "Nope" });
    fireEvent.click(screen.getByRole("button", { name: "Close goal" }));
    expect(await screen.findByText("Nope")).toBeInTheDocument();
    expect(fetchMock.mock.calls.at(-1)?.[0]).toBe("/api/v1/goals/g1/abandon");
  });

  it("reorders with buttons and announces it", async () => {
    const goals = [goal({ id: "a", name: "A" }), goal({ id: "b", name: "B" })];
    const { rerender } = render(<ReorderList goals={goals} canReorder />);
    expect(screen.getByRole("button", { name: "Move A up" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Move B down" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Move A down" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("A moved down."));
    expect(lastBody()).toEqual({ goal_ids: ["b", "a"] });
    fireEvent.click(screen.getByRole("button", { name: "Move B up" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("B moved up."));
    reply(false, { detail: "Only the owner" });
    fireEvent.click(screen.getByRole("button", { name: "Move A down" }));
    expect(await screen.findByText("Only the owner")).toBeInTheDocument();
    rerender(<ReorderList goals={goals} canReorder={false} />);
    expect(screen.queryByRole("button", { name: /Move/ })).not.toBeInTheDocument();
  });
});

describe("emergency fund method", () => {
  const method: EmergencyMethod = {
    goal_id: "g1", months_multiple: 6, essential_average: money("50000.00"), essential_basis: "all_expense_categories",
    emi_total: money("10000.00"), computed_target: money("360000.00"), override_target: money("400000.00"),
    effective_target: money("400000.00"), explanation: "Target = 6 months x (average monthly spending + monthly EMIs).",
    unknown_inputs: [],
  };

  it("explains the method and saves months and an override", async () => {
    render(<EmergencyFundMethod method={method} snapshots={[]} canEdit />);
    expect(screen.getByText(/Target = 6 months/)).toBeInTheDocument();
    expect(screen.getByText("Your override")).toBeInTheDocument();
    expect(screen.getByText(/first month's snapshot/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Months of cover"), { target: { value: "9" } });
    fireEvent.change(screen.getByLabelText(/Override target/), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Save emergency-fund settings" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(lastBody()).toEqual({ months_multiple: 9, override_target: null });
    fireEvent.change(screen.getByLabelText(/Override target/), { target: { value: " 500000 " } });
    reply(false, { detail: "Too much" });
    fireEvent.click(screen.getByRole("button", { name: "Save emergency-fund settings" }));
    expect(await screen.findByText("Too much")).toBeInTheDocument();
  });

  it("flags unknown inputs, lists snapshots with their cause, and hides editing for members", () => {
    render(
      <EmergencyFundMethod
        method={{ ...method, override_target: null, computed_target: null, unknown_inputs: ["emi:x"] }}
        snapshots={[
          { month: "2026-11", computed_target: money("360000.00"), change: null, cause: {} },
          { month: "2026-12", computed_target: money("370000.00"), change: money("10000.00"), cause: { essential_delta: money("10000.00"), mystery: money("0.00") } },
        ]}
        canEdit={false}
      />,
    );
    expect(screen.getByText("Some inputs are Unknown")).toBeInTheDocument();
    expect(screen.getByText("First snapshot")).toBeInTheDocument();
    expect(screen.getByText(/spending changed/)).toBeInTheDocument();
    expect(screen.getByText(/mystery/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Save emergency/ })).not.toBeInTheDocument();
    expect(screen.queryByText("Your override")).not.toBeInTheDocument();
  });
});

describe("goal tabs", () => {
  const detail = (over: Partial<GoalDetail> = {}): GoalDetail => ({
    goal: goal(), progress: progress(), projection: projection(),
    contributions: { months: [], average: { months_used: 0, amount: null } },
    emergency: null, outcome: null, ...over,
  });

  it("shows progress with the inflation note and warnings", () => {
    render(
      <GoalTabs
        detail={detail({
          progress: progress({
            target: { kind: "inflation_adjusted", entered: money("1.00"), effective: money("2.00"), inflation_note: "In today's money; inflation 0.06 a year" },
            excludes_unknown_sources: true, below_target_since_achievement: true, achieved_on: "2026-06-01",
          }),
        })}
      />,
    );
    expect(screen.getByText(/In today's money/)).toBeInTheDocument();
    expect(screen.getByText(/leaves out money/)).toBeInTheDocument();
    expect(screen.getByText(/Reached, and now below/)).toBeInTheDocument();
    expect(screen.getByText(/1 Jun 2026/)).toBeInTheDocument();
  });

  it("says no inflation is assumed for a fixed target, and handles a missing reached date", () => {
    render(<GoalTabs detail={detail({ progress: progress({ below_target_since_achievement: true, achieved_on: null }) })} />);
    expect(screen.getByText("No inflation assumed.")).toBeInTheDocument();
    expect(screen.getByText(/an earlier day/)).toBeInTheDocument();
  });

  it("walks the tabs", () => {
    render(<GoalTabs detail={detail()} />);
    fireEvent.click(screen.getByRole("tab", { name: /Sources/ }));
    expect(screen.getByText("Sample Savings")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Earmark an amount" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Estimate" }));
    expect(screen.getByRole("region", { name: "Estimate" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Contributions" }));
    expect(screen.getByText(/No full month/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "History" }));
    expect(screen.getByText(/A summary is kept here/)).toBeInTheDocument();
  });

  it("copes with missing data and closed goals", () => {
    const { rerender } = render(
      <GoalTabs detail={detail({ progress: null, projection: null, contributions: null, goal: goal({ status: "achieved", achieved_on: "2026-06-01" }) })} />,
    );
    expect(screen.getByText("Couldn't load progress")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Sources" }));
    expect(screen.getByText(/No money is linked/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Earmark an amount" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Estimate" }));
    expect(screen.getByText("Couldn't load the estimate")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Contributions" }));
    expect(screen.getByText(/aren't available/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "History" }));
    expect(screen.getByText(/Reached on 1 Jun 2026/)).toBeInTheDocument();
    rerender(
      <GoalTabs
        detail={detail({
          goal: goal({ status: "spent", visible_progress: false }),
          progress: progress({ sources: [source({ source_type: "holding" })] }),
          outcome: { kind: "spent", saved: money("10.00"), target: money("20.00"), spent: money("15.00"), closed_on: "2026-11-20" },
        })}
      />,
    );
    fireEvent.click(screen.getByRole("tab", { name: /Sources/ }));
    expect(screen.queryByRole("button", { name: "Earmark an amount" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "History" }));
    expect(screen.getByText("Spent on")).toBeInTheDocument();
    rerender(
      <GoalTabs
        detail={detail({ outcome: { kind: "abandoned", saved: money("1.00"), target: null, spent: null, closed_on: "2026-11-20" } })}
      />,
    );
    fireEvent.click(screen.getByRole("tab", { name: "History" }));
    expect(screen.getByText("Closed on")).toBeInTheDocument();
  });

  it("shows the emergency-fund tab when there is one", () => {
    render(
      <GoalTabs
        detail={detail({
          goal: goal({ type: "emergency_fund", status: "abandoned" }),
          emergency: { snapshots: [], method: { goal_id: "g1", months_multiple: 6, essential_average: null, essential_basis: "x", emi_total: null, computed_target: null, override_target: null, effective_target: null, explanation: "Unknown", unknown_inputs: [] } },
        })}
      />,
    );
    fireEvent.click(screen.getByRole("tab", { name: "Emergency fund" }));
    expect(screen.getByText("Computed target")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Save emergency/ })).not.toBeInTheDocument();
  });
});
