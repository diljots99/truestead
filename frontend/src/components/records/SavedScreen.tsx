"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { EmptyState } from "@/components/ui/EmptyState";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { ProtoTable } from "@/components/ui/Page";
import { csrfToken } from "@/lib/api/client";
import { displayDate } from "@/lib/dates";
import type { SavedReportSummary } from "@/lib/reports";

const OUTCOMES: Record<string, string> = {
  identical: "Same as when you saved it.",
  differences: "Some figures have changed since you saved it.",
  integrity_alert: "A locked report no longer matches. Check your entries for that period.",
};

/** The prototype's Saved reports: Name, Last run, Action (Run again). */
export function SavedScreen() {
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

  async function rerun(id: string) {
    const response = await fetch(`/api/v1/saved-reports/${id}/regenerate`, {
      method: "POST",
      credentials: "same-origin",
      headers: { "X-CSRFToken": csrfToken() },
    });
    const data = (await response.json().catch(() => null)) as { outcome?: string } | null;
    setMessage(OUTCOMES[data?.outcome ?? ""] ?? "Couldn't run that report again. Try again.");
  }

  if (items === null) return <p className="text-fg-secondary">Loading your saved reports…</p>;
  if (items.length === 0)
    return (
      <EmptyState
        title="No saved reports yet"
        body="Build a report, then save it to run it again later."
        action={<Link href="/reports" className="text-fg-link underline">Build a report</Link>}
      />
    );
  return (
    <div className="space-y-3">
      {message ? (
        <Alert tone="info" title="Run again" live>
          {message}
        </Alert>
      ) : null}
      <ProtoTable
        caption="Saved reports"
        columns={[{ h: "Name" }, { h: "Saved" }, { h: "Action" }]}
        rows={items.map((item) => [
          item.name,
          item.saved_at ? displayDate(item.saved_at.slice(0, 10)) : "Date not recorded",
          <button key="a" type="button" className={BUTTON_SECONDARY} onClick={() => void rerun(item.id)}>
            Run again<span className="sr-only"> {item.name}</span>
          </button>,
        ])}
      />
    </div>
  );
}
