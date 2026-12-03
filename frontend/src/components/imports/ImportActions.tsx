"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { BUTTON_PRIMARY, BUTTON_SECONDARY } from "@/components/ui/field";
import { call } from "@/lib/imports";

/** Post with one action, read again, or undo. Posting is all or nothing (SC-003). */
export function ImportActions({ importId, state }: { importId: string; state: string }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(path: string, body?: unknown) {
    setBusy(true);
    setError(null);
    const result = await call(path, "POST", body ?? {});
    setBusy(false);
    if (!result.ok) setError(result.data.detail ?? "That did not work. Nothing was changed.");
    else router.refresh();
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        {state === "ready" && (
          <button type="button" className={BUTTON_PRIMARY} disabled={busy} onClick={() => void run(`/imports/${importId}/post`)}>
            Post this statement
          </button>
        )}
        {state === "posted" && (
          <button
            type="button"
            className={BUTTON_SECONDARY}
            disabled={busy}
            onClick={() => {
              const reason = window.prompt("Why are you undoing this import?");
              if (reason?.trim()) void run(`/imports/${importId}/undo`, { reason });
            }}
          >
            Undo this import
          </button>
        )}
        {["needs_review", "ready", "failed", "undone", "duplicate"].includes(state) && (
          <button type="button" className={BUTTON_SECONDARY} disabled={busy} onClick={() => void run(`/imports/${importId}/rerun`)}>
            Read this file again
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="text-sm text-danger-fg">
          {error}
        </p>
      )}
    </div>
  );
}
