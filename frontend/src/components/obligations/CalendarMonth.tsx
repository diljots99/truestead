import Link from "next/link";

import { Money } from "@/components/Money";
import { StatusBadge } from "@/components/obligations/StatusBadge";
import { displayDate } from "@/lib/dates";
import { type CalendarMonth as CalendarData, shiftMonth } from "@/lib/obligations";

/** A month as a list of days that have something due, with links to the neighbouring months. */
export function CalendarMonth({ data }: { data: CalendarData }) {
  return (
    <div className="max-w-reading space-y-4">
      <nav aria-label="Month" className="flex gap-4 text-sm">
        <Link href={`/upcoming/calendar?month=${shiftMonth(data.month, -1)}`} className="underline">
          Earlier month
        </Link>
        <span className="font-medium">{data.month}</span>
        <Link href={`/upcoming/calendar?month=${shiftMonth(data.month, 1)}`} className="underline">
          Later month
        </Link>
      </nav>
      {data.days.length === 0 ? <p className="text-fg-secondary">Nothing is due this month.</p> : null}
      <ol className="space-y-3">
        {data.days.map((day) => (
          <li key={day.date}>
            <h2 className="font-medium">{displayDate(day.date)}</h2>
            <ul className="divide-y divide-line-input">
              {day.occurrences.map((o) => (
                <li key={o.id} className="flex items-center justify-between gap-3 py-2">
                  <Link href={`/occurrences/${o.id}`} className="underline">
                    {o.payee_label}
                  </Link>
                  <Money value={o.amount} />
                  <StatusBadge status={o.status} daysOverdue={o.days_overdue} />
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
    </div>
  );
}
