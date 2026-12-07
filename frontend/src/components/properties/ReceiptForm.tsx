"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { useSend } from "@/lib/useSend";

/** Make a rent receipt for a period. It counts only rent actually received in those months. */
export function ReceiptForm({ tenancyId }: { tenancyId: string }) {
  const { send, problem } = useSend();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [done, setDone] = useState(false);

  return (
    <form
      className="max-w-reading space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        void send("POST", `/tenancies/${tenancyId}/rent-receipts`, { from, to }).then(setDone);
      }}
    >
      <label className="block">
        <span className="text-sm">From</span>
        <input className={FIELD} type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
      </label>
      <label className="block">
        <span className="text-sm">To</span>
        <input className={FIELD} type="date" value={to} onChange={(e) => setTo(e.target.value)} />
      </label>
      {problem ? (
        <Alert tone="danger" title="Couldn't make the receipt" live>
          {problem}
        </Alert>
      ) : null}
      {done ? <Alert tone="success" title="Receipt saved to your documents." live /> : null}
      <button type="submit" className={BUTTON_PRIMARY}>
        Make receipt
      </button>
    </form>
  );
}
