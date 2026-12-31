"use client";

import { useEffect, useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { useOptionalToast } from "@/components/ui/Toast";
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { problemText } from "@/lib/categories";

type Impact = components["schemas"]["DeletionImpact"];

/**
 * Says what deleting a document affects before it happens. A document that supports records needs
 * the owner to confirm (and re-authenticate); the records keep a "source document deleted" note.
 */
export function DeletionImpactDialog({
  documentId,
  onClose,
  onDeleted,
}: {
  documentId: string;
  onClose: () => void;
  onDeleted: () => void;
}) {
  const [impact, setImpact] = useState<Impact | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [reauth, setReauth] = useState(false);
  const [busy, setBusy] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const toaster = useOptionalToast();

  useEffect(() => {
    const d = dialog.current;
    if (d && !d.open) {
      if (typeof d.showModal === "function") d.showModal();
      else d.setAttribute("open", ""); // older browsers and test environments
    }
    void api.GET("/documents/{documentId}/deletion-impact", { params: { path: { documentId } } }).then(({ data, error }) => {
      if (data) setImpact(data);
      else setProblem(problemText(error, "Couldn't check what this affects. Try again."));
    });
  }, [documentId]);

  async function remove(impact: Impact) {
    setBusy(true);
    setProblem(null);
    setReauth(false);
    const { error, response } = await api.DELETE("/documents/{documentId}", {
      params: {
        path: { documentId },
        query: impact.requires_confirmation ? { confirm_impact_token: impact.impact_token } : {},
      },
      headers: { "X-CSRFToken": csrfToken() },
    });
    setBusy(false);
    if (response.status === 401) return setReauth(true);
    if (error) return setProblem(problemText(error, "Couldn't delete this document."));
    // New design: the document is in the bin for 30 days, so say so and offer to put it back.
    toaster?.toast("Document moved to the bin.", {
      undo: async () => {
        await api.POST("/document-bin/{documentId}/restore", {
          params: { path: { documentId }, header: { "Idempotency-Key": newIdempotencyKey() } },
          headers: { "X-CSRFToken": csrfToken() },
        });
      },
    });
    onDeleted();
  }

  return (
    <dialog ref={dialog} aria-labelledby="delete-title" onClose={onClose} className="max-w-xl rounded-card border border-line-subtle bg-surface p-5 text-fg-primary backdrop:bg-scrim">
      <h2 id="delete-title" className="text-lg font-semibold">
        Delete this document?
      </h2>
      {!impact && !problem ? <p className="mt-2 text-sm text-fg-secondary">Checking what this affects…</p> : null}
      {impact ? (
        <div className="mt-3 space-y-3 text-sm">
          {impact.links.length === 0 ? (
            <p>Nothing else uses this document. It goes to the bin and can be restored for 30 days.</p>
          ) : (
            <>
              <p>
                This document supports {impact.links.length} record{impact.links.length === 1 ? "" : "s"}
                {impact.evidence_count ? `, ${impact.evidence_count} as proof` : ""}:
              </p>
              <ul className="list-disc ps-5">
                {impact.links.map((l) => (
                  <li key={l.id}>
                    <bdi dir="auto">{l.label || l.target_type}</bdi>
                    {l.is_evidence ? " (proof)" : ""}
                  </li>
                ))}
              </ul>
              <p>Those records stay, and will show &ldquo;source document deleted&rdquo; with the file&apos;s fingerprint, type and date.</p>
            </>
          )}
          <p className="text-fg-secondary">
            Backups may still hold the file for up to {impact.backup_retention_days} days after it is permanently removed.
          </p>
        </div>
      ) : null}
      {reauth ? (
        <div className="mt-3">
          <Alert tone="warning" title="Confirm it's you first">
            <a className="underline" href={`/api/auth/reauthenticate/?next=${encodeURIComponent(window.location.pathname)}`}>
              Confirm it&apos;s you
            </a>
          </Alert>
        </div>
      ) : null}
      {problem ? (
        <div className="mt-3">
          <Alert tone="danger" title="Not deleted" live>
            {problem}
          </Alert>
        </div>
      ) : null}
      <div className="mt-4 flex gap-2">
        <button type="button" disabled={!impact || busy} aria-busy={busy || undefined} onClick={() => impact && void remove(impact)} className={BUTTON_PRIMARY}>
          {busy ? "Deleting…" : impact?.requires_confirmation ? "Delete and keep the notes" : "Move to the bin"}
        </button>
        <button type="button" onClick={onClose} className={BUTTON_SECONDARY}>
          Keep it
        </button>
      </div>
    </dialog>
  );
}
