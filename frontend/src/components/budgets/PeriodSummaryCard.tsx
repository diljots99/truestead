"use client";

import { useState } from "react";

import { Money } from "@/components/Money";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { type CategoryChoice, f05, inr } from "@/lib/f05";

export interface PeriodSummary {
  period_start: string;
  ready: boolean;
  acknowledged: boolean;
  rows: { budget_id: string; category_id: string; plan: string; actual: string; result: string; difference: string; carried_forward: string | null }[];
}

/** How last month went, once: under or over for each budget, with what carries forward. */
export function PeriodSummaryCard({
  summary,
  categories,
}: {
  summary: PeriodSummary;
  categories: CategoryChoice[];
}) {
  const [hidden, setHidden] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!summary.ready || summary.acknowledged || hidden || summary.rows.length === 0) return null;

  async function done() {
    const result = await f05("POST", "/budgets/period-summary/acknowledge", { period_start: summary.period_start });
    if (result.ok) setHidden(true);
    else setError(result.message);
  }

  return (
    <section aria-label="Last month's summary" className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
      <h2 className="text-lg font-semibold">How last month went</h2>
      <ul className="space-y-1 text-sm">
        {summary.rows.map((r) => (
          <li key={r.budget_id}>
            {categories.find((c) => c.category_id === r.category_id)?.name ?? "Category"}:{" "}
            {r.result === "over" ? "over by" : "under by"} <Money value={inr(r.difference)} />
            {r.carried_forward ? (
              <>
                {" · carried forward "}
                <Money value={inr(r.carried_forward)} />
              </>
            ) : null}
          </li>
        ))}
      </ul>
      {error ? (
        <p role="alert" className="text-sm text-danger-fg">
          {error}
        </p>
      ) : null}
      <button type="button" onClick={() => void done()} className={BUTTON_SECONDARY}>
        Got it
      </button>
    </section>
  );
}
