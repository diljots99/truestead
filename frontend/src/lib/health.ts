import Decimal from "decimal.js";

import { formatMoney } from "@/lib/format/money";

/** Shapes and wording for the financial health score (F13). Numbers arrive as exact decimal strings. */

export type Status = "complete" | "partial" | "none";

export interface Gap {
  next_threshold: string | null;
  next_score: string | null;
  input_key: string | null;
  change: string | null;
  change_unit: string | null;
  statement: string;
}

export interface Component {
  key: string;
  title: string;
  status: "known" | "unknown" | "not_weighted";
  unknown_reason: string | null;
  unknown_message: string | null;
  metric: string | null;
  metric_unit: string;
  score: string | null;
  weight_pct: string;
  effective_weight_pct: string | null;
  contribution: string | null;
  is_stale: boolean;
  stale_accounts: { account_id: string; name: string; last_reconciled: string | null }[];
  window: { start: string; end: string } | null;
  notes: string[];
  gap: Gap | null;
}

export interface Score {
  as_of: string;
  is_month_to_date: boolean;
  status: Status;
  score: string | null;
  score_display: number | null;
  known_weight_pct: string;
  completeness_label: string;
  weakest_component: string | null;
  facts_changed: boolean;
  settings: { version_no: number; effective_from: string; weights: Record<string, string> };
  components: Component[];
  guidance_label: string;
}

export interface Input {
  key: string;
  label: string;
  value: string | null;
  unit: string;
  fact_status: string;
  source_module: string;
  drill_down: string | null;
  as_of: string | null;
  held_by_other: boolean;
}

export interface ComponentDetail {
  result: Component;
  bands: BandPoint[];
  inputs: Input[];
  settings: Score["settings"];
}

export interface BandPoint {
  threshold: string;
  score: string;
}

export interface Settings {
  version_no: number;
  effective_from: string;
  origin: string;
  note: string | null;
  weights: Record<string, string>;
  bands: { component_key: string; points: BandPoint[] }[];
}

export interface HistoryItem {
  month_end: string;
  status: Status;
  score_display: number | null;
  known_weight_pct: string;
  settings_version_no: number | null;
  facts_changed: boolean;
  components: { key: string; status: string; score: string | null; contribution: string | null }[];
}

export interface History {
  settings_view: "at_time" | "current";
  items: HistoryItem[];
  next_cursor: string | null;
}

export interface Explanation {
  month_end: string;
  previous_month_end: string;
  settings_view: string;
  settings_changed: boolean;
  change: number | null;
  note: string | null;
  parts: { component_key: string; delta: number; reason: string; input_changes: unknown[] }[];
}

/** The score's band in words, so the number is never the only signal. */
export function bandLabel(display: number | null): string {
  if (display === null) return "No score yet";
  if (display >= 80) return "Strong";
  if (display >= 60) return "Good";
  if (display >= 40) return "Fair";
  return "Needs attention";
}

const UNKNOWN_WORDS: Record<string, string> = {
  no_income: "No income is recorded for this period.",
  no_assets: "No assets are recorded yet.",
  no_investment_valuations: "Your investments have no recorded values yet.",
  loan_emi_unknown: "A loan has no known repayment amount.",
  no_targets_set: "No targets are set yet.",
  no_credit_report: "No credit score is recorded yet.",
  no_active_goals: "There are no active goals.",
  provider_not_available: "This part is not tracked yet.",
};

export function unknownWords(code: string | null, message: string | null): string {
  return (
    message ?? (code ? (UNKNOWN_WORDS[code] ?? "We can't work this out yet.") : "We can't work this out yet.")
  );
}

/** A metric as people read it: ratios as percentages, months, points, or rupees. Never zero for unknown. */
export function metricWords(value: string | null, unit: string): string {
  if (value === null) return "Unknown";
  const d = new Decimal(value);
  if (unit === "ratio") return `${d.mul(100).toDecimalPlaces(1, Decimal.ROUND_HALF_UP).toString()}%`;
  if (unit === "months") return `${d.toDecimalPlaces(1, Decimal.ROUND_HALF_UP).toString()} months`;
  if (unit === "points") return `${d.toDecimalPlaces(0, Decimal.ROUND_HALF_UP).toString()} points`;
  return formatMoney({ amount: d.toFixed(2, Decimal.ROUND_HALF_UP), currency: "INR" }).text;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2026-11-30" as "30 Nov 2026". */
export function dateWords(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return `${d} ${MONTHS[m - 1]} ${y}`;
}

/** The weights as typed, added exactly. Blank or invalid entries count as zero in the running total. */
export function weightTotal(weights: Record<string, string>): Decimal {
  return Object.values(weights).reduce((sum, w) => {
    try {
      return sum.plus(new Decimal(w === "" ? "0" : w));
    } catch {
      return sum;
    }
  }, new Decimal(0));
}

export function weightsOk(weights: Record<string, string>): boolean {
  return weightTotal(weights).equals(100);
}

/** Points for the band curve on a 0 to 1 box (threshold left to right, score bottom to top). */
export function curvePoints(bands: BandPoint[], width: number, height: number): string {
  if (bands.length === 0) return "";
  const xs = bands.map((b) => new Decimal(b.threshold));
  const lo = Decimal.min(...xs);
  const span = Decimal.max(...xs).minus(lo);
  return bands
    .map((b) => {
      const x = span.isZero() ? 0 : new Decimal(b.threshold).minus(lo).div(span).mul(width).toNumber();
      const y = height - new Decimal(b.score).div(100).mul(height).toNumber();
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}
