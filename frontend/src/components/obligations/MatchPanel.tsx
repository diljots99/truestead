"use client";

import { useState } from "react";

import { Money } from "@/components/Money";
import { FormProblem } from "@/components/obligations/Problem";
import { BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import type { ApiMoney } from "@/lib/format/money";
import { useSend } from "@/lib/useSend";

export interface Proposal {
  id: string;
  proposed_amount: ApiMoney;
  reasons: string[];
}

export interface Credit {
  id: string;
  payee_label?: string;
  amount: ApiMoney;
  state: string;
}

/** Payments the app thinks belong to this bill. Nothing is matched until you say yes. */
export function ProposalInbox({ proposals }: { proposals: Proposal[] }) {
  const { send, problem } = useSend();
  if (proposals.length === 0) return null;
  return (
    <section aria-labelledby="proposals" className="space-y-2">
      <h2 id="proposals" className="text-xl font-semibold">
        Is this your payment?
      </h2>
      <FormProblem text={problem} />
      <ul className="space-y-2">
        {proposals.map((p) => (
          <li key={p.id} className="flex flex-wrap items-center gap-2">
            <Money value={p.proposed_amount} />
            <span className="text-sm text-fg-secondary">{p.reasons.join(", ")}</span>
            <button
              type="button"
              className={BUTTON_SECONDARY}
              onClick={() => void send("POST", `/match-proposals/${p.id}/accept`)}
            >
              Yes, it is
            </button>
            <button
              type="button"
              className={BUTTON_SECONDARY}
              onClick={() => void send("POST", `/match-proposals/${p.id}/reject`)}
            >
              No
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Money paid beyond a bill: put it towards another bill from the same payee, or let it go. */
export function CreditAssign({
  credits,
  occurrences,
}: {
  credits: Credit[];
  occurrences: { id: string; label: string }[];
}) {
  const { send, problem } = useSend();
  const [target, setTarget] = useState(occurrences[0]?.id ?? "");
  const open = credits.filter((c) => c.state === "open");
  if (open.length === 0) return null;
  return (
    <section aria-labelledby="credits" className="space-y-2">
      <h2 id="credits" className="text-xl font-semibold">
        Extra money paid
      </h2>
      <FormProblem text={problem} />
      <label htmlFor="credit-target" className="block text-sm font-medium">
        Put it towards
      </label>
      <select
        id="credit-target"
        className={`${FIELD} max-w-sm`}
        value={target}
        onChange={(e) => setTarget(e.target.value)}
      >
        {occurrences.map((o) => (
          <option key={o.id} value={o.id}>
            {o.label}
          </option>
        ))}
      </select>
      <ul className="space-y-2">
        {open.map((c) => (
          <li key={c.id} className="flex flex-wrap items-center gap-2">
            {c.payee_label ? <span>{c.payee_label}</span> : null}
            <Money value={c.amount} />
            <button
              type="button"
              className={BUTTON_SECONDARY}
              onClick={() => void send("POST", `/payment-credits/${c.id}/assign`, { occurrence_id: target })}
            >
              Put it there
            </button>
            <button
              type="button"
              className={BUTTON_SECONDARY}
              onClick={() => void send("POST", `/payment-credits/${c.id}/assign`, { dismiss: true })}
            >
              Leave it
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
