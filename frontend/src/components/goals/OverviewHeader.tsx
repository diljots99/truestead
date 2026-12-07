import { Money } from "@/components/Money";
import type { ApiMoney } from "@/lib/format/money";

export interface Overview {
  required_monthly_total: ApiMoney;
  savings: { average_monthly_savings: ApiMoney | null; monthly_disposable_income: ApiMoney | null; fact_status: string };
  difference: { kind: "shortfall" | "surplus" | "none"; amount: ApiMoney } | null;
  excluded: { goal_id: string; reason: string }[];
}

const REASONS: Record<string, string> = {
  overdue: "past its target date",
  no_target_date: "no target date",
  not_projectable: "can't be estimated yet",
  achieved: "already reached",
};

/** All goals together: what they need each month against what you save. Estimates, stated plainly. */
export function OverviewHeader({ overview }: { overview: Overview }) {
  const diff = overview.difference;
  return (
    <section aria-label="All goals together" className="space-y-1 rounded-card border border-dashed border-line-input bg-surface p-4">
      <p className="text-sm font-medium">Estimate for all active goals</p>
      <p>
        They need about <Money value={overview.required_monthly_total} /> a month in total.
      </p>
      <p className="text-sm">
        You have saved <Money value={overview.savings.average_monthly_savings} flow="in" /> a month on average.
      </p>
      {diff && diff.kind !== "none" ? (
        <p className="text-sm">
          That is a {diff.kind} of <Money value={diff.amount} /> a month.
        </p>
      ) : null}
      {overview.excluded.length > 0 ? (
        <p className="text-sm text-fg-secondary">
          Left out of the total: {overview.excluded.length} goal
          {overview.excluded.length === 1 ? "" : "s"} (
          {[...new Set(overview.excluded.map((x) => REASONS[x.reason] ?? x.reason))].join(", ")}).
        </p>
      ) : null}
    </section>
  );
}
