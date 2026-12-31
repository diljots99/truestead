import Decimal from "decimal.js";

import { type CategoryLine, share, total } from "@/components/reports/categoryMath";
import { formatMoney } from "@/lib/format/money";
import type { TransactionRow } from "@/lib/transactions";

/** The Insights report's own working out, from category totals, a month-by-month split and the
 * period's transactions. Nothing here is stored: it is read again each time the page opens. */

export interface MonthSpend {
  /** "Dec 26" */
  label: string;
  spent: Decimal;
  earned: Decimal;
  byCategory: Record<string, Decimal>;
}

export interface Payment {
  id: string;
  date: string;
  description: string;
  category: string;
  amount: Decimal;
}

export interface Finding {
  level: "warn" | "ok" | "info";
  text: string;
  action?: { label: string; href: string };
}

/** Bills that come whether or not you choose them (the prototype's simple rule, not the person's own labels). */
export const FIXED_CATEGORIES = ["utilities", "rent", "loan interest", "insurance", "subscriptions", "education"];

export const isFixed = (name: string) => FIXED_CATEGORIES.includes(name.toLowerCase());

const words = (d: Decimal) => formatMoney({ amount: d.toFixed(2), currency: "INR" }).text;

/** Money that went out of your accounts to something, not between your own accounts. */
export function payments(rows: TransactionRow[]): Payment[] {
  return rows
    .filter((r) => r.direction === "out" && !r.draft && r.amount.currency === "INR")
    .map((r) => ({ id: r.id, date: r.date ?? "", description: r.description, category: r.category, amount: new Decimal(r.amount.amount) }));
}

export function biggest(list: Payment[], count = 8): Payment[] {
  return [...list].sort((a, b) => b.amount.comparedTo(a.amount)).slice(0, count);
}

export function payees(list: Payment[], count = 8): { name: string; amount: Decimal; count: number }[] {
  const by = new Map<string, { name: string; amount: Decimal; count: number }>();
  for (const p of list) {
    const found = by.get(p.description) ?? { name: p.description, amount: new Decimal(0), count: 0 };
    by.set(p.description, { name: found.name, amount: found.amount.plus(p.amount), count: found.count + 1 });
  }
  return [...by.values()].sort((a, b) => b.amount.comparedTo(a.amount)).slice(0, count);
}

function median(values: Decimal[]): Decimal {
  const sorted = [...values].sort((a, b) => a.comparedTo(b));
  const middle = sorted.length >> 1;
  return sorted.length % 2 ? sorted[middle] : sorted[middle - 1].plus(sorted[middle]).div(2);
}

/** Payments of ₹2,000 or more that are at least 2.5 times your usual one in that category. */
export function unusual(list: Payment[]): (Payment & { usual: Decimal })[] {
  const by = new Map<string, Decimal[]>();
  for (const p of list) by.set(p.category, [...(by.get(p.category) ?? []), p.amount]);
  return biggest(list, list.length)
    .flatMap((p) => {
      const values = by.get(p.category) as Decimal[];
      if (values.length < 4 || p.amount.lt(2000)) return [];
      const usual = median(values);
      return p.amount.gte(usual.times(2.5)) ? [{ ...p, usual }] : [];
    })
    .slice(0, 5);
}

export const percentChange = (now: Decimal, before: Decimal): string =>
  before.gt(0) ? `${now.minus(before).div(before).times(100).toDecimalPlaces(0).toString()}%` : "New";

/** The top four categories and everything else, month by month: five series at most. */
export function stacked(lines: CategoryLine[], months: MonthSpend[]) {
  const top = lines.slice(0, 4).map((l) => l.name);
  const series = top.map((name) => ({ name, values: months.map((m) => m.byCategory[name] ?? new Decimal(0)) }));
  const rest = months.map((m, i) => Decimal.max(0, m.spent.minus(series.reduce((t, s) => t.plus(s.values[i]), new Decimal(0)))));
  if (rest.some((v) => v.gt(0))) series.push({ name: "Everything else", values: rest });
  return series;
}

