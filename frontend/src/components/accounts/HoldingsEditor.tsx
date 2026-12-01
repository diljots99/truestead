"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { ShareEditor, sharesComplete, toApiShares, type PersonOption, type ShareRow } from "@/components/accounts/ShareEditor";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import { problemText } from "@/lib/categories";

/** Record a change of who holds or bears an account, from a date (past figures keep their shares). */
export function HoldingsEditor({
  accountId,
  people,
  initial,
  today,
}: {
  accountId: string;
  people: PersonOption[];
  initial: ShareRow[];
  today: string;
}) {
  const router = useRouter();
  const [rows, setRows] = useState<ShareRow[]>(initial);
  const [date, setDate] = useState(today);
  const [reason, setReason] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());

  async function save() {
    if (!sharesComplete(rows)) {
      setProblem("Each column of shares must add up to 100%, with each person chosen once.");
      return;
    }
    setBusy(true);
    setProblem(null);
    const { error } = await api.POST("/financial-accounts/{accountId}/holdings", {
      params: { path: { accountId }, header: { "Idempotency-Key": key.current } },
      headers: { "X-CSRFToken": csrfToken() },
      body: { effective_from: date, ...(reason.trim() ? { reason: reason.trim() } : {}), shares: toApiShares(rows) },
    });
    setBusy(false);
    if (error) {
      setProblem(problemText(error, "Couldn't save the change. Check your connection and try again."));
      return;
    }
    key.current = newIdempotencyKey();
    router.refresh();
  }

  return (
    <form
      className="space-y-4"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      <ShareEditor people={people} rows={rows} onChange={setRows} error={problem} />
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor="hold-date" className="block text-sm font-medium">
            Applies from
          </label>
          <input id="hold-date" type="date" value={date} onChange={(e) => setDate(e.target.value)} className={FIELD} />
        </div>
        <div className="space-y-1">
          <label htmlFor="hold-reason" className="block text-sm font-medium">
            Why <span className="font-normal text-fg-muted">(optional)</span>
          </label>
          <input id="hold-reason" value={reason} onChange={(e) => setReason(e.target.value)} className={FIELD} />
        </div>
      </div>
      <button type="submit" disabled={busy} aria-busy={busy || undefined} className={BUTTON_PRIMARY}>
        {busy ? "Saving…" : "Save the change"}
      </button>
    </form>
  );
}
