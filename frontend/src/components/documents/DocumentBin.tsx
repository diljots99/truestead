"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { problemText } from "@/lib/categories";
import { documentDate } from "@/lib/documents";

type Summary = components["schemas"]["DocumentSummary"];

/** The bin: restore a document, or delete it permanently after being told backups keep it for a while. */
export function DocumentBin({ rows }: { rows: Summary[] }) {
  const router = useRouter();
  const [problem, setProblem] = useState<string | null>(null);
  const [warn, setWarn] = useState<string | null>(null);
  const load = () => router.refresh();

  async function restore(id: string) {
    setProblem(null);
    const { error } = await api.POST("/document-bin/{documentId}/restore", {
      params: { path: { documentId: id }, header: { "Idempotency-Key": newIdempotencyKey() } },
      headers: { "X-CSRFToken": csrfToken() },
    });
    if (error) return setProblem(problemText(error, "Couldn't restore this document."));
    load();
  }

  async function purge(id: string) {
    setProblem(null);
    const { error, response } = await api.DELETE("/document-bin/{documentId}", {
      params: { path: { documentId: id }, query: { acknowledge_backup_retention: true } },
      headers: { "X-CSRFToken": csrfToken() },
    });
    if (response.status === 401) return setProblem("Confirm it's you first, then try again.");
    if (error) return setProblem(problemText(error, "Couldn't delete this document."));
    setWarn(null);
    load();
  }

  return (
    <div className="space-y-3">
      {problem ? (
        <Alert tone="danger" title="Something went wrong" live>
          {problem}
        </Alert>
      ) : null}
      {rows.length === 0 ? <p className="text-fg-secondary">The bin is empty.</p> : null}
      <ul className="space-y-2">
        {rows.map((d) => (
          <li key={d.id} className="space-y-2 rounded-card border border-line-subtle bg-surface p-3">
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <span dir="auto" className="font-medium">
                {d.original_filename || "Document"}
              </span>
              <span className="text-fg-muted">Removed for good on {documentDate(d.purge_after)}</span>
              <button type="button" className={BUTTON_SECONDARY} onClick={() => void restore(d.id)}>
                Restore
              </button>
              <button type="button" className="underline" onClick={() => setWarn(d.id)}>
                Delete permanently
              </button>
            </div>
            {warn === d.id ? (
              <Alert tone="warning" title="This can't be undone">
                <p>Backups may still hold the file for up to 90 days after it is deleted.</p>
                <div className="mt-2 flex gap-2">
                  <button type="button" className={BUTTON_SECONDARY} onClick={() => void purge(d.id)}>
                    I understand, delete it now
                  </button>
                  <button type="button" className="underline" onClick={() => setWarn(null)}>
                    Keep it in the bin
                  </button>
                </div>
              </Alert>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
