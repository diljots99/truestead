"use client";

import { useState } from "react";

import { BUTTON_SECONDARY } from "@/components/ui/field";
import { displayDate } from "@/lib/dates";
import { f05 } from "@/lib/f05";

export interface BudgetAlertView {
  id: string;
  threshold: string;
  message: string;
  seen: boolean;
  created_at: string;
}

const THRESHOLD_WORDS: Record<string, string> = { warn: "Close to the limit", over: "Over budget" };

/** Budget alerts, newest first. Marking one seen keeps it here but stops it counting. */
export function AlertsList({ initial }: { initial: BudgetAlertView[] }) {
  const [alerts, setAlerts] = useState(initial);
  const [error, setError] = useState<string | null>(null);

  async function seen(id: string) {
    const result = await f05("POST", `/budget-alerts/${id}/seen`, {});
    if (result.ok) setAlerts((all) => all.map((a) => (a.id === id ? { ...a, seen: true } : a)));
    else setError(result.message);
  }

  if (alerts.length === 0) {
    return (
      <div className="rounded-card border border-line-subtle bg-surface p-6">
        <h2 className="text-xl font-semibold">No budget alerts</h2>
        <p className="text-fg-secondary">You&apos;ll see one here when a budget gets close to its limit or goes over.</p>
      </div>
    );
  }
  return (
    <div className="space-y-2">
      {error ? (
        <p role="alert" className="text-sm text-danger-fg">
          {error}
        </p>
      ) : null}
      <ul className="divide-y divide-line-subtle rounded-card border border-line-subtle bg-surface">
        {alerts.map((a) => (
          <li key={a.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
            <div className="min-w-0 flex-1">
              <p className="font-medium">{THRESHOLD_WORDS[a.threshold] ?? a.threshold}</p>
              <p className="text-sm">{a.message}</p>
              <p className="text-xs text-fg-muted">{displayDate(a.created_at.slice(0, 10))}</p>
            </div>
            {a.seen ? (
              <span className="text-sm text-fg-secondary">Seen</span>
            ) : (
              <button type="button" onClick={() => void seen(a.id)} className={BUTTON_SECONDARY}>
                Mark seen
              </button>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
