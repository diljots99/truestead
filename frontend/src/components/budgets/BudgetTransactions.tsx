import Link from "next/link";

import { Money } from "@/components/Money";
import { displayDate } from "@/lib/dates";
import { inr } from "@/lib/f05";

export interface BudgetTransaction {
  entry_id: string;
  line_id: string;
  date: string;
  description: string;
  amount: string;
}

/** The lines behind a budget's Actual, so every figure can be traced to a transaction (FR-023). */
export function BudgetTransactions({ rows }: { rows: BudgetTransaction[] }) {
  if (rows.length === 0) {
    return <p className="text-fg-secondary">No transactions in this budget yet this month.</p>;
  }
  return (
    <ul className="divide-y divide-line-subtle rounded-card border border-line-subtle bg-surface">
      {rows.map((t) => (
        <li key={t.line_id} className="flex items-center justify-between gap-3 px-4 py-2">
          <div>
            <Link href={`/entries/${t.entry_id}`} className="font-medium text-fg-link underline">
              {t.description}
            </Link>
            <p className="text-xs text-fg-muted">{displayDate(t.date)}</p>
          </div>
          <Money value={inr(t.amount)} flow="out" />
        </li>
      ))}
    </ul>
  );
}