export function findings({
  spending,
  earned,
  months,
  cash,
  average,
  large,
  uncategorised,
  overdue,
  from,
  to,
}: {
  spending: CategoryLine[];
  earned: Decimal;
  months: MonthSpend[];
  cash: Decimal | null;
  average: Decimal;
  large: (Payment & { usual: Decimal })[];
  uncategorised: boolean;
  overdue: Decimal;
  from: string;
  to: string;
}): Finding[] {
  const out: Finding[] = [];
  const spent = total(spending);
  const see = (l: CategoryLine) => ({ label: `See them in ${l.name}`, href: `/transactions?category=${l.id}&from=${from}&to=${to}` });
  const known = spending.filter((l): l is CategoryLine & { previous: Decimal } => l.previous !== null && l.previous.gt(0));
  for (const l of known.filter((c) => c.amount.minus(c.previous).gte(1000) && c.amount.gte(c.previous.times(1.25))).slice(0, 3)) {
    out.push({ level: "warn", text: `${l.name} is up ${percentChange(l.amount, l.previous)} on the previous period (${words(l.previous)} to ${words(l.amount)}).`, action: see(l) });
  }
  for (const l of known.filter((c) => c.previous.minus(c.amount).gte(1000) && c.amount.lte(c.previous.times(0.75))).slice(0, 2)) {
    out.push({ level: "ok", text: `${l.name} is down ${percentChange(l.amount, l.previous).replace("-", "")} on the previous period (${words(l.previous)} to ${words(l.amount)}).`, action: see(l) });
  }
  if (spending[0] && spent.gt(0) && spending[0].amount.div(spent).gte(0.3)) {
    out.push({ level: "info", text: `${spending[0].name} is ${share(spending[0].amount, spent)}% of everything you spent. A small change there moves the whole picture.`, action: see(spending[0]) });
  }
  if (earned.gt(0)) {
    const left = earned.minus(spent);
    const rate = left.div(earned);
    out.push({
      level: rate.lt(0.1) ? "warn" : rate.gte(0.2) ? "ok" : "info",
      text: rate.lt(0)
        ? `You spent more than you earned in this period (${words(left.negated())} more).`
        : `You kept ${rate.times(100).toDecimalPlaces(0).toString()}% of what came in (${words(left)}).${rate.lt(0.1) ? " Many planners aim for 20% or more." : ""}`,
    });
  }
  const over = months.filter((m) => m.spent.gt(m.earned) && m.spent.gt(0));
  if (over.length > 0 && months.length > 1) {
    out.push({ level: "warn", text: `In ${over.length} of ${months.length} months you spent more than came in: ${over.slice(0, 4).map((m) => m.label).join(", ")}${over.length > 4 ? " and more" : ""}.` });
  }
  for (const p of large.slice(0, 3)) {
    out.push({ level: "info", text: `${words(p.amount)} on ${p.description} is much larger than your usual ${p.category} payment (${words(p.usual)}).`, action: { label: `Open ${p.description}`, href: `/entries/${p.id}` } });
  }
  if (uncategorised) {
    out.push({ level: "warn", text: 'Some payments in this period have no category, so they are grouped under "Uncategorised".', action: { label: "Review them", href: "/review" } });
  }
  if (cash !== null && average.gt(0)) {
    const covers = cash.div(average);
    out.push({
      level: covers.lt(3) ? "warn" : covers.lt(6) ? "info" : "ok",
      text: `Your cash covers about ${covers.toFixed(1)} months of spending at the current pace.${covers.lt(6) ? " A common target is 6 months." : ""}`,
    });
  }
  if (overdue.gt(0)) out.push({ level: "warn", text: `${words(overdue)} of bills are overdue.`, action: { label: "Open bills", href: "/upcoming" } });
  return out;
}
