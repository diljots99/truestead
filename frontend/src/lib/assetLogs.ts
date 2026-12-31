import Decimal from "decimal.js";

import type { AssetView } from "@/lib/assets";
import type { ApiMoney } from "@/lib/format/money";

/** How soon before an end date a cover or paper counts as "needs attention" (days). */
export const LEAD_DAYS = 30;
/** The prototype's "high value" line for appliances. */
export const HIGH_VALUE = 20000;

export interface CoverRow {
  id: string;
  kind: "manufacturer_warranty" | "extended_warranty" | "amc";
  provider: string | null;
  start_date: string;
  end_date: string | null;
  cost: ApiMoney | null;
  renewal_cost: ApiMoney | null;
  visits: { included: number | null; used: number; remaining: number | null; extra: number } | null;
  state: string;
}
export interface ExpiryRow {
  id: string;
  kind: string;
  due_date: string;
  days_left: number;
  state: "ok" | "due_soon" | "expired";
}
export interface ValuationRow {
  id: string;
  value: ApiMoney;
  method: string;
  source: string;
  value_date: string;
  status: string;
}

export const daysUntil = (iso: string, today: string): number =>
  Math.round((Date.parse(iso) - Date.parse(today)) / 864e5);

export interface Badge {
  tone: "neutral" | "success" | "warning" | "danger";
  text: string;
}

/** The prototype's `covB`: None, Ended, Ends soon (with days), or Until. */
export function coverBadge(end: string | null | undefined, today: string, lead = LEAD_DAYS, endedTone: "neutral" | "warning" | "danger" = "neutral"): Badge {
  if (!end) return { tone: "neutral", text: "None" };
  const d = daysUntil(end, today);
  const date = fmt(end);
  if (d < 0) return { tone: endedTone, text: `Ended ${date}` };
  if (d <= lead) return { tone: "warning", text: `Ends ${date} (${d} days)` };
  return { tone: "success", text: `Until ${date}` };
}

function fmt(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return `${d} ${["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][m - 1]} ${y}`;
}

const latest = (covers: CoverRow[], kinds: CoverRow["kind"][]): CoverRow | undefined =>
  covers
    .filter((c) => kinds.includes(c.kind))
    .sort((a, b) => (b.end_date ?? "9999").localeCompare(a.end_date ?? "9999"))[0];

export const warrantyOf = (covers: CoverRow[]) => latest(covers, ["manufacturer_warranty", "extended_warranty"]);
export const amcOf = (covers: CoverRow[]) => latest(covers, ["amc"]);

/** Plain reasons an appliance needs you: a warranty or AMC ending soon, or an AMC that has ended. */
export function applianceAlerts(covers: CoverRow[], today: string): string[] {
  const out: string[] = [];
  const w = warrantyOf(covers);
  if (w?.end_date) {
    const d = daysUntil(w.end_date, today);
    if (d >= 0 && d <= LEAD_DAYS) out.push(`Warranty ends ${fmt(w.end_date)}`);
  }
  const c = amcOf(covers);
  if (c?.end_date) {
    const d = daysUntil(c.end_date, today);
    if (d < 0) out.push(`AMC ended ${fmt(c.end_date)}`);
    else if (d <= LEAD_DAYS) out.push(`AMC ends ${fmt(c.end_date)}`);
  }
  return out;
}

/** Plain reasons a vehicle needs you, from its papers' expiry dates. */
export function vehicleAlerts(expiries: ExpiryRow[]): string[] {
  const word: Record<string, string> = { insurance: "Insurance", pollution: "Pollution certificate", registration: "Registration", fitness: "Fitness certificate", other: "Another paper" };
  return expiries
    .filter((e) => e.state !== "ok")
    .map((e) => (e.state === "expired" ? `${word[e.kind] ?? e.kind} ended ${fmt(e.due_date)}` : `${word[e.kind] ?? e.kind} ends ${fmt(e.due_date)} (${e.days_left} days)`));
}

export const costOf = (a: AssetView): Decimal | null => (a.cost ? new Decimal(a.cost.amount) : null);
export const valueOf = (a: AssetView): Decimal | null => (a.current_value.value ? new Decimal(a.current_value.value.amount) : null);
export const isHighValue = (a: AssetView): boolean => (costOf(a)?.gte(HIGH_VALUE) ?? false);

export const APPLIANCE_FILTERS = [
  { id: "all", label: "All" },
  { id: "high", label: "High value (₹20,000 and above)" },
  { id: "attention", label: "Needs attention" },
  { id: "warranty", label: "Under warranty" },
] as const;
export type ApplianceFilter = (typeof APPLIANCE_FILTERS)[number]["id"];
