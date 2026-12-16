import Decimal from "decimal.js";
import Link from "next/link";

import { Money } from "@/components/Money";
import { StatusBadge } from "@/components/obligations/StatusBadge";
import { EmptyState } from "@/components/ui/EmptyState";
import { SectionCard } from "@/components/ui/Page";
import { displayDate } from "@/lib/dates";
import type { UpcomingItem } from "@/lib/obligations";

const PAID = new Set(["paid", "paid_in_advance"]);

function plusDays(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** The prototype's bill list: Overdue, Next 7 days and Later, each with its known total. */
export function GroupedBills({
  items,
  today,
  show = "due",
}: {
  items: UpcomingItem[];
  today: string;
  show?: "due" | "paid" | "all";
}) {
  const open = items.filter((i) => !PAID.has(i.status)).sort((a, b) => a.due_date.localeCompare(b.due_date));
  const week = plusDays(today, 7);
  const paid = items.filter((i) => PAID.has(i.status)).sort((a, b) => b.due_date.localeCompare(a.due_date));
  const groups: [string, UpcomingItem[]][] =
    show === "paid"
      ? [["Paid", paid]]
      : [
          ["Overdue", open.filter((i) => i.due_date < today)],
          ["Next 7 days", open.filter((i) => i.due_date >= today && i.due_date <= week)],
          ["Later", open.filter((i) => i.due_date > week)],
          ...(show === "all" ? ([["Paid", paid]] as [string, UpcomingItem[]][]) : []),
        ];
  if (groups.every(([, l]) => l.length === 0)) {
    return show === "paid" ? (
      <EmptyState title="Nothing marked paid yet" body="Bills show here once a payment is matched to them." />
    ) : (
      <EmptyState title="No bills waiting" body="Bills you add or that repeat will show up here." />
    );
  }
  return (
    <div className="space-y-3">
      {groups
        .filter(([, list]) => list.length > 0)
        .map(([name, list]) => {
          const total = list.reduce((t, i) => (i.amount ? t.plus(i.amount.amount) : t), new Decimal(0));
          return (
            <SectionCard key={name} title={name}>
              <p className="text-sm text-fg-secondary">
                {list.length} {list.length === 1 ? "bill" : "bills"} · known total{" "}
                <Money value={{ amount: total.toFixed(2), currency: "INR" }} />
              </p>
              <ul className="divide-y divide-line-subtle">
                {list.map((i) => (
                  <li key={i.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <span>
                      <Link href={`/occurrences/${i.id}`} className="font-medium text-fg-link underline">
                        {i.payee_label}
                      </Link>{" "}
                      <StatusBadge status={i.status} daysOverdue={i.days_overdue} />
                      <br />
                      <span className="text-sm text-fg-secondary">{displayDate(i.due_date)}</span>
                    </span>
                    <span className="flex items-center gap-3">
                      <Money value={i.amount} reason="no amount yet" />
                      <Link
                        href={`/occurrences/${i.id}`}
                        className="inline-flex min-h-9 items-center rounded-control border border-line-input px-3 text-sm font-medium hover:bg-surface-sunken"
                      >
                        Match payment<span className="sr-only"> for {i.payee_label}</span>
                      </Link>
                    </span>
                  </li>
                ))}
              </ul>
            </SectionCard>
          );
        })}
    </div>
  );
}
