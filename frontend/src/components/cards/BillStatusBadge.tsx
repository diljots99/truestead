import { AlertTriangle, CircleCheck, CircleDot, CircleHelp, Clock, OctagonAlert } from "lucide-react";

import { billStatusWords } from "@/lib/cards";

const LOOK = {
  due: { icon: Clock, cls: "bg-info-bg text-info-fg border-info-border" },
  partly_paid: { icon: CircleDot, cls: "bg-info-bg text-info-fg border-info-border" },
  minimum_paid: { icon: AlertTriangle, cls: "bg-warning-bg text-warning-fg border-warning-border" },
  overdue: { icon: OctagonAlert, cls: "bg-danger-bg text-danger-fg border-danger-border" },
  paid_in_full: { icon: CircleCheck, cls: "bg-success-bg text-success-fg border-success-border" },
  nothing_due: { icon: CircleCheck, cls: "bg-success-bg text-success-fg border-success-border" },
  due_date_unknown: {
    icon: CircleHelp,
    cls: "bg-fact-unknown-bg text-fact-unknown-fg border-fact-unknown-border border-dashed",
  },
} as const;

/** A bill's status as icon + words, never colour alone. Built from the Badge inventory component. */
export function BillStatusBadge({ status, onTime = null }: { status: string; onTime?: boolean | null }) {
  const look = LOOK[status as keyof typeof LOOK] ?? LOOK.due_date_unknown;
  const Icon = look.icon;
  return (
    <span className={`inline-flex min-h-6 items-center gap-1 rounded-badge border px-2 text-xs ${look.cls}`}>
      <Icon aria-hidden="true" className="size-3.5" />
      {billStatusWords(status, onTime)}
    </span>
  );
}
