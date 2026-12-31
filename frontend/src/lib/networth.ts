import Decimal from "decimal.js";

import type { ApiMoney } from "@/lib/format/money";

/** The dashboard API's shapes (specs/010-net-worth-dashboard/contracts/openapi.yaml). An amount of
 * null is Unknown, never zero. */
export interface StatusSplit {
  verified: ApiMoney;
  derived: ApiMoney;
  inferred: ApiMoney;
  estimated: ApiMoney;
  unknown_count: number;
}

export interface Line {
  key: string;
  side: "asset" | "liability";
  label: string;
  amount: ApiMoney;
  cost: ApiMoney | null;
  item_count: number;
  unknown_count: number;
  status_split: StatusSplit;
  oldest_valuation_date: string | null;
  newest_valuation_date: string | null;
  children: Line[];
}

export interface UnknownItem {
  item_id: string;
  source: string;
  label: string;
  side: string;
  reason: { code: string; message: string; fix_link: string | null };
}

export interface BalanceSheet {
  assets_total: ApiMoney;
  liabilities_total: ApiMoney;
  net_worth: ApiMoney;
  excludes_assets: number;
  excludes_liabilities: number;
  complete: boolean;
  nothing_recorded: boolean;
  asset_lines: Line[];
  liability_lines: Line[];
  assets_status_split: StatusSplit;
  liabilities_status_split: StatusSplit;
  unknown_items: UnknownItem[];
  unavailable_sources: string[];
}

export interface Tier {
  amount: ApiMoney;
  item_count: number;
  unknown_count: number;
}

export interface Due {
  id: string;
  label: string;
  due_date: string;
  amount: ApiMoney | null;
  billed_card: boolean;
  link: string | null;
}

export interface Liquidity {
  as_of: string;
  immediately_available: ApiMoney;
  accessible_with_notice: ApiMoney;
  locked: ApiMoney;
  tiers: Record<"immediately_available" | "accessible_with_notice" | "locked", Tier>;
  dues_window_days: number;
  dues_total: ApiMoney;
  dues: Due[];
  dues_unknown: Due[];
  available_after_dues: ApiMoney;
  unbilled_card_note: ApiMoney | null;
}

export interface Contribution {
  kind: string;
  amount: ApiMoney | null;
  counted: boolean;
  status: string;
  source_ref: string | null;
}

export interface WhereItWent {
  net_invested: ApiMoney | null;
  loan_principal_repaid: ApiMoney | null;
  change_in_cash: ApiMoney | null;
  difference: ApiMoney;
  difference_causes: { cause: string; amount: ApiMoney }[];
}

export interface CashFlow {
  month: string;
  month_to_date: boolean;
  income_take_home: ApiMoney;
  contributions: Contribution[];
  income: ApiMoney;
  expenses: ApiMoney;
  net_savings: ApiMoney;
  savings_rate: string | null;
  savings_rate_take_home_only: string | null;
  where_it_went: WhereItWent | null;
  includes_uncategorised: ApiMoney;
  triage_link: string | null;
  unknown_contribution_months: string[];
  unknown_contribution_notice: string | null;
}

export interface CashFlowSeries {
  months: CashFlow[];
  average_savings_rate: string | null;
}

export interface Freshness {
  as_of: string;
  complete_to: string | null;
  stale_after_days: number;
  stale_accounts: {
    account_id: string;
    label: string;
    last_reconciled_through: string | null;
    reason: string;
    coverage_link: string;
  }[];
  uncategorised_count: number;
  triage_link: string | null;
}

export type ForecastTile =
  | { available: false; reason: string; projection: false }
  | {
      available: true;
      reason: null;
      projection: true;
      projected_net_worth: ApiMoney;
      projected_available_money: ApiMoney;
      horizon_date: string | null;
      forecast_as_of: string | null;
      assumptions_link: string | null;
    };

export interface DashboardChange {
  kind: string;
  id: string;
  dated: string;
  created_at: string;
}

export interface Dashboard {
  scope: string;
  basis: "legal" | "responsibility";
  as_of: string;
  is_past: boolean;
  locked_through: string | null;
  generated_at: string;
  balance_sheet: BalanceSheet;
  liquidity: Liquidity;
  cash_flow: CashFlow;
  freshness: Freshness;
  forecast: ForecastTile | null;
  changed_since_viewed: DashboardChange[];
  not_yet_tracked: string[];
}

export interface HistoryPoint {
  period_end: string;
  assets: ApiMoney | null;
  liabilities: ApiMoney | null;
  net_worth: ApiMoney | null;
  nothing_recorded: boolean;
  incomplete: boolean;
  incomplete_reason: string | null;
  changed_since_viewed: boolean;
}

export interface History {
  granularity: "month" | "quarter" | "year";
  points: HistoryPoint[];
  unavailable_sources: string[];
}

export interface Explanation {
  period_start: string;
  period_end: string;
  opening_net_worth: ApiMoney;
  closing_net_worth: ApiMoney;
  change: ApiMoney;
  net_savings: ApiMoney;
  investment_value_change: ApiMoney;
  other_changes: { cause: string; amount: ApiMoney }[];
  investment_flows_known: boolean;
  check: ApiMoney;
}

