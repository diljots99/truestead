"use client";

import { useMemo, useState } from "react";

import { CardDuesList } from "@/components/bills/CardDuesList";
import { ListFilterBar, type ListFilterValue } from "@/components/ui/ListFilterBar";
import type { CardBill } from "@/lib/cards";

/** New design: card bills due, with the shared search and date range (specs/026 FR-010). */
export function FilteredDues({ bills, today }: { bills: CardBill[]; today: string }) {
  const [filter, setFilter] = useState<ListFilterValue>({ q: "", preset: "all", range: null });
  const shown = useMemo(() => {
    const q = filter.q.trim().toLowerCase();
    return bills.filter(
      (b) =>
        (!q || b.card.nickname.toLowerCase().includes(q)) &&
        (!filter.range || (b.due_date !== null && b.due_date >= filter.range.from && b.due_date <= filter.range.to)),
    );
  }, [bills, filter]);
  return (
    <div className="space-y-4">
      <ListFilterBar value={filter} onChange={setFilter} today={today} />
      {shown.length === 0 ? <p className="text-fg-secondary">No bills match these filters.</p> : <CardDuesList bills={shown} />}
    </div>
  );
}
