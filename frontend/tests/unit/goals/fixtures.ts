import type { Goal, Progress, ProjectionSet, SourceRow } from "@/lib/goals";

const money = (amount: string) => ({ amount, currency: "INR" });

export function goal(over: Partial<Goal> = {}): Goal {
  return {
    id: "g1",
    name: "Home down payment",
    type: "home_down_payment",
    scope: "household",
    shared: false,
    status: "active",
    target_kind: "fixed",
    priority: 1,
    achieved_on: null,
    closed_on: null,
    version: 1,
    visible_progress: true,
    target_amount: money("1500000.00"),
    effective_target: money("1500000.00"),
    inflation_rate: null,
    target_date: "2029-12-01",
    planned_monthly: null,
    notes: null,
    progress_summary: {
      counted: money("450000.00"),
      percent: "30.0",
      fact_status: "Derived",
      source_count: 1,
      has_unknown_sources: false,
      over_earmarked: false,
      no_money_linked: false,
    },
    status_estimate: { label: "estimate", status: "on_track" },
    ...over,
  };
}

export function source(over: Partial<SourceRow> = {}): SourceRow {
  return {
    source_type: "account",
    source_id: "a1",
    earmark_id: null,
    name: "Sample Savings",
    last4: "1234",
    balance: money("450000.00"),
    cost: null,
    counted: money("450000.00"),
    shortfall: null,
    as_of: "2026-11-30",
    value_status: "Derived",
    unknown_reason: null,
    ineligible: false,
    held_in_other_name: false,
    ...over,
  };
}

export function progress(over: Partial<Progress> = {}): Progress {
  return {
    goal_id: "g1",
    as_of: "2026-11-30",
    counted: money("450000.00"),
    target: { kind: "fixed", entered: money("1500000.00"), effective: money("1500000.00") },
    percent: "30.0",
    fact_status: "Derived",
    sources: [source()],
    achieved_on: null,
    below_target_since_achievement: false,
    excludes_unknown_sources: false,
    no_money_linked: false,
    note: "",
    ...over,
  };
}

export function projection(over: Partial<ProjectionSet> = {}): ProjectionSet {
  const run = (months: number | null) => ({
    projectable: months !== null,
    reason: months === null ? "beyond_50_years" : null,
    completion_month: months === null ? null : "2028-03",
    months_from_now: months,
    monthly_contribution: money("5000.00"),
  });
  const assumptions = [
    { kind: "growth_rate", subject: "Savings", value: "0.03", origin: "account_rate", text: "Savings grows 3% a year." },
    { kind: "horizon", subject: "horizon", value: "600 months", origin: "model", text: "" },
  ];
  return {
    as_of: "2026-11-30",
    status: { status: "on_track" },
    projections: [
      { basis: "actual_average", with_assumptions: run(16), no_growth: run(null), assumptions },
      { basis: "planned", with_assumptions: run(12), no_growth: run(14), assumptions },
    ],
    required: {
      months_to_target: 36,
      with_assumptions: money("20000.00"),
      no_growth: money("25000.00"),
      remaining: money("1050000.00"),
      assumptions,
    },
    not_projectable_reason: null,
    ...over,
  };
}
