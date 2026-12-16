import Decimal from "decimal.js";

import type { CategoryTotalRow } from "@/components/reports/CategoryTotals";
import type { ApiMoney } from "@/lib/format/money";

export const rupees = (value: Decimal): ApiMoney => ({ amount: value.toFixed(2), currency: "INR" });

export interface CategoryLine {
  id: string;
  name: string;
  amount: Decimal;
  /** Null when there is no previous period to compare with. */
  previous: Decimal | null;
}

/** The rupee rows of one kind, biggest first, each beside the same category a period earlier. */
export function categoryLines(rows: CategoryTotalRow[], kind: "income" | "expense", previous: CategoryTotalRow[] | null): CategoryLine[] {
  const of = (list: CategoryTotalRow[]) => list.filter((r) => r.kind === kind && r.total.currency === "INR");
  const before = previous ? new Map(of(previous).map((r) => [r.category_id, new Decimal(r.total.amount)])) : null;
  return of(rows)
    .map((r) => ({
      id: r.category_id,
      name: r.name,
      amount: new Decimal(r.total.amount),
      previous: before ? (before.get(r.category_id) ?? new Decimal(0)) : null,
    }))
    .filter((l) => !l.amount.isZero())
    .sort((a, b) => b.amount.comparedTo(a.amount));
}

export const total = (lines: { amount: Decimal }[]) => lines.reduce((t, l) => t.plus(l.amount), new Decimal(0));

/** Whole percent of the total; 0 when there is no total to share. */
export const share = (part: Decimal, whole: Decimal) => (whole.gt(0) ? part.div(whole).times(100).toDecimalPlaces(0).toNumber() : 0);
