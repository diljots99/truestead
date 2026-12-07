import Decimal from "decimal.js";

import { type ApiMoney, parseAmountInput } from "@/lib/format/money";

/** The EMI optimizer API's shapes (specs/015-emi-optimizer/contracts/openapi.yaml). Everything it
 * returns is guidance: nothing here moves money, and every result carries its assumptions. */
export type Objective = "interest_saved" | "emi_freed" | "loans_closed" | "debt_free_date" | "liquidity_kept";
export type Option = "reduce_tenure" | "reduce_emi" | "not_applicable";

export interface Assumption {
  kind: string;
  text: string;
}

export interface Capacity {
  available_now: ApiMoney;
  accessible_with_notice: ApiMoney;
  notice_days: number | null;
  emergency_target: ApiMoney;
  emergency_target_method: "goal" | "computed";
  emergency_target_confirm_needed: boolean;
  dues_30d: ApiMoney;
  tier_capacity: ApiMoney;
  forecast_capacity: ApiMoney | null;
  forecast_reason: string | null;
  capacity: ApiMoney;
  limiting_date: string | null;
  limiting_reason: "tier" | "forecast" | "none";
  shortfall: ApiMoney;
  breach: {
    reserve_shortfall?: ApiMoney;
    forecast_shortfall?: ApiMoney;
    first_breach_date?: string | null;
  } | null;
  unknown_parts: string[];
  disclaimer: string;
}

export interface LoanCost {
  loan_id: string;
  kind: "loan" | "card_emi" | "card_revolving";
  label: string;
  nominal_rate: string;
  effective_rate: string | null;
  tax_effect: "applied" | "not_applicable" | "unknown";
  tax_note: string | null;
  charge: { rate: string | null; gst_rate: string; rate_on_amount: string | null };
  eligibility: { status: "eligible" | "not_eligible"; reason: string | null; eligible_from: string | null };
  outstanding_principal: ApiMoney;
  closing_amount: ApiMoney;
  net_saving_per_rupee: string | null;
  alternative_difference_pp: string | null;
  data_status: "current" | "stale" | "unknown";
  legal_holder_note: string | null;
  note: string | null;
}

export interface OptionEffect {
  option: Option;
  new_emi: ApiMoney;
  new_payoff_date: string | null;
  interest_saved: ApiMoney;
  emi_freed_monthly: ApiMoney;
}

export interface Allocation {
  loan_id: string;
  amount: ApiMoney;
  charge: ApiMoney;
  option: Option;
  closes_loan: boolean;
  new_payoff_date: string | null;
  new_emi: ApiMoney;
  interest_saved: ApiMoney;
  tax_effect: ApiMoney;
  options: OptionEffect[];
}

export interface Strategy {
  id: string;
  name: string;
  allocations: Allocation[];
  unallocated: ApiMoney;
  totals: {
    interest_saved: ApiMoney;
    charges: ApiMoney;
    emi_freed_monthly: ApiMoney;
    emi_freed_from: string | null;
    loans_closed: { loan_id: string; date: string }[];
    debt_free_date: string | null;
    liquidity_kept: ApiMoney;
  };
  weighted_score: string;
  disposable_income_change: ApiMoney | null;
  debt_component_change: string | null;
  effects_reason: string | null;
  monthly_flags: { month: string; status: "shortfall" | "not_checked" }[];
  note: string | null;
}

export interface Result {
  as_of: string;
  engine_version: string;
  capacity: Capacity;
  loan_costs: LoanCost[];
  strategies: Strategy[];
  best_by_objective: Record<string, string>;
  proposal: {
    strategy_id: string;
    why: string[];
    gives_up: { objective: Objective; best_strategy_id: string; gap: string }[];
  };
  trade_offs: string[];
  assumptions: Assumption[];
  flags: string[];
  disclaimer: string;
}

export interface LoanCostsResponse {
  as_of: string;
  loan_costs: LoanCost[];
  flags: string[];
  assumptions: Assumption[];
  disclaimer: string;
  alternative_return?: { value: string; source: string; label: string } | null;
  notes?: string[];
}

export interface PlanItem {
  id: string;
  sequence: number;
  loan_id: string;
  planned_amount: ApiMoney;
  option: Option;
  planned_month: string | null;
  progress: { status: "not_started" | "partly_done" | "done" | "different"; recorded_amount: ApiMoney };
}

export interface Plan {
  id: string;
  name: string;
  analysis_id: string;
  status: "active" | "completed" | "abandoned";
  mode: "lump_sum" | "monthly_extra";
  monthly_extra: ApiMoney | null;
  remind: boolean;
  note: string;
  items: PlanItem[];
  disclaimer: string;
}

export interface AnalysisSummary {
  id: string;
  title: string;
  mode: "lump_sum" | "monthly_extra";
  as_of: string;
  created_at: string;
  flags: string[];
}

export interface Recomputation {
  saved: Result;
  current: Result;
  engine_changed: boolean;
  changed_inputs: {
    field: string;
    loan_id: string | null;
    was: string | null;
    now: string | null;
    explanation: string;
  }[];
}

