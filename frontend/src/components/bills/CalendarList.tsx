"use client";

import Link from "next/link";

import { Money } from "@/components/Money";
import { StatusBadge } from "@/components/obligations/StatusBadge";
import { EmptyState } from "@/components/ui/EmptyState";
import { DataTable, type Column } from "@/components/ui/table/DataTable";
import { displayDate } from "@/lib/dates";
import type { UpcomingItem } from "@/lib/obligations";

/** The prototype's calendar: everything coming up as one table, soonest first. */
export function CalendarList({ items }: { items: UpcomingItem[] }) {
  if (items.length === 0) return <EmptyState title="Nothing coming up" body="Nothing is due in this time." />;
  const rows = [...items].sort((a, b) => a.due_date.localeCompare(b.due_date));
  const columns: Column<UpcomingItem>[] = [
    { key: "due", header: "Due", render: (i) => displayDate(i.due_date) },
    {
      key: "bill",
      header: "Bill",
      render: (i) => (
        <Link href={`/occurrences/${i.id}`} className="text-fg-link underline">
          {i.payee_label}
        </Link>
      ),
    },
    { key: "amount", header: "Amount", numeric: true, render: (i) => <Money value={i.amount} /> },
    { key: "status", header: "Status", render: (i) => <StatusBadge status={i.status} daysOverdue={i.days_overdue} /> },
  ];
  return <DataTable caption="Everything coming up, by date" columns={columns} rows={rows} rowKey={(i) => i.id} />;
}
