import Link from "next/link";

import { ShareBar } from "@/components/charts/Bars";
import { Money } from "@/components/Money";
import type { CategoryTotalRow } from "@/components/reports/CategoryTotals";
import { BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { ProtoTable } from "@/components/ui/Page";
import { monthBounds } from "@/lib/f05";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** The last three months, newest last, as the prototype's month picker lists them. */
export function monthChoices(today: string): { value: string; label: string }[] {
  const [y, m] = today.split("-").map(Number);
  return [2, 1, 0].map((back) => {
    const d = new Date(Date.UTC(y, m - 1 - back, 1));
    const value = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
    return { value, label: `${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}${back === 0 ? " (so far)" : ""}` };
  });
}

const ZERO = BigInt(0);
const TWO = BigInt(2);
const HUNDRED = BigInt(100);

/** Whole paise as a bigint, so money is never a float. */
const paise = (amount: string): bigint => {
  const negative = amount.startsWith("-");
  const [whole, frac = ""] = amount.replace(/[,-]/g, "").split(".");
  const value = BigInt(whole || "0") * HUNDRED + BigInt(`${frac}00`.slice(0, 2));
  return negative ? -value : value;
};
const rupees = (p: bigint) => `${p / HUNDRED}.${String(p % HUNDRED).padStart(2, "0")}`;

/** The prototype's Spending by category: month picker, one row per category with its share, and the total. */
export function CategoryScreen({ rows, month, months }: { rows: CategoryTotalRow[]; month: string; months: { value: string; label: string }[] }) {
  const spend = rows.filter((r) => r.kind === "expense").sort((a, b) => (paise(b.total.amount) > paise(a.total.amount) ? 1 : paise(b.total.amount) < paise(a.total.amount) ? -1 : 0));
  const total = spend.reduce((t, r) => t + paise(r.total.amount), ZERO);
  const { from, to } = monthBounds(`${month}-01`);
  return (
    <div className="space-y-4">
      <form action="/reports/categories" method="get" className="flex flex-wrap items-end gap-2">
        <div className="space-y-1">
          <label htmlFor="rm" className="block text-sm font-medium">
            Month
          </label>
          <select id="rm" name="month" defaultValue={month} className={FIELD}>
            {months.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
        <button type="submit" className={BUTTON_SECONDARY}>
          Show month
        </button>
      </form>
      <ProtoTable
        caption="Spending by category"
        columns={[{ h: "Category" }, { h: "Amount", num: true }, { h: "Share" }]}
        empty="No spending in this month."
        rows={spend.map((r) => {
          const pct = total > ZERO ? parseInt(((paise(r.total.amount) * HUNDRED + total / TWO) / total).toString(), 10) : 0;
          const uncategorised = r.is_uncategorised ?? r.name === "Uncategorised";
          return [
            uncategorised ? (
              <span key="c">
                Needs a category · <Link href="/review" className="text-fg-link underline">Categorise now</Link>
              </span>
            ) : (
              <Link key="c" href={`/transactions?category=${r.category_id}&from=${from}&to=${to}`} className="text-fg-link underline">
                {r.name}
              </Link>
            ),
            <Money key="a" value={r.total} flow="out" />,
            <ShareBar key="s" percent={pct} />,
          ];
        })}
      />
      {spend.length > 0 ? (
        <p className="font-semibold">
          Total <Money value={{ amount: rupees(total), currency: spend[0].total.currency }} />
        </p>
      ) : null}
    </div>
  );
}
