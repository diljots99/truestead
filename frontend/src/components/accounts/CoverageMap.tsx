import {
  CircleCheck,
  CircleDashed,
  CircleDot,
  CircleX,
  Clock,
  FileText,
  Minus,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";

import type { components } from "@/lib/api/schema";
import { COVERAGE_LABEL, monthLabel } from "@/lib/coverage";
import { displayDate } from "@/lib/dates";

type Month = components["schemas"]["CoverageMonth"];

const STATE: Record<string, { icon: LucideIcon; tone: string }> = {
  reconciled: { icon: CircleCheck, tone: "border-success-border bg-success-bg text-success-fg" },
  received_not_reconciled: { icon: FileText, tone: "border-info-border bg-info-bg text-info-fg" },
  broken: { icon: TriangleAlert, tone: "border-danger-border bg-danger-bg text-danger-fg" },
  missing: { icon: CircleX, tone: "border-danger-border bg-danger-bg text-danger-fg" },
  partial: { icon: CircleDot, tone: "border-warning-border bg-warning-bg text-warning-fg" },
  not_yet_due: { icon: Clock, tone: "border-line-subtle bg-surface text-fg-secondary" },
  not_applicable: { icon: Minus, tone: "border-line-subtle bg-surface-sunken text-fg-muted" },
};

/** An icon and its words for one coverage state. Colour only supports them. */
export function CoverageState({ state }: { state: string }) {
  const { icon: Icon } = STATE[state] ?? { icon: CircleDashed };
  return (
    <span className="inline-flex items-center gap-1">
      <Icon aria-hidden="true" className="size-4" />
      {COVERAGE_LABEL[state] ?? state}
    </span>
  );
}

function ranges(month: Month): string {
  return (month.uncovered_ranges ?? [])
    .map((r) => {
      const from = displayDate(r.from as string);
      return r.from === r.to ? from : `${from} to ${displayDate(r.to as string)}`;
    })
    .join(", ");
}

/**
 * A month-by-month grid of statement coverage (FR-019). Every cell names its month and state in
 * words with an icon; days not covered are listed under a partly covered month. Gap months can
 * link to where the owner fixes them.
 */
export function CoverageMap({
  months,
  label,
  hrefFor,
}: {
  months: Month[];
  label: string;
  hrefFor?: (month: Month) => string | null;
}) {
  if (months.length === 0) return <p className="text-fg-secondary">No months to show yet.</p>;
  return (
    <ul aria-label={label} className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
      {months.map((m) => {
        const tone = (STATE[m.state] ?? STATE.not_applicable).tone;
        const missing = ranges(m);
        const body = (
          <>
            <span className="block font-medium">{monthLabel(m.month)}</span>
            <span className="block text-sm">
              <CoverageState state={m.state} />
            </span>
            {missing ? <span className="block text-xs">Not covered: {missing}</span> : null}
          </>
        );
        const href = hrefFor?.(m) ?? null;
        return (
          <li key={m.month}>
            {href ? (
              <Link href={href} className={`block rounded-control border p-2 underline-offset-2 hover:underline ${tone}`}>
                {body}
              </Link>
            ) : (
              <div className={`rounded-control border p-2 ${tone}`}>{body}</div>
            )}
          </li>
        );
      })}
    </ul>
  );
}
