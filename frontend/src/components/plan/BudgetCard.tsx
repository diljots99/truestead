import Decimal from "decimal.js";
import Link from "next/link";

import { Money } from "@/components/Money";
import type { BudgetRow } from "@/components/budgets/BudgetMeter";
import { ProtoBar } from "@/components/plan/PlanParts";
import { StatusChip } from "@/components/ui/Page";
import { inr } from "@/lib/f05";

/** One budget as the prototype shows it: category, left or over, a bar, "spent of limit", two links. */
export function BudgetCard({ label, row }: { label: string; row: BudgetRow }) {
  const plan = new Decimal(row.plan);
  const spent = new Decimal(row.actual);
  const pct = plan.gt(0) ? spent.div(plan).mul(100).toNumber() : 0;
  const over = row.over;
  const left = row.remaining.replace("-", "");
  return (
    <section aria-label={label} className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-semibold">{label}</h2>
        <StatusChip tone={over ? "danger" : "success"}>
          {over ? (
            <>
              Over by <Money value={inr(left)} />
            </>
          ) : (
            <>
              <Money value={inr(left)} /> left
            </>
          )}
        </StatusChip>
      </div>
      <ProtoBar percent={pct} over={over} label={`${label}: ${row.actual} of ${row.plan} used`} />
      <p>
        <Money value={inr(row.actual)} /> of <Money value={inr(row.plan)} />
      </p>
      <div className="flex flex-wrap gap-2">
        <a
          href="#set-budget"
          className="inline-flex min-h-9 items-center rounded-control border border-line-input px-3 text-sm font-medium hover:bg-surface-sunken"
        >
          Change limit<span className="sr-only"> for {label}</span>
        </a>
        <Link
          href={`/budgets/${row.id}`}
          className="inline-flex min-h-9 items-center rounded-control border border-line-input px-3 text-sm font-medium hover:bg-surface-sunken"
        >
          See transactions<span className="sr-only"> for {label}</span>
        </Link>
      </div>
    </section>
  );
}
