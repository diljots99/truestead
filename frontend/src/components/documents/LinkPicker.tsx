"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import { problemText } from "@/lib/categories";

const KINDS: Array<[string, string]> = [
  ["journal_entry", "A transaction"],
  ["ledger_account", "An account in the books"],
  ["financial_account", "A bank or card account"],
  ["statement", "A statement"],
  ["person", "A person"],
];

/** Link this document to a record by its type and id, with an optional page or row. */
export function LinkPicker({ documentId, onLinked }: { documentId: string; onLinked: () => void }) {
  const [kind, setKind] = useState("journal_entry");
  const [target, setTarget] = useState("");
  const [page, setPage] = useState("");
  const [row, setRow] = useState("");
  const [evidence, setEvidence] = useState(true);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function link() {
    setBusy(true);
    setProblem(null);
    const locator: Record<string, number> = {};
    if (page) locator.page = Number(page);
    if (row) locator.row = Number(row);
    const { error } = await api.POST("/documents/{documentId}/links", {
      params: { path: { documentId }, header: { "Idempotency-Key": newIdempotencyKey() } },
      headers: { "X-CSRFToken": csrfToken() },
      body: {
        target_type: kind,
        target_id: target.trim(),
        is_evidence: evidence,
        ...(Object.keys(locator).length ? { locator } : {}),
      },
    });
    setBusy(false);
    if (error) {
      setProblem(problemText(error, "Couldn't link this. Check the record and try again."));
      return;
    }
    setTarget("");
    onLinked();
  }

  return (
    <form
      className="space-y-3 rounded-card border border-line-subtle p-3"
      onSubmit={(e) => {
        e.preventDefault();
        void link();
      }}
    >
      <h3 className="font-medium">Link to a record</h3>
      {problem ? (
        <Alert tone="danger" title="Not linked" live>
          {problem}
        </Alert>
      ) : null}
      <div className="grid gap-3 md:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor="link-kind" className="block text-sm font-medium">
            What kind of record
          </label>
          <select id="link-kind" className={FIELD} value={kind} onChange={(e) => setKind(e.target.value)}>
            {KINDS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <label htmlFor="link-target" className="block text-sm font-medium">
            Record id
          </label>
          <input id="link-target" className={FIELD} value={target} onChange={(e) => setTarget(e.target.value)} />
        </div>
        <div className="space-y-1">
          <label htmlFor="link-page" className="block text-sm font-medium">
            Page (optional)
          </label>
          <input id="link-page" inputMode="numeric" className={FIELD} value={page} onChange={(e) => setPage(e.target.value.replace(/\D/g, ""))} />
        </div>
        <div className="space-y-1">
          <label htmlFor="link-row" className="block text-sm font-medium">
            Row (optional)
          </label>
          <input id="link-row" inputMode="numeric" className={FIELD} value={row} onChange={(e) => setRow(e.target.value.replace(/\D/g, ""))} />
        </div>
      </div>
      <label className="flex min-h-8 items-center gap-2 text-sm">
        <input type="checkbox" checked={evidence} onChange={(e) => setEvidence(e.target.checked)} />
        This document is the proof for that record
      </label>
      <div className="flex gap-2">
        <button type="submit" disabled={busy || !target.trim()} aria-busy={busy || undefined} className={BUTTON_PRIMARY}>
          {busy ? "Linking…" : "Link document"}
        </button>
        <button type="button" onClick={() => setTarget("")} className={BUTTON_SECONDARY}>
          Clear
        </button>
      </div>
    </form>
  );
}
