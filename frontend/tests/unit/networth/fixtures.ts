import type {
  BalanceSheet,
  CashFlow,
  Dashboard,
  Explanation,
  Freshness,
  History,
  HistoryPoint,
  Liquidity,
  Line,
  StatusSplit,
} from "@/lib/networth";

export const inr = (amount: string) => ({ amount, currency: "INR" });

export const split = (over: Partial<StatusSplit> = {}): StatusSplit => ({
  verified: inr("0.00"),
  derived: inr("0.00"),
  inferred: inr("0.00"),
  estimated: inr("0.00"),
  unknown_count: 0,
  ...over,
});

export const line = (over: Partial<Line> = {}): Line => ({
  key: "bank_account",
  side: "asset",
  label: "Bank accounts",
  amount: inr("150000.00"),
  cost: null,
  item_count: 2,
  unknown_count: 0,
  status_split: split({ verified: inr("100000.00"), inferred: inr("50000.00") }),
  oldest_valuation_date: "2026-11-30",
  newest_valuation_date: "2026-11-30",
  children: [],
  ...over,
});

export const sheet = (over: Partial<BalanceSheet> = {}): BalanceSheet => ({
  assets_total: inr("150000.00"),
  liabilities_total: inr("20000.00"),
  net_worth: inr("130000.00"),
  excludes_assets: 0,
  excludes_liabilities: 0,
  complete: true,
  nothing_recorded: false,
  asset_lines: [line()],
  liability_lines: [],
  assets_status_split: split({ verified: inr("100000.00"), inferred: inr("50000.00") }),
  liabilities_status_split: split(),
  unknown_items: [],
  unavailable_sources: [],
  ...over,
});

export const liquidity = (over: Partial<Liquidity> = {}): Liquidity => {
  const tier = (amount: string, n = 1, u = 0) => ({ amount: inr(amount), item_count: n, unknown_count: u });
  return {
    as_of: "2026-11-30",
    immediately_available: inr("150000.00"),
    accessible_with_notice: inr("0.00"),
    locked: inr("0.00"),
    tiers: {
      immediately_available: tier("150000.00", 2),
      accessible_with_notice: tier("0.00", 0),
      locked: tier("0.00", 0),
    },
    dues_window_days: 30,
    dues_total: inr("5000.00"),
    dues: [],
    dues_unknown: [],
    available_after_dues: inr("145000.00"),
    unbilled_card_note: null,
    ...over,
  };
};

export const flow = (over: Partial<CashFlow> = {}): CashFlow => ({
  month: "2026-11",
  month_to_date: false,
  income_take_home: inr("100000.00"),
  contributions: [],
  income: inr("100000.00"),
  expenses: inr("75000.00"),
  net_savings: inr("25000.00"),
  savings_rate: "0.2500",
  savings_rate_take_home_only: "0.2500",
  where_it_went: null,
  includes_uncategorised: inr("0.00"),
  triage_link: null,
  unknown_contribution_months: [],
  unknown_contribution_notice: null,
  ...over,
});

export const freshness = (over: Partial<Freshness> = {}): Freshness => ({
  as_of: "2026-11-30",
  complete_to: "2026-10-31",
  stale_after_days: 35,
  stale_accounts: [],
  uncategorised_count: 0,
  triage_link: null,
  ...over,
});

export const dashboard = (over: Partial<Dashboard> = {}): Dashboard => ({
  scope: "household",
  basis: "legal",
  as_of: "2026-11-30",
  is_past: false,
  locked_through: null,
  generated_at: "2026-11-30T10:00:00+05:30",
  balance_sheet: sheet(),
  liquidity: liquidity(),
  cash_flow: flow(),
  freshness: freshness(),
  forecast: null,
  changed_since_viewed: [],
  not_yet_tracked: [],
  ...over,
});

export const pt = (end: string, net: string | null, over: Partial<HistoryPoint> = {}): HistoryPoint => ({
  period_end: end,
  assets: net ? inr(net) : null,
  liabilities: net ? inr("0.00") : null,
  net_worth: net ? inr(net) : null,
  nothing_recorded: net === null,
  incomplete: false,
  incomplete_reason: null,
  changed_since_viewed: false,
  ...over,
});

export const history = (points: HistoryPoint[]): History => ({
  granularity: "month",
  points,
  unavailable_sources: [],
});

export const explanation = (over: Partial<Explanation> = {}): Explanation => ({
  period_start: "2026-10-31",
  period_end: "2026-11-30",
  opening_net_worth: inr("100000.00"),
  closing_net_worth: inr("130000.00"),
  change: inr("30000.00"),
  net_savings: inr("25000.00"),
  investment_value_change: inr("3000.00"),
  other_changes: [{ cause: "other", amount: inr("2000.00") }],
  investment_flows_known: true,
  check: inr("0.00"),
  ...over,
});
