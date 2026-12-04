import type {
  Accuracy,
  AccuracyRecord,
  Assumption,
  BalancePoint,
  Comparison,
  DisposableMonth,
  Flag,
  Horizon,
  Position,
  Provenance,
  Range,
  YearEnd,
} from "@/lib/forecast";

export const inr = (amount: string) => ({ amount, currency: "INR" });
export const range = (e: string, l = e, h = e): Range => ({ expected: inr(e), low: inr(l), high: inr(h) });

export const provenance = (over: Partial<Provenance> = {}): Provenance => ({
  label: "projection",
  run_id: "r1",
  as_of: "2026-11-30",
  computed_at: "2026-11-30T06:30:00Z",
  assumptions_url: "/forecast/assumptions",
  status: "current",
  stale_reason: null,
  ...over,
});

export const horizon = (key = "d30"): Horizon => ({
  key,
  date: "2026-12-30",
  ...range("100000", "90000", "110000"),
});

export const flag = (over: Partial<Flag> = {}): Flag => ({
  account_id: "a1",
  kind: "negative",
  state: "open",
  first_breach_date: "2026-12-10",
  last_breach_date: "2026-12-24",
  shortfall: inr("20000.00"),
  lowest_balance: inr("-20000.00"),
  threshold: inr("0.00"),
  cause: { source_ref: "obligation:rent", name: "Rent", amount: inr("70000.00") },
  suggestion: {
    label: "guidance",
    covered: true,
    amount: "20000.00",
    from_account_id: "a2",
    by_date: "2026-12-09",
    text: "Move ₹20,000.00 by 9 Dec 2026.",
  },
  ...over,
});

export const point = (
  date: string,
  e: string,
  l = e,
  h = e,
  series = "total_responsibility",
): BalancePoint => ({
  date,
  granularity: "month_end",
  series,
  account_id: null,
  balance: range(e, l, h),
  lowest_in_period: null,
});

export const month = (over: Partial<DisposableMonth> = {}): DisposableMonth => ({
  month: "2026-12",
  income: range("180000.00"),
  committed: { total: inr("65500.00"), items: [{ name: "Rent", source_ref: "r", amount: inr("40000.00") }] },
  disposable_income: range("114500.00", "100000.00", "120000.00"),
  planned_investing: [],
  ...over,
});

export const position = (): Position => ({
  ...provenance(),
  on: "2027-05-31",
  net_worth: range("1000000.00", "950000.00", "1050000.00"),
  liquid_money: range("300000.00"),
  loan_outstanding: inr("100000.00"),
});

export const year = (): YearEnd => ({
  ...provenance(),
  financial_year: "2026-27",
  ends_on: "2027-03-31",
  actual_to_date: inr("250000.00"),
  projected_remaining: range("100000.00", "80000.00", "120000.00"),
  expected_total: range("350000.00", "330000.00", "370000.00"),
});

export const assumption = (over: Partial<Assumption> = {}): Assumption => ({
  key: "k1",
  kind: "balance",
  text: "HDFC Savings starts at ₹50,000.00.",
  value: "50000.00",
  source_ref: "",
  as_of: "2026-11-30",
  ...over,
});

export const comparison = (over: Partial<Comparison> = {}): Comparison => ({
  ...provenance(),
  scenario_id: "s1",
  base_unchanged: true,
  not_applying: [],
  horizons: [{ key: "d30", base: range("100000"), scenario: range("120000"), difference: inr("20000.00") }],
  new_flags: [],
  cleared_flags: [],
  ...over,
});

export const accuracy = (over: Partial<Accuracy> = {}): Accuracy => ({
  label: "projection",
  comparisons: 2,
  enough_history: false,
  message: "Not enough history yet",
  ...over,
});

export const record = (over: Partial<AccuracyRecord> = {}): AccuracyRecord => ({
  id: "x1",
  made_on: "2026-10-05",
  due_on: "2026-11-04",
  projected: range("100000.00"),
  actual: inr("98000.00"),
  error: inr("2000.00"),
  within_range: true,
  status: "measured",
  reason: null,
  causes: [],
  ...over,
});
