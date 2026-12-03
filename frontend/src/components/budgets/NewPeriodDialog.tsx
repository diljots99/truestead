"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { type CategoryChoice, f05 } from "@/lib/f05";

interface Draft {
  category_id: string;
  amount: string;
  basis: string;
}

const METHODS = [
  { id: "copy", label: "Copy from last month" },
  { id: "avg3", label: "3-month average" },
  { id: "avg6", label: "6-month average" },
] as const;

/**
 * Start a new month. Drafts are labelled suggestions with how each was worked out; you can edit
 * every amount, and nothing is saved until you press Save (FR-024).
 */
export function NewPeriodDialog({
  periodStart,
  categories,
  onSaved,
}: {
  periodStart: string;
  categories: CategoryChoice[];
  onSaved: (count: number) => void;
}) {
  const [drafts, setDrafts] = useState<Draft[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const name = (id: string) => categories.find((c) => c.category_id === id)?.name ?? "Category";

  async function propose(method: string) {
    setBusy(true);
    setError(null);
    const result = await f05<{ results: Draft[] }>(
      "POST",
      "/budgets/proposals",
      { method, period_start: periodStart },
      "Couldn't work out suggestions. Try again.",
    );
    setBusy(false);
    if (result.ok) setDrafts(result.data.results);
    else setError(result.message);
  }

  async function save(items: Draft[]) {
    setBusy(true);
    const result = await f05(
      "POST",
      "/budgets/bulk",
      { budgets: items.map((d) => ({ category_id: d.category_id, amount: d.amount, period_start: periodStart })) },
      "Nothing was saved. Check the amounts and try again.",
    );
    setBusy(false);
    if (result.ok) {
      setDrafts(null);
      onSaved(items.length);
    } else setError(result.message);
  }

  return (
    <section className="space-y-3 rounded-card border border-line-subtle bg-surface p-4">
      <h2 className="text-lg font-semibold">Start a new month</h2>
      {error ? (
        <Alert tone="danger" title="That didn't work" live>
          {error}
        </Alert>
      ) : null}
      <div className="flex flex-wrap gap-2">
        {METHODS.map((m) => (
          <button key={m.id} type="button" disabled={busy} onClick={() => void propose(m.id)} className={BUTTON_SECONDARY}>
            {m.label}
          </button>
        ))}
      </div>
      {drafts && drafts.length === 0 ? <p className="text-fg-secondary">Nothing to suggest from that month.</p> : null}
      {drafts && drafts.length > 0 ? (
        <div className="space-y-2">
          <p className="text-sm text-fg-secondary">Suggestions. Change any amount before saving.</p>
          <ul className="space-y-2">
            {drafts.map((d, i) => (
              <li key={d.category_id} className="flex flex-wrap items-end gap-3">
                <div className="space-y-1">
                  <label htmlFor={`draft-${d.category_id}`} className="block text-sm font-medium">
                    {name(d.category_id)}
                  </label>
                  <input
                    id={`draft-${d.category_id}`}
                    inputMode="decimal"
                    value={d.amount}
                    onChange={(e) => setDrafts(drafts.map((x, j) => (j === i ? { ...x, amount: e.target.value } : x)))}
                    className={FIELD}
                  />
                </div>
                <span className="text-xs text-fg-muted">Suggested: {d.basis}</span>
              </li>
            ))}
          </ul>
          <button type="button" disabled={busy} onClick={() => void save(drafts)} className={BUTTON_PRIMARY}>
            Save {drafts.length} budgets
          </button>
        </div>
      ) : null}
    </section>
  );
}
