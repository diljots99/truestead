import type { ApiMoney } from "@/lib/format/money";

/** The loans API response shapes, typed here until the OpenAPI schema is regenerated (F05). */
export interface LoanView {
  id: string;
  financial_account_id: string;
  kind: string;
  nickname: string;
  last4: string | null;
  lifecycle: string;
  outstanding: ApiMoney | null;
  outstanding_status: "Verified" | "Derived" | "Unknown";
  as_of: string;
  next_due: string | null;
  emi_day?: number | null;
  held_in_someone_elses_name: boolean;
}

export interface LoanTotals {
  as_of: string;
  label: string;
  total_outstanding: ApiMoney;
  my_share: ApiMoney;
  unknown_count: number;
  card_emi_remaining: ApiMoney;
  card_emi_count: number;
}

export const KIND_LABEL: Record<string, string> = {
  home: "Home loan",
  personal: "Personal loan",
  gold: "Gold loan",
  vehicle: "Vehicle loan",
  education: "Education loan",
  loan_against_property: "Loan against property",
  credit_line: "Credit line",
  private_taken: "Borrowed from a person",
  private_given: "Lent to a person",
};

/** Plain words for a figure's status: Unknown is never shown as zero (FR-004). */
export function statusWords(status: LoanView["outstanding_status"]): string {
  if (status === "Verified") return "Verified against the lender's statement";
  if (status === "Derived") return "Worked out from what you recorded";
  return "Unknown: not enough is recorded";
}

export interface ScheduleRowView {
  due_date: string;
  kind: "fact" | "projection";
  emi: ApiMoney;
  interest: ApiMoney;
  principal: ApiMoney;
  closing: ApiMoney | null;
}

export interface ScheduleViewData {
  projection_available: boolean;
  reason: string | null;
  assumptions: string[];
  rows: ScheduleRowView[];
}

export interface LtvView {
  ltv_percent: string | null;
  status: "Derived" | "Unknown";
  reason: string | null;
  warning_percent: string;
  max_percent: string | null;
  warning_trigger_rate: ApiMoney | null;
  limit_trigger_rate: ApiMoney | null;
}

/** POST JSON to the loans API from the browser with the CSRF header and a fresh Idempotency-Key. */
export async function loansPost<T>(
  path: string,
  body: unknown,
  fetcher: typeof fetch = fetch,
  csrf = "",
): Promise<{ data: T | null; problem: string | null }> {
  const response = await fetcher(`/api/v1${path}`, {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "Idempotency-Key": crypto.randomUUID(),
      "X-CSRFToken": csrf,
    },
    body: JSON.stringify(body),
  });
  const json = (await response.json().catch(() => null)) as (T & { detail?: string }) | null;
  if (!response.ok) {
    return { data: null, problem: json?.detail ?? "Something went wrong. Try again in a moment." };
  }
  return { data: json, problem: null };
}

export interface RepaymentView {
  id: string;
  paid_on: string;
  kind: string;
  principal: ApiMoney;
  interest: ApiMoney;
  charges: ApiMoney;
  split_status: "Derived" | "Verified";
}

export interface TermView {
  id: string;
  effective_from: string;
  rate_kind: string;
  effective_rate: string | null;
  emi_amount: ApiMoney | null;
  tenure_months_remaining: number | null;
  change_kind: string;
  superseded: boolean;
}

export interface SoaRowView {
  id: string;
  row_no: number;
  row_date: string;
  kind: string;
  principal: ApiMoney;
  interest: ApiMoney;
}

export interface SoaView {
  id: string;
  state: string;
  period_start: string;
  period_end: string;
  opening_principal: ApiMoney;
  closing_principal: ApiMoney;
  implied_rate: string | null;
  rate_change_flag: boolean;
  rows: SoaRowView[];
}

export interface TaxSummaryView {
  financial_year: string;
  interest_paid: ApiMoney;
  principal_repaid: ApiMoney;
  purpose: string | null;
  certificate_interest: ApiMoney | null;
  difference_interest: ApiMoney | null;
  flagged: boolean;
}

export interface GuidanceViewData {
  suggested_instalment: ApiMoney | null;
  label: string;
  progress: "ahead" | "on_track" | "behind" | "no_target";
}

export const PROGRESS_WORDS: Record<GuidanceViewData["progress"], string> = {
  ahead: "You are ahead of the date you agreed.",
  on_track: "You are on track for the date you agreed.",
  behind: "You are behind the date you agreed.",
  no_target: "No date has been agreed.",
};
