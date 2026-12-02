"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { BUTTON_SECONDARY } from "@/components/ui/field";
import { call, type ImportSummary, shortDate } from "@/lib/imports";

/** What posted by itself today, with undo by reversal (FR-023). */
export function PostedToday({ rows }: { rows: ImportSummary[] }) {
  const router = useRouter();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function undo(id: string) {
    const reason = window.prompt("Why are you undoing this import?");
    if (!reason?.trim()) return;
    setBusy(id);
    setError(null);
    const result = await call(`/imports/${id}/undo`, "POST", { reason });
    setBusy(null);
    if (!result.ok) setError(result.data.detail ?? "That could not be undone. Nothing changed.");
    else router.refresh();
  }

  return (
    <section aria-labelledby="posted-title" className="space-y-2">
      <h2 id="posted-title" className="text-lg font-semibold">
        Posted today
      </h2>
      {rows.length === 0 ? (
        <p className="text-sm text-fg-secondary">Nothing was posted today.</p>
      ) : (
        <ul className="divide-y divide-line-subtle rounded-card border border-line-subtle bg-surface">
          {rows.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-3 p-3 text-sm">
              <span className="flex-1">
                {r.institution_code ?? "Statement"}, {shortDate(r.period_start)} to {shortDate(r.period_end)}
                <span className="text-fg-secondary">
                  {" "}
                  · {r.line_count ?? 0} lines · {r.auto_posted ? "posted automatically" : "posted by you"}
                </span>
              </span>
              <button type="button" className={BUTTON_SECONDARY} disabled={busy === r.id} onClick={() => void undo(r.id)}>
                Undo this import
              </button>
            </li>
          ))}
        </ul>
      )}
      {error && (
        <p role="alert" className="text-sm text-danger-fg">
          {error}
        </p>
      )}
    </section>
  );
}
