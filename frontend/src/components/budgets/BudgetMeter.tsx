import { AlertTriangle, CircleCheck, OctagonAlert } from "lucide-react";
import Link from "next/link";

import { Money } from "@/components/Money";
import { Skeleton } from "@/components/ui/Skeleton";
import { inr } from "@/lib/f05";

export interface BudgetRow {
  id: string;
  category_id: string;
  plan: string;
  actual: string;
  remaining: string;
  carry_in: string;
  over: boolean;
  percent: string | null;
  warn_percent: number;
  over_percent: number;
}

/**
 * One budget against its actual. Plan is the outlined track, Actual is the filled bar, and the
 * words say the same thing: status is an icon plus a word, never colour alone (R24).
 */
export function BudgetMeter({
  label,
  row,
  loading = false,
  error = null,
  onRetry,
  setHref = "/budgets",
}: {
  label: string;
  row: BudgetRow | null;
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  setHref?: string;
}) {
  if (loading) return <Skeleton label={`Loading the ${label} budget`} rows={1} />;
  if (error) {
    return (
      <div role="alert" className="flex items-center gap-3 text-sm">
        <span>Couldn&apos;t load this budget. {error}</span>
        {onRetry ? (
          <button type="button" onClick={onRetry} className="underline">
            Retry
          </button>
        ) : null}
      </div>
    );
  }
  if (!row) {
    return (
      <p className="text-sm text-fg-secondary">
        {label}: No budget set.{" "}
        <Link href={setHref} className="underline">
          Set one
        </Link>
      </p>
    );
  }
  const pct = row.percent === null ? 0 : Math.min(100, Number(row.percent));
  const near = !row.over && row.percent !== null && Number(row.percent) >= row.warn_percent;
  const StatusIcon = row.over ? OctagonAlert : near ? AlertTriangle : CircleCheck;
  const status = row.over ? "Over" : near ? "Close to the limit" : "On track";
  const left = row.over ? `Over by ${row.remaining.replace("-", "")}` : `${row.remaining} left`;
  return (
    <Link
      href={`/budgets/${row.id}`}
      className="block space-y-2 rounded-card border border-line-subtle bg-surface p-4 hover:bg-hover"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-medium">{label}</span>
        <span className="inline-flex items-center gap-1 text-sm">
          <StatusIcon aria-hidden="true" className="size-4" />
          {status}
        </span>
      </div>
      <div
        role="meter"
        aria-label={`${label}: plan ${row.plan}, actual ${row.actual}, ${left}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={pct}
        className="h-3 rounded-control border border-line-input"
      >
        <div className={`h-full rounded-control ${row.over ? "bg-danger-fg" : "bg-action-primary"}`} style={{ width: `${pct}%` }} />
      </div>
      <dl className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
        <div className="flex gap-1">
          <dt className="text-fg-secondary">Plan</dt>
          <dd>
            <Money value={inr(row.plan)} />
          </dd>
        </div>
        <div className="flex gap-1">
          <dt className="text-fg-secondary">Actual</dt>
          <dd>
            <Money value={inr(row.actual)} />
          </dd>
        </div>
      </dl>
      <p className="text-sm">{left}</p>
    </Link>
  );
}
