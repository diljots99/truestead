import { AlertTriangle, CircleCheck, CircleDot, Clock, CircleSlash, OctagonAlert } from "lucide-react";

import { statusWords } from "@/lib/obligations";

const LOOK = {
  expected: { icon: Clock, cls: "bg-info-bg text-info-fg border-info-border" },
  received: { icon: Clock, cls: "bg-info-bg text-info-fg border-info-border" },
  due_soon: { icon: AlertTriangle, cls: "bg-warning-bg text-warning-fg border-warning-border" },
  overdue: { icon: OctagonAlert, cls: "bg-danger-bg text-danger-fg border-danger-border" },
  paid: { icon: CircleCheck, cls: "bg-success-bg text-success-fg border-success-border" },
  paid_in_advance: { icon: CircleCheck, cls: "bg-success-bg text-success-fg border-success-border" },
  partly_paid: { icon: CircleDot, cls: "bg-info-bg text-info-fg border-info-border" },
  skipped: { icon: CircleSlash, cls: "bg-surface-sunken text-fg-secondary border-line-input" },
  waived: { icon: CircleSlash, cls: "bg-surface-sunken text-fg-secondary border-line-input" },
  cancelled: { icon: CircleSlash, cls: "bg-surface-sunken text-fg-secondary border-line-input" },
} as const;

/** An occurrence's status as icon + words, never colour alone. */
export function StatusBadge({ status, daysOverdue = null }: { status: string; daysOverdue?: number | null }) {
  const look = LOOK[status as keyof typeof LOOK] ?? LOOK.expected;
  const Icon = look.icon;
  const extra =
    status === "overdue" && daysOverdue ? ` by ${daysOverdue} ${daysOverdue === 1 ? "day" : "days"}` : "";
  return (
    <span className={`inline-flex min-h-6 items-center gap-1 rounded-badge border px-2 text-xs ${look.cls}`}>
      <Icon aria-hidden="true" className="size-3.5" />
      {statusWords(status)}
      {extra}
    </span>
  );
}
