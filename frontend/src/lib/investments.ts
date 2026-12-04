import type { ApiMoney } from "@/lib/format/money";

/** One holding as the portfolio API sends it. Cost and value are separate; an unvalued holding has
 * no value, and is never shown as ₹0. */
export interface HoldingView {
  id: string;
  kind: string;
  display_name: string;
  state: "active" | "closed";
  currency: string;
  instrument_id: string | null;
  metal_item_id?: string | null;
  pledged?: boolean;
  last4: string | null;
  foreign_asset: boolean;
  asset_class: string | null;
  quantity: string | null;
  cost: ApiMoney | null;
  value: ApiMoney | null;
  gain: ApiMoney | null;
  value_status: string | null;
  value_source: string | null;
  value_date: string | null;
  value_note: string | null;
  stale: boolean;
  unvalued: boolean;
  value_inr: ApiMoney | null;
}

export interface PortfolioSummary {
  as_of: string;
  holdings: HoldingView[];
  total_cost: ApiMoney | null;
  total_value: ApiMoney | null;
  total_gain: ApiMoney | null;
  valued_count: number;
  unvalued_count: number;
  unvalued: { id: string; display_name: string; reason: string }[];
  stale_count: number;
  label: string;
}

export const SOURCE_WORDS: Record<string, string> = {
  statement: "From a statement",
  official_price: "From a published price",
  owner_estimate: "Your own estimate",
};

/** Where a value came from, in words. */
export function sourceWords(source: string | null): string {
  return source ? (SOURCE_WORDS[source] ?? source.replace(/_/g, " ")) : "No source";
}

export interface ReturnsResult {
  period: string;
  start: string | null;
  end: string;
  basis: string;
  xirr: string | null;
  xirr_reason: string | null;
  cagr: string | null;
  absolute: string | null;
  label: string;
}

export interface AllocationView {
  as_of: string;
  view: string;
  total: ApiMoney;
  classes: { asset_class: string; value: ApiMoney; percent: string }[];
  unvalued: unknown[];
  target: Record<string, string>;
  drift: { asset_class: string; actual_percent: string; target_percent?: string }[];
}

/** A rate shown with its % sign, or the word Unknown: never 0% for a rate that couldn't be worked out. */
export function percentWords(rate: string | null): string {
  return rate === null ? "Unknown" : `${rate}%`;
}

/** Asset-class codes in plain words. */
export function classWords(code: string): string {
  const words = code.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export interface LotRow {
  origin_id: string;
  acquired_on: string;
  original_units: string;
  remaining_units: string;
  cost: string;
  unit_cost: string | null;
  bonus: boolean;
  holding_period_days: number;
}

export interface SipRow {
  id: string;
  holding_name: string;
  amount: string;
  day_of_month: number;
  status: string;
  origin: string;
  start_date: string;
  end_date: string | null;
  instalments_made: number;
  months_missed: string[];
  status_source: string;
  note: string | null;
}

export interface RetirementRow {
  holding_id: string;
  scheme: string;
  tier: string | null;
  display_name: string;
  balance: string | null;
  balance_status: string | null;
  as_of: string | null;
  contributions_this_fy: string;
  maturity_or_vesting_date: string | null;
}

export interface DiscrepancyRow {
  id: string;
  holding_id: string;
  as_of: string;
  statement_quantity: string;
  platform_quantity: string;
  status: string;
}

export interface CashLegRow {
  transaction: { id: string; type: string; trade_date: string; description?: string | null };
  auto_linkable: boolean;
  candidates: { entry_id: string; line_no: number }[];
}

/** Holding period in words: "2 years, 3 months" or "40 days". */
export function holdingPeriodWords(days: number): string {
  if (days < 60) return `${days} day${days === 1 ? "" : "s"}`;
  const months = Math.round(days / 30.4375);
  const years = Math.floor(months / 12);
  const rest = months % 12;
  const parts = [];
  if (years > 0) parts.push(`${years} year${years === 1 ? "" : "s"}`);
  if (rest > 0) parts.push(`${rest} month${rest === 1 ? "" : "s"}`);
  return parts.join(", ");
}

/** A SIP's state in plain words. */
export function sipStatusWords(status: string): string {
  return (
    (
      { detected: "Looks like a SIP", active: "Active", paused: "Paused", ended: "Ended" } as Record<
        string,
        string
      >
    )[status] ?? status
  );
}
