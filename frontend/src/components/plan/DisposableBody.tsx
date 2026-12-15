"use client";

import { useRouter } from "next/navigation";

import { Money } from "@/components/Money";
import { RangeText } from "@/components/forecast/RangeText";
import { ProjectionLabel } from "@/components/forecast/ProjectionLabel";
import { ProtoTable } from "@/components/ui/Page";
import type { DisposableMonth } from "@/lib/forecast";
import { monthWords } from "@/lib/networth";

/** What is left each month (new design): a "Show yearly payments" choice, then month, in, committed, left. */
export function DisposableBody({ months, view }: { months: DisposableMonth[]; view: string }) {
  const router = useRouter();
  return (
    <div className="space-y-4">
      <ProjectionLabel />
      <div className="max-w-xs space-y-1">
        <label htmlFor="yearly-view" className="block text-sm font-medium">
          Show yearly payments
        </label>
        <select
          id="yearly-view"
          value={view}
          onChange={(e) => router.push(`/forecast/disposable-income?view=${e.target.value}`)}
          className="min-h-10 w-full rounded-control border border-line-input bg-surface px-3"
        >
          <option value="actual_month">In the month paid</option>
          <option value="monthly_equivalent">Spread over twelve months</option>
        </select>
      </div>
      <ProtoTable
        caption="What is left each month"
        columns={[{ h: "Month" }, { h: "In", num: true }, { h: "Committed", num: true }, { h: "Left", num: true }]}
        rows={months.map((m) => [
          monthWords(m.month.slice(0, 7)),
          <RangeText key="i" range={m.income} estimate={false} />,
          <Money key="c" value={m.committed.total} />,
          <RangeText key="l" range={m.disposable_income} />,
        ])}
        empty="Nothing to show yet."
      />
      {months.some((m) => m.planned_investing.length > 0) ? (
        <p className="text-sm text-fg-secondary">Planned investing is not counted as committed.</p>
      ) : null}
    </div>
  );
}
