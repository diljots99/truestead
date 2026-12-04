import { type ApiMoney, formatMoney } from "@/lib/format/money";
import { dateWords } from "@/lib/networth";

/** The forecast API's shapes (specs/012-cash-flow-forecast/contracts/openapi.yaml). Everything it
 * returns is a projection, and every amount comes with how far off it could be. */
export interface Range {
  expected: ApiMoney;
  low: ApiMoney;
  high: ApiMoney;
}

export interface Provenance {
  label: "projection";
  run_id: string;
  as_of: string;
  computed_at: string;
  assumptions_url: string;
  status: "current" | "stale";
  stale_reason: string | null;
}

export interface Horizon extends Range {
  key: string;
  date: string;
}

export interface Suggestion {
  label: "guidance";
  covered: boolean;
  amount: string;
  from_account_id: string | null;
  by_date: string;
  text: string;
}

export interface Flag {
  id?: string;
  account_id: string;
  kind: "negative" | "below_minimum";
  state: "open" | "cleared";
  first_breach_date: string;
  last_breach_date: string;
  shortfall: ApiMoney;
  lowest_balance: ApiMoney;
  threshold: ApiMoney;
  cause: { source_ref: string; name: string; amount: ApiMoney };
  suggestion: Suggestion | null;
}

export interface Warning {
  code: string;
  text: string;
  account_id: string | null;
}

export interface Overview extends Provenance {
  horizons: Horizon[];
  open_flags: number;
  flags: Flag[];
  warnings: Warning[];
}

export interface BalancePoint {
  date: string;
  granularity: "day" | "month_end";
  series: string;
  account_id: string | null;
  balance: Range;
  lowest_in_period: ApiMoney | null;
}

export interface Item {
  date: string;
  account_id: string;
  direction: "in" | "out";
  name: string;
  amount: Range;
  exactness: "exact" | "estimated";
  status: string;
  source_kind: string;
  source_ref: string;
  commitment_class: string;
}

export interface Assumption {
  key: string;
  kind: string;
  text: string;
  value: string;
  source_ref: string;
  as_of: string | null;
}

export interface DisposableLine {
  name: string;
  source_kind?: string;
  source_ref?: string;
  amount: ApiMoney;
}

export interface DisposableMonth {
  month: string;
  income: Range;
  committed: { total: ApiMoney; items: DisposableLine[] };
  disposable_income: Range;
  planned_investing: DisposableLine[];
}

export interface Position extends Provenance {
  on: string;
  net_worth: Range;
  liquid_money: Range;
  loan_outstanding: ApiMoney;
}

export interface YearEnd extends Provenance {
  financial_year: string;
  ends_on: string;
  actual_to_date: ApiMoney;
  projected_remaining: Range;
  expected_total: Range;
}

export interface Proposal {
  id: string;
  kind: "salary" | "other_recurring";
  account_id: string;
  proposed_amount: ApiMoney;
  range_low: ApiMoney;
  range_high: ApiMoney;
  day_of_month: number;
  state: string;
}

export interface ExpectedIncome {
  name: string;
  account_id: string;
  expected_date: string;
  amount: Range;
  status: "expected" | "late";
  owner_entered: boolean;
}

export interface LateEffect {
  income_name: string;
  assumed_arrival: string;
  balance_difference_by_horizon: { key: string; difference: ApiMoney }[];
  new_flags: Flag[];
}

export interface Comparison extends Provenance {
  scenario_id: string;
  base_unchanged: boolean;
  not_applying: string[];
  horizons: { key: string; base: Range; scenario: Range; difference: ApiMoney }[];
  new_flags: Flag[];
  cleared_flags: Flag[];
}

export interface Accuracy {
  label: string;
  comparisons: number;
  enough_history: boolean;
  message: string | null;
  typical_error?: ApiMoney;
  typical_error_pct?: string | null;
  within_range_share?: string;
}

export interface AccuracyRecord {
  id: string;
  made_on: string;
  due_on: string;
  projected: Range;
  actual: ApiMoney | null;
  error: ApiMoney | null;
  within_range: boolean | null;
  status: "pending" | "measured" | "unmeasurable";
  reason: string | null;
  causes: { kind: string; text: string; amount: ApiMoney }[];
}

export const HORIZON_WORDS: Record<string, string> = {
  d30: "In 30 days",
  d60: "In 60 days",
  d90: "In 90 days",
  m6: "In 6 months",
  m12: "In 12 months",
};

export const FLAG_WORDS: Record<string, string> = {
  negative: "Below zero",
  below_minimum: "Below your minimum",
};

export function horizonWords(key: string): string {
  return HORIZON_WORDS[key] ?? key;
}

export function flagWords(kind: string): string {
  return FLAG_WORDS[kind] ?? kind;
}

export function moneyText(money: ApiMoney): string {
  return formatMoney(money).text;
}

/** "₹1,00,000.00, somewhere from ₹90,000.00 to ₹1,10,000.00". Spoken the same way. */
export function rangeText(range: Range): string {
  return `${moneyText(range.expected)}, somewhere from ${moneyText(range.low)} to ${moneyText(range.high)}`;
}

/** How fresh the figures are, in words a person would say. */
export function freshnessWords(p: Provenance): string {
  const made = `Worked out from your records of ${dateWords(p.as_of)}`;
  return p.status === "stale" ? `${made}. A newer attempt failed, so this is the last good one.` : `${made}.`;
}

export function percentWords(fraction: string): string {
  return `${Math.round(Number(fraction) * 100)}%`;
}

export interface SpendingEstimate {
  category_id: string;
  funding: "liquid" | "card";
  months_used: number;
  typical_monthly: ApiMoney;
  low_monthly: ApiMoney;
  high_monthly: ApiMoney;
}

export interface Outlier {
  entry_id: string;
  date: string;
  category_id: string;
  amount: ApiMoney;
  included: boolean;
}

export interface SpendingEstimates extends Provenance {
  method: string;
  months_used: number;
  estimates: SpendingEstimate[];
  outliers: Outlier[];
}
