import Link from "next/link";

import { Money } from "@/components/Money";
import { StatusBadge } from "@/components/obligations/StatusBadge";
import { displayDate } from "@/lib/dates";
import { formatMoney } from "@/lib/format/money";
import type { UpcomingItem } from "@/lib/obligations";

function AmountCell({ item }: { item: UpcomingItem }) {
  if (item.amount) return <Money value={item.amount} />;
  if (item.recent_range) {
    const low = formatMoney(item.recent_range.low).text;
    const high = formatMoney(item.recent_range.high).text;
    return (
      <span className="text-fg-secondary">
        Not known yet, usually {low} to {high}
      </span>
    );
  }
  return <Money value={null} />;
}

/** What is coming up, overdue first. An unknown amount says so; it is never shown as zero. */
export function UpcomingTable({ items }: { items: UpcomingItem[] }) {
  if (items.length === 0) return <p className="text-fg-secondary">Nothing is coming up.</p>;
  return (
    <table className="w-full max-w-reading text-sm">
      <caption className="sr-only">Bills and payments coming up, overdue first</caption>
      <thead>
        <tr className="text-left text-fg-secondary">
          <th scope="col">Bill</th>
          <th scope="col">Due</th>
          <th scope="col" className="text-right">
            Amount
          </th>
          <th scope="col">Status</th>
        </tr>
      </thead>
      <tbody>
        {items.map((item) => (
          <tr key={item.id}>
            <th scope="row" className="text-left font-normal">
              <Link href={`/obligations/${item.obligation_id}`} className="underline">
                {item.payee_label}
              </Link>
              {item.above_mandate_limit ? (
                <span className="block text-xs text-warning-fg">Above the auto-debit limit</span>
              ) : null}
            </th>
            <td>{displayDate(item.due_date)}</td>
            <td className="text-right">
              <AmountCell item={item} />
            </td>
            <td>
              <StatusBadge status={item.status} daysOverdue={item.days_overdue} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
