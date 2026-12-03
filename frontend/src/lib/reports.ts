import type { ApiMoney } from "@/lib/format/money";

/** Shapes of the report API (specs/011-financial-reports/contracts/openapi.yaml). Money is a
 * two-decimal string; null means unknown, never zero. */
export type Cell = string | null;

export interface ReportColumn {
  key: string;
  label: string;
}

export interface ReportLine {
  key: string;
  label: string;
  level: number;
  values: Cell[];
  status: string;
  held_by_other: boolean;
  note: string | null;
  drill: Record<string, unknown> | null;
}

export interface ReportSection {
  key: string;
  label: string;
  lines: ReportLine[];
  subtotal: Cell[];
}

export interface ReportNote {
  code: string;
  severity: string;
  text: string;
}

export interface Statement {
  kind: string;
  title: string;
  columns: ReportColumn[];
  sections: ReportSection[];
  totals: Record<string, Cell[]>;
  notes: ReportNote[];
}

export interface ReportCheck {
  name: string;
  expected: Cell;
  actual: Cell;
  difference: Cell;
  ok: boolean;
}

export interface ReportStampData {
  generated_at: string;
  data_state: "final" | "provisional";
  to_date: boolean;
  incomplete: boolean;
  result_hash: string;
}

export interface GeneratedReport {
  statements: Statement[];
  checks: ReportCheck[];
  stamp: ReportStampData;
}

export const REPORT_TYPES = [
  { value: "income_expense", label: "Money in and out" },
  { value: "balance_sheet", label: "What you own and owe" },
  { value: "cash_flow", label: "Cash flow" },
  { value: "trial_balance", label: "Trial balance" },
  { value: "annual_pack", label: "Annual pack (every statement and schedule)" },
] as const;

export const COMPARISONS = [
  { value: "none", label: "No comparison" },
  { value: "previous_period", label: "Against the previous period" },
  { value: "same_period_last_year", label: "Against the same period last year" },
  { value: "monthly", label: "Month by month" },
] as const;

/** A report cell as money, or null when the value is unknown (shown as "Unknown"). */
export function cellMoney(cell: Cell | undefined): ApiMoney | null {
  return cell === null || cell === undefined ? null : { amount: cell, currency: "INR" };
}

export function failedChecks(report: Pick<GeneratedReport, "checks">): ReportCheck[] {
  return report.checks.filter((c) => !c.ok);
}

/** The plain-words state line under a report title. */
export function stampSummary(stamp: ReportStampData): string {
  const parts = [
    stamp.data_state === "final" ? "Final: every month is locked" : "Provisional: months may still change",
  ];
  if (stamp.to_date) parts.push("up to today");
  if (stamp.incomplete) parts.push("some figures are unknown");
  return parts.join(" · ");
}

export function buildParams(type: string, start: string, end: string, view: string, comparison = "none") {
  return {
    type,
    period: { kind: "custom", start, end },
    view,
    comparison,
    scope: { kind: "household" },
  };
}

/** First and last day of the month containing an ISO date. */
export function monthRange(iso: string): { start: string; end: string } {
  const [y, m] = iso.split("-").map(Number);
  const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const pad = (n: number) => String(n).padStart(2, "0");
  return { start: `${y}-${pad(m)}-01`, end: `${y}-${pad(m)}-${pad(last)}` };
}

export interface SavedReportSummary {
  id: string;
  name: string;
  type: string;
  saved_at?: string;
}

/** The plain-words title of a report type value. */
export function typeLabel(value: string): string {
  return REPORT_TYPES.find((t) => t.value === value)?.label ?? value;
}
