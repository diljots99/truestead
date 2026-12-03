"use client";

import { useState } from "react";

import { Money } from "@/components/Money";
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from "@/components/ui/field";
import { displayDate } from "@/lib/dates";
import { f05, inr } from "@/lib/f05";

export interface RecurringProposalView {
  id: string;
  name: string;
  frequency: string;
  amount_class: string;
  amount: string;
  next_expected: string;
  evidence: { date: string; amount: string }[];
}

const FREQUENCY = { weekly: "Weekly", monthly: "Monthly", quarterly: "Every 3 months", yearly: "Yearly" } as Record<string, string>;

/** Payments that look like they repeat. Accepting creates the recurring item; dismissing is remembered. */
export function RecurringProposals({ initial }: { initial: RecurringProposalView[] }) {
  const [items, setItems] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState("");

  async function act(p: RecurringProposalView, action: "accept" | "dismiss") {
    const result = await f05("POST", `/recurring-proposals/${p.id}/${action}`, {});
    if (!result.ok) {
      setError(result.message);
      return;
    }
    setError(null);
    setItems((all) => all.filter((x) => x.id !== p.id));
    setNote(action === "accept" ? `${p.name} is now a recurring item.` : `We won't suggest ${p.name} again.`);
  }

  return (
    <div className="space-y-3">
      <p role="status" className="text-sm text-fg-secondary">
        {note}
      </p>
      {error ? (
        <p role="alert" className="text-sm text-danger-fg">
          {error}
        </p>
      ) : null}
      {items.length === 0 ? (
        <div className="rounded-card border border-line-subtle bg-surface p-6">
          <h2 className="text-xl font-semibold">No repeating payments found</h2>
          <p className="text-fg-secondary">Suggested: we look for the same payee paid on a regular rhythm.</p>
        </div>
      ) : (
        <ul className="space-y-3">
          {items.map((p) => (
            <li key={p.id} className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
              <p className="font-medium">
                {p.name} · {FREQUENCY[p.frequency] ?? p.frequency} · {p.amount_class === "fixed" ? "about" : "varies around"}{" "}
                <Money value={inr(p.amount)} flow="out" />
              </p>
              <p className="text-sm text-fg-secondary">
                Suggested because of {p.evidence.length} payments. Next expected {displayDate(p.next_expected)}.
              </p>
              <details>
                <summary className="cursor-pointer text-sm">Show the payments</summary>
                <ul className="mt-1 text-sm">
                  {p.evidence.map((e) => (
                    <li key={e.date}>
                      {displayDate(e.date)} · <Money value={inr(e.amount)} flow="out" />
                    </li>
                  ))}
                </ul>
              </details>
              <div className="flex gap-2">
                <button type="button" onClick={() => void act(p, "accept")} className={BUTTON_PRIMARY}>
                  Track {p.name}
                </button>
                <button type="button" onClick={() => void act(p, "dismiss")} className={BUTTON_SECONDARY}>
                  Not recurring
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