export const OBJECTIVES: Record<Objective, string> = {
  interest_saved: "Interest saved",
  emi_freed: "Monthly EMI freed",
  loans_closed: "Loans closed",
  debt_free_date: "Debt-free date",
  liquidity_kept: "Cash kept in hand",
};

export const DEFAULT_RANKING: Objective[] = [
  "interest_saved",
  "debt_free_date",
  "emi_freed",
  "loans_closed",
  "liquidity_kept",
];

export const OPTION_WORDS: Record<Option, string> = {
  reduce_tenure: "Keep the EMI, finish sooner",
  reduce_emi: "Keep the end date, lower the EMI",
  not_applicable: "Closes the loan",
};

export const PROGRESS_WORDS: Record<PlanItem["progress"]["status"], string> = {
  not_started: "Not started",
  partly_done: "Partly done",
  done: "Done",
  different: "You paid a different loan",
};

/** A rate sent as a fraction ("0.0595") written as a percentage ("5.95%"); null is "Unknown". */
export function ratePercent(rate: string | null | undefined): string {
  if (rate === null || rate === undefined) return "Unknown";
  const percent = new Decimal(rate).times(100).toDecimalPlaces(2);
  return `${percent.toFixed()}%`;
}

/** A difference in percentage points: "+0.87 points" or "−0.55 points". */
export function pointsWords(pp: string | null | undefined): string {
  if (pp === null || pp === undefined) return "Unknown";
  const value = new Decimal(pp).times(100).toDecimalPlaces(2);
  const sign = value.isNegative() ? "−" : "+";
  return `${sign}${value.abs().toFixed(2)} points`;
}

/** Move one objective up (delta −1) or down (+1); out-of-range moves leave the order alone. */
export function moveObjective(order: Objective[], index: number, delta: -1 | 1): Objective[] {
  const target = index + delta;
  if (target < 0 || target >= order.length) return order;
  const next = [...order];
  [next[index], next[target]] = [next[target], next[index]];
  return next;
}

/** Why a loan cannot take a prepayment now, in words; null when it can. */
export function eligibilityWords(cost: LoanCost, dateWords: (iso: string) => string): string | null {
  if (cost.eligibility.status === "eligible") return null;
  const reason = cost.eligibility.reason ?? "This loan can't take a prepayment right now.";
  return cost.eligibility.eligible_from
    ? `${reason} Possible from ${dateWords(cost.eligibility.eligible_from)}.`
    : reason;
}

/** Plain words for what limits the capacity. */
export function limitingWords(capacity: Capacity, dateWords: (iso: string) => string): string {
  if (capacity.limiting_reason === "forecast" && capacity.limiting_date) {
    return `Your forecast gets tight on ${dateWords(capacity.limiting_date)}, so that is the most to prepay.`;
  }
  if (capacity.limiting_reason === "tier") {
    return "Your reserve and the bills due in the next 30 days set the limit.";
  }
  return "Nothing limits this right now.";
}

export interface AdjustmentRow {
  loanId: string;
  amountText: string;
  option: Option;
}

/** The `allocation_override` body for the amounts typed so far. Blank rows are skipped; any row
 * that is not an amount makes the whole adjustment invalid (null), so nothing half-typed is sent. */
export function overrideBody(
  rows: AdjustmentRow[],
): { loan_id: string; amount: string; option: Option }[] | null {
  const out: { loan_id: string; amount: string; option: Option }[] = [];
  for (const row of rows) {
    if (row.amountText.trim() === "") continue;
    const amount = parseAmountInput(row.amountText);
    if (amount === null) return null;
    out.push({ loan_id: row.loanId, amount, option: row.option });
  }
  return out;
}

/** The sum of typed amounts, so "₹50,000 moved" can be checked against the total. */
export function typedTotal(rows: AdjustmentRow[]): string {
  return rows
    .reduce((sum, row) => sum.plus(parseAmountInput(row.amountText) ?? "0"), new Decimal(0))
    .toString();
}

/** The weights typed as percentages, as the fractions the API takes; null unless they add up to 100. */
export function weightsBody(percents: Record<Objective, string>): Record<Objective, string> | null {
  const out = {} as Record<Objective, string>;
  let total = new Decimal(0);
  for (const key of Object.keys(OBJECTIVES) as Objective[]) {
    const text = percents[key].trim();
    if (!/^\d{1,3}(\.\d{1,4})?$/.test(text)) return null;
    const value = new Decimal(text);
    total = total.plus(value);
    out[key] = value.div(100).toString();
  }
  return total.equals(100) ? out : null;
}

/** The assessment year a tax detail is for: income earned in the financial year starting in April
 * is assessed the next year, so December 2026 is "2027-28". */
export function assessmentYear(today: Date): string {
  const start = today.getMonth() >= 3 ? today.getFullYear() : today.getFullYear() - 1;
  return `${start + 1}-${String(start + 2).slice(-2)}`;
}
