"use client";

import { useEffect, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { csrfToken } from "@/lib/api/client";
import { type SavedReportSummary, typeLabel } from "@/lib/reports";

const OUTCOMES: Record<string, string> = {
  identical: "Same as when you saved it.",
  differences: "Some figures have changed since you saved it.",
  integrity_alert: "A locked report no longer matches. Check your entries for that period.",
};

/** Saved reports: re-run one to see whether anything has changed, or remove it from the list. */
export function SavedReports() {
  const [items, setItems] = useState<SavedReportSummary[] | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function fetchItems(): Promise<SavedReportSummary[]> {
    const response = await fetch("/api/v1/saved-reports", { credentials: "same-origin" });
    const data = (await response.json().catch(() => null)) as { results?: SavedReportSummary[] } | null;
    return data?.results ?? [];
  }

  useEffect(() => {
    void fetchItems().then(setItems);
  }, []);

  async function regenerate(id: string) {
    const response = await fetch(`/api/v1/saved-reports/${id}/regenerate`, {
      method: "POST",
      credentials: "same-origin",
      headers: { "X-CSRFToken": csrfToken() },
    });
    const data = (await response.json().catch(() => null)) as { outcome?: string } | null;
    setMessage(OUTCOMES[data?.outcome ?? ""] ?? "Couldn't re-run that report. Try again.");
  }

  async function remove(id: string) {
    await fetch(`/api/v1/saved-reports/${id}`, {
      method: "DELETE",
      credentials: "same-origin",
      headers: { "X-CSRFToken": csrfToken() },
    });
    setItems(await fetchItems());
  }

  if (items === null) return <p className="text-fg-secondary">Loading your saved reports…</p>;
  if (items.length === 0) return <p className="text-fg-secondary">You haven&apos;t saved any reports yet.</p>;
  return (
    <div className="space-y-3">
      {message ? (
        <Alert tone="info" title="Re-run result" live>
          {message}
        </Alert>
      ) : null}
      <ul className="space-y-2">
        {items.map((item) => (
          <li
            key={item.id}
            className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-line-subtle p-3"
          >
            <span>
              <span className="block font-medium">{item.name}</span>
              <span className="text-sm text-fg-secondary">{typeLabel(item.type)}</span>
            </span>
            <span className="flex gap-2">
              <button type="button" className={BUTTON_SECONDARY} onClick={() => void regenerate(item.id)}>
                Re-run
              </button>
              <button type="button" className={BUTTON_SECONDARY} onClick={() => void remove(item.id)}>
                Remove
              </button>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
