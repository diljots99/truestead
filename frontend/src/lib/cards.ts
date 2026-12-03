/** Credit-card wording and response shapes (F19). Plain words: DESIGN_RULES.md "Voice". */
import type { ApiMoney } from "@/lib/format/money";

export const BILL_STATUS_WORDS: Record<string, string> = {
  due: "Due",
  partly_paid: "Partly paid",
  minimum_paid: "Minimum paid",
  overdue: "Overdue",
  paid_in_full: "Paid in full",
  nothing_due: "Nothing due",
  due_date_unknown: "Due date unknown",
};

export const CHARGE_TYPE_WORDS: Record<string, string> = {
  annual_joining_fee: "Annual or joining fee",
  interest_revolving: "Interest on unpaid bills",
  late_fee: "Late payment fee",
  over_limit_fee: "Over-limit fee",
  emi_interest: "EMI interest",
  emi_processing_foreclosure_fee: "EMI processing or pre-closure fee",
  cash_advance_fee: "Cash advance fee",
  forex_markup: "Foreign currency markup",
  fuel_surcharge: "Fuel surcharge",
  fuel_surcharge_waiver: "Fuel surcharge waiver",
  other_fee: "Other fee",
  tax_on_charge: "GST on charges",
  cashback: "Cashback",
  reward_redemption: "Reward redemption",
};

export const FLAG_WORDS: Record<string, string> = {
  payment_not_confirmed: "A payment is waiting to be matched with its other side, so it is not counted yet.",
  points_chain_broken: "The reward points on this statement do not add up.",
  points_not_continuous: "These points do not start where the last statement ended.",
  principal_mismatch: "The issuer's remaining EMI principal differs from the plan.",
};

export interface CardBill {
  statement_id: string;
  account_id: string;
  card: { nickname: string; last4: string | null };
  status: string;
  on_time: boolean | null;
  due_date: string | null;
  total_due: ApiMoney;
  minimum_due: ApiMoney | null;
  applied: ApiMoney | null;
  remaining: ApiMoney | null;
  unconfirmed?: ApiMoney | null;
  fact_status: string;
  interest_warning: boolean;
  flags: string[];
  payments: { entry_id: string; date: string; amount: ApiMoney }[];
  credits_received?: { entry_id: string; date: string; amount: ApiMoney }[];
  estimate: {
    label: string;
    method: string;
    monthly_rate: string;
    interest: ApiMoney;
    gst: ApiMoney;
    total: ApiMoney;
  } | null;
  actual_vs_estimate?: { actual: ApiMoney; estimate: ApiMoney; difference: ApiMoney } | null;
}

export interface CardSummaryView {
  account_id: string;
  nickname: string;
  last4: string | null;
  network: string | null;
  state: string;
  variant: string | null;
  limit: ApiMoney | null;
  utilisation: { percent: string | null; state: "unknown" | "within" | "over" };
  owed: {
    billed: ApiMoney;
    unbilled: ApiMoney;
    emi_unbilled: ApiMoney;
    total: ApiMoney;
    emi_derived: boolean;
  };
  latest_bill: CardBill | null;
  holders: { person_id: string; name: string; legal_pct: string; responsibility_pct: string }[];
}

export interface EmiPlanView {
  id: string;
  state: string;
  principal: ApiMoney;
  annual_rate: string | null;
  tenure_months: number | null;
  instalment_amount: ApiMoney | null;
  instalments_billed: number;
  instalments_remaining: number | null;
  remaining_principal: ApiMoney;
  remaining_principal_status: string;
  computed_remaining_principal: ApiMoney;
  principal_mismatch: { computed: ApiMoney; issuer: ApiMoney } | null;
  fact_status: string;
}

export interface PointsRow {
  statement_date: string;
  opening: number | null;
  earned: number | null;
  redeemed: number | null;
  expired: number | null;
  closing: number | null;
  chain_ok: boolean;
  continues_previous: boolean | null;
}

export interface CostReport {
  nickname: string;
  types: { charge_type: string; kind: "cost" | "benefit"; total: ApiMoney; entry_ids: string[] }[];
  costs: ApiMoney;
  benefits: ApiMoney;
  net_cost: ApiMoney;
  needs_type: string[];
}

/** "Derived" for the fact badge: the API sends it in lower case. */
export function factWord(status: string | null | undefined): string | null {
  return status ? status.charAt(0).toUpperCase() + status.slice(1) : null;
}

export function billStatusWords(status: string, onTime: boolean | null = null): string {
  const base = BILL_STATUS_WORDS[status] ?? "Unknown";
  if (status === "paid_in_full" && onTime !== null) return onTime ? `${base}, on time` : `${base}, late`;
  return base;
}
