import type { ApiMoney } from "@/lib/format/money";

/** What the credit API sends (typed here, like the other feature pages, until the schema is regenerated). */
export interface Score {
  status: "scored" | "no_score_insufficient_history";
  value: number | null;
  scale_min: number | null;
  scale_max: number | null;
}

export interface ReportRow {
  id: string;
  member_id: string;
  bureau: string | null;
  report_date: string | null;
  score: Score;
  state: string;
  age_days: number | null;
}

export interface ReportDetail extends ReportRow {
  reading_check: { passed: boolean };
  unknown_account_count: number;
  possible_match_count: number;
  flag_counts: Record<string, number>;
  uncovered_kinds: string[];
  synthetic_only: boolean;
  identity_check: string;
  cross_check_done: boolean;
}

export interface AccountRow {
  id: string;
  lender_name: string;
  bureau_account_type: string;
  number_masked: string | null;
  current_balance: ApiMoney | null;
  credit_limit: ApiMoney | null;
  bureau_status: string | null;
  match_state: "matched" | "possible_match" | "unknown" | "not_applicable";
  guarantee_note: string | null;
  open_flag_count: number;
}

export interface FlagRow {
  id: string;
  kind: string;
  severity: string;
  state: string;
  details: Record<string, unknown>;
}

export interface SuggestionRow {
  id: string;
  rule_id: string;
  rule_version: string;
  rule_description: string;
  text: string;
  facts: { name: string; value: string; source: string }[];
  state: string;
}

export interface HistorySeries {
  member_id: string;
  bureau: string;
  scale_min: number;
  scale_max: number;
  refresh_overdue: boolean;
  latest_report_age_days: number | null;
  points: { report_id: string; report_date: string; score: Score }[];
}

const BUREAUS: Record<string, string> = {
  cibil: "CIBIL",
  experian: "Experian",
  equifax: "Equifax",
  crif: "CRIF High Mark",
};

export function bureauLabel(bureau: string | null): string {
  return bureau ? (BUREAUS[bureau] ?? bureau) : "Unknown bureau";
}

const KINDS: Record<string, string> = {
  unknown_account: "An account you do not recognise",
  possible_match_unconfirmed: "A match to confirm",
  balance_difference: "Balance differs from your records",
  late_payment: "A late payment",
  adverse_status: "An adverse status",
  overdue_amount: "An overdue amount",
  closed_reported_open: "Closed here, still open on the report",
  unrecognised_enquiry: "An enquiry you did not make",
  missing_from_report: "In your records, not on the report",
  guarantor_or_joint: "A guarantee or joint account",
  high_utilisation: "High card utilisation",
  identity_mismatch: "Name or PAN differs",
  report_refresh_overdue: "A new report is due",
};

export function flagLabel(kind: string): string {
  return KINDS[kind] ?? kind.replaceAll("_", " ");
}

const MATCH: Record<string, string> = {
  matched: "Matches your records",
  possible_match: "Possible match, please confirm",
  unknown: "Not in your records",
  not_applicable: "Not expected in your records",
};

export function matchLabel(state: string): string {
  return MATCH[state] ?? state;
}

export function matchTone(state: string): "success" | "warning" | "danger" | "info" {
  if (state === "matched") return "success";
  if (state === "possible_match") return "warning";
  if (state === "unknown") return "danger";
  return "info";
}

export function scoreText(score: Score): string {
  if (score.status !== "scored" || score.value === null) return "No score yet";
  return `${score.value}`;
}

export function scaleText(score: Score): string {
  return score.scale_min !== null && score.scale_max !== null
    ? `out of ${score.scale_min} to ${score.scale_max}`
    : "";
}

/** Positions for a score series: x by order, y by the bureau's own scale (never a shared one). */
export function chartPoints(
  series: HistorySeries,
  width: number,
  height: number,
): { x: number; y: number; label: string }[] {
  const scored = series.points.filter((p) => p.score.value !== null);
  const span = Math.max(series.scale_max - series.scale_min, 1);
  return scored.map((p, i) => ({
    x: scored.length === 1 ? width / 2 : (i / (scored.length - 1)) * width,
    y: height - (((p.score.value as number) - series.scale_min) / span) * height,
    label: `${p.report_date}: ${p.score.value}`,
  }));
}
