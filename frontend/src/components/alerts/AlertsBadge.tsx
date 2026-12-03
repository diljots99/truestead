import { Bell } from "lucide-react";
import Link from "next/link";

/** The topbar bell: how many alerts are waiting, as a number and in words (Q7, FR-026). */
export function AlertsBadge({ budgetAlerts, spendingAlerts }: { budgetAlerts: number; spendingAlerts: number }) {
  const count = budgetAlerts + spendingAlerts;
  return (
    <Link
      href="/alerts"
      aria-label={count === 0 ? "Alerts: none waiting" : `Alerts: ${count} waiting`}
      className="relative inline-flex min-h-10 min-w-10 items-center justify-center rounded-control hover:bg-hover"
    >
      <Bell aria-hidden="true" className="size-5" />
      {count > 0 ? (
        <span className="absolute -right-1 -top-1 rounded-control bg-danger-bg px-1 text-xs font-medium text-danger-fg">
          {count > 99 ? "99+" : count}
        </span>
      ) : null}
    </Link>
  );
}
