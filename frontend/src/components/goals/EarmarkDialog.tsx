"use client";

import { useEffect, useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { useSend } from "@/lib/useSend";

/** Earmark an amount of an account for this goal (or change it). Esc closes it. */
export function EarmarkDialog({
  goalId,
  accountId,
  earmarkId,
  current,
}: {
  goalId: string;
  accountId: string;
  earmarkId?: string;
  current?: string;
}) {
  const { send, problem } = useSend();
  const [open, setOpen] = useState(false);
  const [amount, setAmount] = useState(current ?? "");
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);

  if (!open) {
    return (
      <button type="button" className={BUTTON_SECONDARY} onClick={() => setOpen(true)}>
        {earmarkId ? "Change earmark" : "Earmark an amount"}
      </button>
    );
  }
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={earmarkId ? "Change earmark" : "Earmark an amount"}
      onKeyDown={(e) => {
        if (e.key === "Escape") setOpen(false);
      }}
      className="space-y-3 rounded-card border border-line-subtle bg-surface p-4 shadow-popover"
    >
      <form
        className="space-y-3"
        onSubmit={async (e) => {
          e.preventDefault();
          const done = earmarkId
            ? await send("POST", `/goals/${goalId}/earmarks/${earmarkId}/changes`, { amount_after: amount.trim() })
            : await send("POST", `/goals/${goalId}/earmarks`, { account_id: accountId, amount: amount.trim() });
          setOpen(!done);
        }}
      >
        <label className="block text-sm">
          Amount to earmark (₹)
          <input ref={input} className={FIELD} inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
        </label>
        <p className="text-sm text-fg-secondary">
          Nothing moves. The money stays in the account; only this goal counts it. Enter 0 to release it.
        </p>
        {problem ? <Alert tone="danger" title="Couldn't earmark that" live>{problem}</Alert> : null}
        <div className="flex gap-3">
          <button type="submit" className={BUTTON_PRIMARY}>{earmarkId ? "Save earmark" : "Earmark this amount"}</button>
          <button type="button" className={BUTTON_SECONDARY} onClick={() => setOpen(false)}>Cancel</button>
        </div>
      </form>
    </div>
  );
}
