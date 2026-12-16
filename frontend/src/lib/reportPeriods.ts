/** Report periods (the prototype's This month, Last month, This financial year, Everything, Custom),
 * worked out on plain ISO dates so no time zone can move a day. */

export type PeriodKey = "month" | "last" | "fy" | "all" | "custom";

export const PERIODS: { id: PeriodKey; label: string }[] = [
  { id: "month", label: "This month" },
  { id: "last", label: "Last month" },
  { id: "fy", label: "This financial year" },
  { id: "all", label: "Everything recorded" },
  { id: "custom", label: "Custom dates" },
];

export interface Period {
  key: PeriodKey;
  label: string;
  from: string;
  to: string;
  /** The period before it, for comparison; null when there is nothing sensible to compare. */
  previous: { from: string; to: string } | null;
}

/** How far back "Everything recorded" looks: the most months the dashboard endpoints return. */
const ALL_MONTHS = 119;

const pad = (n: number) => String(n).padStart(2, "0");
const isDate = (s: string | undefined): s is string => !!s && /^\d{4}-\d{2}-\d{2}$/.test(s) && !Number.isNaN(Date.parse(s));
const iso = (d: Date) => d.toISOString().slice(0, 10);
const utc = (y: number, m: number, d: number) => iso(new Date(Date.UTC(y, m, d)));
const parts = (s: string) => s.split("-").map(Number) as [number, number, number];
const days = (from: string, to: string) => Math.round((Date.parse(to) - Date.parse(from)) / 864e5);

export function addDays(date: string, count: number): string {
  const [y, m, d] = parts(date);
  return utc(y, m - 1, d + count);
}

/** The first day of the month `offset` months from the one holding `date`. */
export function monthStart(date: string, offset = 0): string {
  const [y, m] = parts(date);
  return utc(y, m - 1 + offset, 1);
}

export function monthEnd(date: string, offset = 0): string {
  return addDays(monthStart(date, offset + 1), -1);
}

/** Every month ("YYYY-MM") that a date range touches, oldest first. */
export function monthsIn(from: string, to: string): string[] {
  const out: string[] = [];
  for (let start = monthStart(from); start <= to; start = monthStart(start, 1)) out.push(start.slice(0, 7));
  return out;
}

const NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2026-12" or "2026-12-31" as "Dec 26", short enough for an axis. */
export function monthTick(value: string): string {
  const [y, m] = parts(value);
  return `${NAMES[m - 1]} ${String(y).slice(2)}`;
}

/** The chosen period. Anything not understood is this financial year (April to March). */
export function periodFor(today: string, key: string | undefined, from?: string, to?: string): Period {
  const chosen = PERIODS.find((p) => p.id === key) ?? PERIODS[2];
  const base = { key: chosen.id, label: chosen.label };
  if (chosen.id === "month") {
    return { ...base, from: monthStart(today), to: today, previous: { from: monthStart(today, -1), to: monthEnd(today, -1) } };
  }
  if (chosen.id === "last") {
    return { ...base, from: monthStart(today, -1), to: monthEnd(today, -1), previous: { from: monthStart(today, -2), to: monthEnd(today, -2) } };
  }
  if (chosen.id === "all") return { ...base, from: monthStart(today, -ALL_MONTHS), to: today, previous: null };
  if (chosen.id === "custom" && isDate(from) && isDate(to) && from <= to && from <= today) {
    const end = to > today ? today : to;
    const before = addDays(from, -1);
    return { ...base, from, to: end, previous: { from: addDays(before, -days(from, end)), to: before } };
  }
  const [y, m, d] = parts(today);
  const year = m >= 4 ? y : y - 1;
  return {
    key: "fy",
    label: PERIODS[2].label,
    from: `${year}-04-01`,
    to: today,
    previous: { from: `${year - 1}-04-01`, to: utc(y - 1, m - 1, d) },
  };
}

/** A trend needs a few points: a short period is charted over the six months that end with it. */
export function chartFrom(period: { from: string; to: string }): string {
  const earliest = monthStart(period.to, -5);
  return period.from < earliest ? period.from : earliest;
}
