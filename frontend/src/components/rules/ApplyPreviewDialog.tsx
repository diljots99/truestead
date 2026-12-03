"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from "@/components/ui/field";
import { f05 } from "@/lib/f05";

interface Preview {
  token: string;
  count: number;
  locked: number;
}

/**
 * "Apply to earlier lines": shows how many lines would change, then changes them only on a second
 * click. If the lines changed in between, nothing is applied and you preview again (FR-017).
 */
export function ApplyPreviewDialog({
  ruleId,
  ruleName,
  onDone,
}: {
  ruleId: string;
  ruleName: string;
  onDone: (changed: number) => void;
}) {
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    setBusy(true);
    setError(null);
    const result = await f05<Preview>(
      "POST",
      `/categorisation/rules/${ruleId}/apply-preview`,
      {},
      "Couldn't preview that. Try again.",
    );
    setBusy(false);
    if (result.ok) setPreview(result.data);
    else setError(result.message);
  }

  async function apply(p: Preview) {
    setBusy(true);
    const result = await f05<{ changed: number }>(
      "POST",
      `/categorisation/rules/${ruleId}/apply`,
      { preview_id: p.token },
      "Those lines changed since you looked. Preview again.",
    );
    setBusy(false);
    setPreview(null);
    if (result.ok) onDone(result.data.changed);
    else setError(result.message);
  }

  return (
    <div className="space-y-2">
      {error ? (
        <Alert tone="danger" title="Nothing was changed" live>
          {error}
        </Alert>
      ) : null}
      {preview ? (
        <Alert tone="info" title={`Apply “${ruleName}” to ${preview.count} earlier lines?`}>
          {preview.locked > 0 ? <p>{preview.locked} in locked months stay as they are.</p> : null}
          <div className="mt-2 flex gap-2">
            <button type="button" disabled={busy || preview.count === 0} onClick={() => void apply(preview)} className={BUTTON_PRIMARY}>
              Change {preview.count} lines
            </button>
            <button type="button" onClick={() => setPreview(null)} className={BUTTON_SECONDARY}>
              Cancel
            </button>
          </div>
        </Alert>
      ) : (
        <button type="button" disabled={busy} aria-busy={busy || undefined} onClick={() => void load()} className={BUTTON_SECONDARY}>
          {busy ? "Checking…" : "Apply to earlier lines"}
        </button>
      )}
    </div>
  );
}
