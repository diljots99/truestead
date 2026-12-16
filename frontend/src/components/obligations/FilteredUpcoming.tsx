"use client";

import { useMemo, useState } from "react";

import { GroupedBills } from "@/components/obligations/GroupedBills";
import { ListFilterBar, type ListFilterValue } from "@/components/ui/ListFilterBar";
import type { UpcomingItem } from "@/lib/obligations";

/** New design: the coming-up list with the shared search and date range (specs/026 FR-010). */
export function FilteredUpcoming({
  items,
  today,
  show = "due",
}: {
  items: UpcomingItem[];
  today: string;
  show?: "due" | "paid" | "all";
}) {
  const [filter, setFilter] = useState<ListFilterValue>({ q: "", preset: "all", range: null });
  const shown = useMemo(() => {
    const q = filter.q.trim().toLowerCase();
    return items.filter(
      (item) =>
        (!q || item.payee_label.toLowerCase().includes(q)) &&
        (!filter.range || (item.due_date >= filter.range.from && item.due_date <= filter.range.to)),
    );
  }, [items, filter]);
  return (
    <div className="space-y-4">
      <ListFilterBar value={filter} onChange={setFilter} today={today} ignoredBy="The known total above" />
      <GroupedBills items={shown} today={today} show={show} />
    </div>
  );
}
