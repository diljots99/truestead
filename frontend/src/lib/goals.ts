import Decimal from "decimal.js";

import { dateWords } from "@/lib/health";
import type { ApiMoney } from "@/lib/format/money";

export { dateWords };

/** Shapes and wording for financial goals (F14). Amounts arrive as exact decimal strings. */

export type FactStatus = "Verified" | "Derived" | "Inferred" | "Unknown";
export type Standing = "ahead" | "on_track" | "behind" | "overdue" | "unknown" | "none";

export interface ProgressSummary {
  counted: ApiMoney;
  percent: string | null;
  fact_status: FactStatus;
  source_count: number;
  has_unknown_sources: boolean;
  over_earmarked: boolean;
  no_money_linked: boolean;
}

export interface Goal {
  id: string;
  name: string;
  type: string;
  scope: "household" | "personal";
  shared: boolean;
  status: "active" | "achieved" | "spent" | "abandoned";
  target_kind: string;
  priority: number;
  achieved_on: string | null;
  closed_on: string | null;
  version: number;
  visible_progress: boolean;
  target_amount?: ApiMoney | null;
  effective_target?: ApiMoney | null;
  inflation_rate?: string | null;
  target_date?: string | null;
  planned_monthly?: ApiMoney | null;
  notes?: string | null;
  progress_summary?: ProgressSummary;
  status_estimate?: { label: "estimate"; status: Standing };
}

export interface SourceRow {
  source_type: string;
  source_id: string;
  earmark_id: string | null;
  name: string;
  last4: string | null;
  balance: ApiMoney | null;
  cost: ApiMoney | null;
  counted: ApiMoney | null;
  shortfall: ApiMoney | null;
  as_of: string | null;
  value_status: FactStatus;
  unknown_reason: string | null;
  ineligible: boolean;
  held_in_other_name: boolean;
}

export interface Progress {
  goal_id: string;
  as_of: string;
  counted: ApiMoney;
  target: { kind: string; entered: ApiMoney | null; effective: ApiMoney | null; inflation_note?: string };
  percent: string | null;
  fact_status: FactStatus;
  sources: SourceRow[];
  achieved_on: string | null;
  below_target_since_achievement: boolean;
  excludes_unknown_sources: boolean;
  no_money_linked: boolean;
  note: string;
}

export interface Assumption {
  kind: string;
  subject: string;
  value: string | null;
  origin: string;
  text: string;
}

export interface Run {
  projectable: boolean;
  reason: string | null;
  completion_month: string | null;
  months_from_now: number | null;
  monthly_contribution: ApiMoney | null;
}

export interface ProjectionSet {
  as_of: string;
  status: { status: Standing };
  projections: { basis: string; with_assumptions: Run; no_growth: Run; assumptions: Assumption[] }[];
  required: {
    months_to_target: number | null;
    with_assumptions: ApiMoney | null;
    no_growth: ApiMoney | null;
    remaining: ApiMoney;
    assumptions: Assumption[];
  };
  not_projectable_reason: string | null;
}

export interface ContributionMonth {
  month: string;
  /** Left out when a member sees only their own rows. */
  net_contribution?: ApiMoney;
  growth?: ApiMoney;
  unknown?: boolean;
  by_member: { person_id: string; net_contribution: ApiMoney }[];
}

export interface ContributionAverage {
  months_used: number;
  amount: ApiMoney | null;
}

const STANDING_WORDS: Record<Standing, string> = {
  ahead: "Ahead of plan",
  on_track: "On track",
  behind: "Behind plan",
  overdue: "Past its target date",
  unknown: "Can't be estimated yet",
  none: "No target date",
};

/** The estimated standing in words (always shown beside the "Estimate" label). */
export function standingWords(standing: Standing): string {
  return STANDING_WORDS[standing];
}

const BASIS_WORDS: Record<string, string> = {
  actual_average: "At your recent average",
  planned: "At the amount you planned",
};

export function basisWords(basis: string): string {
  return BASIS_WORDS[basis] ?? basis;
}

/** Percent progress in words; never a bare 0% when the target is unknown. */
export function percentWords(percent: string | null): string {
  return percent === null ? "No target amount yet" : `${percent}% of the target`;
}

/** The bar width for a percent, held between 0 and 100. */
export function barWidth(percent: string | null): number {
  if (percent === null) return 0;
  return Math.min(100, Math.max(0, Number(percent)));
}

const UNKNOWN_WORDS: Record<string, string> = {
  no_balance: "No balance has been recorded for this account yet.",
  no_published_price: "No price has been published for this holding yet.",
  account_closed: "This account is closed.",
  provider_not_available: "We can't read this right now.",
};

export function unknownWords(reason: string | null): string {
  return (reason && UNKNOWN_WORDS[reason]) || "We can't work out the value yet.";
}

export function monthWords(month: string): string {
  const [y, m] = month.split("-").map(Number);
  return dateWords(`${y}-${String(m).padStart(2, "0")}-01`).replace(/^1 /, "");
}

const REASON_WORDS: Record<string, string> = {
  beyond_50_years: "Not reached within 50 years at this pace.",
  not_reached_at_this_rate: "Not reached at this rate.",
};

export function runWords(run: Run): string {
  if (!run.projectable) return REASON_WORDS[run.reason ?? ""] ?? "Can't be estimated.";
  return run.completion_month ? `Reached around ${monthWords(run.completion_month)}.` : "Reached.";
}

/** A typed rate like "7.5" (percent) to the API's "0.075", or null when it isn't a number. */
export function rateFromPercent(text: string): string | null {
  const trimmed = text.trim().replace(/%$/, "");
  if (!/^-?\d+(\.\d+)?$/.test(trimmed)) return null;
  return new Decimal(trimmed).div(100).toFixed();
}

/** A rate from the API ("0.075") for display ("7.5%"). */
export function percentFromRate(rate: string): string {
  return `${new Decimal(rate).mul(100).toFixed()}%`;
}
