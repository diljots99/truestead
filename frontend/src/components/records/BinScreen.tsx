"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { EmptyState } from "@/components/ui/EmptyState";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { ProtoTable } from "@/components/ui/Page";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { problemText } from "@/lib/categories";
import { documentDate } from "@/lib/documents";

type Summary = components["schemas"]["DocumentSummary"];

/** The prototype's Bin: one table (Name, Removed for good, Action) with Restore on each row. */
export function BinScreen({ rows }: { rows: Summary[] }) {
  const router = useRouter();
  const [problem, setProblem] = useState<string | null>(null);
  const [warn, setWarn] = useState<string | null>(null);

  async function restore(id: string) {
    setProblem(null);
    const { error } = await api.POST("/document-bin/{documentId}/restore", {
      params: { path: { documentId: id }, header: { "Idempotency-Key": newIdempotencyKey() } },
      headers: { "X-CSRFToken": csrfToken() },
    });
    if (error) return setProblem(problemText(error, "Couldn't restore this document."));
    router.refresh();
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
    router.refresh();
  }

  return (
    <div className="space-y-3">
      {problem ? (
        <Alert tone="danger" title="Something went wrong" live>
          {problem}
        </Alert>
      ) : null}
      {rows.length === 0 ? (
        <EmptyState title="The bin is empty" body="Documents you move to the bin wait here for 30 days, then they are removed for good." />
      ) : (
        <ProtoTable
          caption="Deleted documents"
          columns={[{ h: "Name" }, { h: "Removed for good" }, { h: "Action" }]}
          rows={rows.map((d) => [
            <span key="n" dir="auto">
              {d.original_filename || "Document"}
            </span>,
            documentDate(d.purge_after),
            <span key="a" className="flex flex-wrap gap-2">
              <button type="button" className={BUTTON_SECONDARY} onClick={() => void restore(d.id)}>
                Restore<span className="sr-only"> {d.original_filename || "document"}</span>
              </button>
              <button type="button" className={BUTTON_SECONDARY} onClick={() => setWarn(d.id)}>
                Delete for good<span className="sr-only"> {d.original_filename || "document"}</span>
              </button>
            </span>,
          ])}
        />
      )}
      {warn ? (
        <Alert tone="warning" title="This can't be undone">
          <p>Backups may still hold the file for up to 90 days after it is deleted.</p>
          <div className="mt-2 flex gap-2">
            <button type="button" className={BUTTON_SECONDARY} onClick={() => void purge(warn)}>
              I understand, delete it now
            </button>
            <button type="button" className="underline" onClick={() => setWarn(null)}>
              Keep it in the bin
            </button>
          </div>
        </Alert>
      ) : null}
    </div>
  );
}