export interface ShareGrant {
  id: string;
  grantee_person_id: string;
  granted_at: string;
  withdrawn_at: string | null;
  active: boolean;
}

export interface SharedView {
  grantor_name: string;
  as_of: string;
  net_worth: ApiMoney;
  assets: ApiMoney;
  liabilities: ApiMoney;
  net_savings: ApiMoney;
  savings_rate: string | null;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2026-11-30" as "30 Nov 2026" (brand rule), without any time-zone shifting. */
export function dateWords(iso: string): string {
  const [year, month, day] = iso.split("-").map(Number);
  return `${day} ${MONTHS[month - 1]} ${year}`;
}

/** "2026-11" as "Nov 2026". */
export function monthWords(month: string): string {
  const [year, number] = month.split("-").map(Number);
  return `${MONTHS[number - 1]} ${year}`;
}

/** A savings rate as a percentage ("0.2500" becomes "25%"); null means it has no meaning. */
export function rateWords(rate: string | null): string {
  if (rate === null) return "Not applicable";
  return `${new Decimal(rate).times(100).toDecimalPlaces(0, Decimal.ROUND_HALF_UP).toString()}%`;
}

export const REASON_WORDS: Record<string, string> = {
  no_published_price: "No published price yet",
  unknown_outstanding: "The amount you owe isn't known yet",
  unknown_opening_balance: "The opening balance isn't known yet",
  no_exchange_rate: "No exchange rate for this date",
  no_valuation: "No value recorded yet",
  source_unavailable: "This source couldn't be read just now",
};

export function reasonWords(code: string, message: string): string {
  return message || REASON_WORDS[code] || "Not known yet";
}

export const CAUSE_WORDS: Record<string, string> = {
  contributions_not_in_cash: "Contributions that never touched your bank",
  not_explained: "Not explained yet",
  market_change: "Market movement",
  other: "Other changes",
  // retirement contributions (UX-008): never show the raw key
  epf_employee: "Your EPF contribution",
  epf_employer: "Your employer's EPF contribution",
  nps_employee: "Your NPS contribution",
  nps_employer: "Your employer's NPS contribution",
  eps_employer: "Your employer's EPS contribution",
};

export function causeWords(cause: string): string {
  return CAUSE_WORDS[cause] ?? cause.replace(/_/g, " ");
}

export const KIND_WORDS: Record<string, string> = {
  bank_account: "Bank accounts",
  cash: "Cash",
  wallet: "Wallets",
  fixed_deposit: "Fixed deposits",
  recurring_deposit: "Recurring deposits",
  mutual_fund: "Mutual funds",
  stock: "Stocks",
  card: "Credit cards",
  loan: "Loans",
  investment: "Investments",
  card_billed: "Credit cards",
  home_loan: "Home loans",
};

export function trackedWords(kind: string): string {
  return KIND_WORDS[kind] ?? kind.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}

export interface Plotted {
  index: number;
  x: number;
  y: number | null;
  point: HistoryPoint;
}

/** Lay history points out in a width by height box. A point with no net worth gets y = null, so the
 * line breaks there instead of dropping to zero. */
export function plot(points: HistoryPoint[], width: number, height: number, pad = 8): Plotted[] {
  const values = points.map((p) => (p.net_worth ? new Decimal(p.net_worth.amount) : null));
  const known = values.filter((v): v is Decimal => v !== null);
  const low = known.length ? Decimal.min(...known) : new Decimal(0);
  const high = known.length ? Decimal.max(...known) : new Decimal(0);
  const span = high.minus(low);
  return points.map((point, index) => {
    const value = values[index];
    const x = points.length === 1 ? width / 2 : pad + (index * (width - 2 * pad)) / (points.length - 1);
    const y =
      value === null
        ? null
        : span.isZero()
          ? height / 2
          : pad + ((height - 2 * pad) * high.minus(value).toNumber()) / span.toNumber();
    return { index, x, y, point };
  });
}

/** Runs of consecutive plotted points that have a value, each drawn as its own line. */
export function runs(plotted: Plotted[]): Plotted[][] {
  const out: Plotted[][] = [];
  let current: Plotted[] = [];
  for (const p of plotted) {
    if (p.y === null) {
      if (current.length) out.push(current);
      current = [];
    } else {
      current.push(p);
    }
  }
  if (current.length) out.push(current);
  return out;
}

/** The query string for the dashboard controls: only what was chosen. */
export function dashboardQuery(params: { scope?: string; basis?: string; as_of?: string }): string {
  const q = new URLSearchParams();
  if (params.scope && params.scope !== "household") q.set("scope", params.scope);
  if (params.basis) q.set("basis", params.basis);
  if (params.as_of) q.set("as_of", params.as_of);
  const text = q.toString();
  return text ? `?${text}` : "";
}

/** The dates "why it changed" should cover for a history: its first and last recorded points, or null
 * when there are not two to compare. */
export function explanationRange(history: History | null): { from: string; to: string } | null {
  const recorded = history?.points.filter((p) => !p.nothing_recorded) ?? [];
  if (recorded.length < 2) return null;
  return { from: recorded[0].period_end, to: recorded[recorded.length - 1].period_end };
}
