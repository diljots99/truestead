"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { csrfToken } from "@/lib/api/client";
import { problemText } from "@/lib/categories";

const CLOSED = ["skipped", "waived", "cancelled"];

/** Skip, waive or put back one bill. Waiving needs a reason so it is clear later. */
export function OccurrenceActions({ occurrenceId, status }: { occurrenceId: string; status: string }) {
  const router = useRouter();
  const [reason, setReason] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  async function act(action: "skip" | "waive" | "restore") {
    setProblem(null);
    if (action === "waive" && !reason.trim()) {
      setProblem("Say why, so it is clear later.");
      return;
    }
    const body =
      action === "waive"
        ? { outcome: "waived", reason }
        : action === "skip"
          ? { reason: reason || "Skipped" }
          : {};
    const response = await fetch(`/api/v1/occurrences/${occurrenceId}/${action}`, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken(),
        "Idempotency-Key": crypto.randomUUID(),
      },
      body: JSON.stringify(body),
    });
    if (!response.ok) {
      const error = (await response.json().catch(() => null)) as unknown;
      setProblem(problemText(error, "Couldn't save that. Check your connection and try again."));
      return;
    }
    router.refresh();
  }

  return (
    <section aria-labelledby="actions" className="space-y-2">
      <h2 id="actions" className="text-xl font-semibold">
        Change this bill
      </h2>
      {problem ? (
        <Alert tone="danger" title="Not saved" live>
          {problem}
        </Alert>
      ) : null}
      {CLOSED.includes(status) ? (
        <button type="button" className={BUTTON_SECONDARY} onClick={() => void act("restore")}>
          Put it back
        </button>
      ) : (
        <div className="space-y-2">
          <label htmlFor="reason" className="block text-sm font-medium">
            Reason
          </label>
          <input
            id="reason"
            className={`${FIELD} max-w-sm`}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
          <div className="flex gap-2">
            <button type="button" className={BUTTON_SECONDARY} onClick={() => void act("skip")}>
              Skip this one
            </button>
            <button type="button" className={BUTTON_SECONDARY} onClick={() => void act("waive")}>
              Waive it
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
