import type {
  Allocation,
  AnalysisSummary,
  Capacity,
  LoanCost,
  Plan,
  Recomputation,
  Result,
  Strategy,
} from "@/lib/optimizer";

export const inr = (amount: string) => ({ amount, currency: "INR" });

export function capacity(over: Partial<Capacity> = {}): Capacity {
  return {
    available_now: inr("950000.00"),
    accessible_with_notice: inr("0.00"),
    notice_days: null,
    emergency_target: inr("654690.00"),
    emergency_target_method: "goal",
    emergency_target_confirm_needed: false,
    dues_30d: inr("95000.00"),
    tier_capacity: inr("200310.00"),
    forecast_capacity: inr("200310.00"),
    forecast_reason: null,
    capacity: inr("200310.00"),
    limiting_date: null,
    limiting_reason: "tier",
    shortfall: inr("0.00"),
    breach: null,
    unknown_parts: [],
    disclaimer: "Guidance only.",
    ...over,
  };
}

export function cost(over: Partial<LoanCost> = {}): LoanCost {
  return {
    loan_id: "loan-a",
    kind: "loan",
    label: "Home loan",
    nominal_rate: "0.085",
    effective_rate: "0.0595",
    tax_effect: "applied",
    tax_note: null,
    charge: { rate: "0.02", gst_rate: "0.18", rate_on_amount: "0.0236" },
    eligibility: { status: "eligible", reason: null, eligible_from: null },
    outstanding_principal: inr("2000000.00"),
    closing_amount: inr("2000000.00"),
    net_saving_per_rupee: "1.65",
    alternative_difference_pp: "0.0087",
    data_status: "current",
    legal_holder_note: null,
    note: null,
    ...over,
  };
}

export function allocation(over: Partial<Allocation> = {}): Allocation {
  return {
    loan_id: "loan-a",
    amount: inr("150000.00"),
    charge: inr("0.00"),
    option: "reduce_tenure",
    closes_loan: false,
    new_payoff_date: "2040-05-05",
    new_emi: inr("20000.00"),
    interest_saved: inr("90000.00"),
    tax_effect: inr("-27000.00"),
    options: [
      {
        option: "reduce_tenure",
        new_emi: inr("20000.00"),
        new_payoff_date: "2040-05-05",
        interest_saved: inr("90000.00"),
        emi_freed_monthly: inr("0.00"),
      },
      {
        option: "reduce_emi",
        new_emi: inr("18500.00"),
        new_payoff_date: null,
        interest_saved: inr("40000.00"),
        emi_freed_monthly: inr("1500.00"),
      },
    ],
    ...over,
  };
}

export function strategy(over: Partial<Strategy> = {}): Strategy {
  return {
    id: "avalanche",
    name: "Biggest saving first",
    allocations: [allocation()],
    unallocated: inr("50000.00"),
    totals: {
      interest_saved: inr("90000.00"),
      charges: inr("0.00"),
      emi_freed_monthly: inr("1500.00"),
      emi_freed_from: "2027-01-05",
      loans_closed: [],
      debt_free_date: null,
      liquidity_kept: inr("50000.00"),
    },
    weighted_score: "0.9",
    disposable_income_change: null,
    debt_component_change: null,
    effects_reason: null,
    monthly_flags: [],
    note: null,
    ...over,
  };
}

export function result(over: Partial<Result> = {}): Result {
  const closing = strategy({
    id: "snowball",
    name: "Smallest first",
    totals: {
      ...strategy().totals,
      emi_freed_from: null,
      loans_closed: [{ loan_id: "loan-a", date: "2026-12-01" }],
      debt_free_date: "2031-01-05",
    },
  });
  return {
    as_of: "2026-12-01",
    engine_version: "1.0.0",
    capacity: capacity(),
    loan_costs: [cost(), cost({ loan_id: "loan-b", label: "Car loan" })],
    strategies: [strategy(), closing, strategy({ id: "adjusted", name: "Your own split" })],
    best_by_objective: { interest_saved: "avalanche", loans_closed: "snowball", emi_freed: "avalanche" },
    proposal: {
      strategy_id: "avalanche",
      why: ["It saves the most interest."],
      gives_up: [{ objective: "loans_closed", best_strategy_id: "snowball", gap: "1 fewer loan closed" }],
    },
    trade_offs: ["Closing the car loan frees ₹14,000 a month."],
    assumptions: [{ kind: "tax", text: "Tax uses the rate you entered." }],
    flags: [],
    disclaimer: "Make any prepayment with your lender.",
    ...over,
  };
}

export function plan(over: Partial<Plan> = {}): Plan {
  return {
    id: "plan-1",
    name: "Bonus plan",
    analysis_id: "an-1",
    status: "active",
    mode: "lump_sum",
    monthly_extra: inr("5000.00"),
    remind: true,
    note: "After the bonus.",
    disclaimer: "Make any prepayment with your lender.",
    items: [
      {
        id: "i1",
        sequence: 1,
        loan_id: "loan-a",
        planned_amount: inr("100000.00"),
        option: "reduce_tenure",
        planned_month: "2027-01-01",
        progress: { status: "partly_done", recorded_amount: inr("40000.00") },
      },
      {
        id: "i2",
        sequence: 2,
        loan_id: "loan-b",
        planned_amount: inr("50000.00"),
        option: "reduce_emi",
        planned_month: null,
        progress: { status: "not_started", recorded_amount: inr("0.00") },
      },
    ],
    ...over,
  };
}

export const analysis = (over: Partial<AnalysisSummary> = {}): AnalysisSummary => ({
  id: "an-1",
  title: "Bonus",
  mode: "lump_sum",
  as_of: "2026-12-01",
  created_at: "2026-12-01T00:00:00Z",
  flags: [],
  ...over,
});

export function recomputation(over: Partial<Recomputation> = {}): Recomputation {
  return {
    saved: result(),
    current: result({ capacity: capacity({ capacity: inr("150000.00") }) }),
    engine_changed: false,
    changed_inputs: [
      {
        field: "outstanding",
        loan_id: "loan-a",
        was: "2000000",
        now: "1900000",
        explanation: "Home loan: owed went down.",
      },
    ],
    ...over,
  };
}
