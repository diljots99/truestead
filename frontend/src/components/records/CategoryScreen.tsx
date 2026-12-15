import Link from "next/link";

import { Money } from "@/components/Money";
import type { CategoryTotalRow } from "@/components/reports/CategoryTotals";
import { BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { ProtoTable } from "@/components/ui/Page";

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

const paise = (amount: string) => {
  const [whole, frac = ""] = amount.replace(/,/g, "").split(".");
  return Number(whole) * 100 + Number(`${frac}00`.slice(0, 2)) * (whole.startsWith("-") ? -1 : 1);
};

/** The prototype's Spending by category: month picker, one row per category with its share, and the total. */
export function CategoryScreen({ rows, month, months }: { rows: CategoryTotalRow[]; month: string; months: { value: string; label: string }[] }) {
  const spend = rows.filter((r) => r.kind === "expense").sort((a, b) => paise(b.total.amount) - paise(a.total.amount));
  const total = spend.reduce((t, r) => t + paise(r.total.amount), 0);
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
          const pct = total > 0 ? Math.round((paise(r.total.amount) / total) * 100) : 0;
          const uncategorised = r.is_uncategorised ?? r.name === "Uncategorised";
          return [
            uncategorised ? (
              <span key="c">
                Needs a category · <Link href="/review" className="text-fg-link underline">Categorise now</Link>
              </span>
            ) : (
              r.name
            ),
            <Money key="a" value={r.total} flow="out" />,
            <span key="s" className="flex items-center gap-2">
              <span className="block h-2 w-32 rounded-control bg-surface-sunken" aria-hidden="true">
                <span className="block h-2 rounded-control bg-action-primary" style={{ width: `${pct}%` }} />
              </span>
              {pct}%
            </span>,
          ];
        })}
      />
      {spend.length > 0 ? (
        <p className="font-semibold">
          Total <Money value={{ amount: (total / 100).toFixed(2), currency: spend[0].total.currency }} />
        </p>
      ) : null}
    </div>
  );
}
