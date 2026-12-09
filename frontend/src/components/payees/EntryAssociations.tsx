"use client";

import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { FIELD } from "@/components/ui/field";
import { f05 } from "@/lib/f05";
import { formatMoney } from "@/lib/format/money";
import { type Association, type PayeeEntry, KIND_WORDS } from "@/lib/payees";

/**
 * What one payment was, in parts. A payment can be several things (part loan repayment, part
 * shared cost): each part names the person, what it was and how much of the payment it covers.
 * The bank's narration is never changed.
 */
export function EntryAssociations({
  entry,
  payeeId,
  canEdit,
  onChanged,
}: {
  entry: PayeeEntry;
  payeeId: string;
  canEdit: boolean;
  onChanged: () => void;
}) {
  const [adding, setAdding] = useState(false);
  const [kind, setKind] = useState("lent");
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const idPrefix = `assoc-${entry.entry_id}`;

  async function add() {
    setError(null);
    const body: Record<string, string> = { payee_id: payeeId, kind };
    if (amount.trim()) body.amount = amount.trim();
    if (note.trim()) body.note = note.trim();
    const result = await f05("POST", `/entries/${entry.entry_id}/associations`, body);
    if (!result.ok) return setError(result.message);
    setAdding(false);
    setAmount("");
    setNote("");
    onChanged();
  }

  async function remove(a: Association) {
    const result = await f05("DELETE", `/associations/${a.id}`);
    if (!result.ok) return setError(result.message);
    onChanged();
  }

  return (
    <div className="space-y-2">
      {entry.associations.length === 0 ? (
        <p className="text-sm text-fg-secondary">No meaning added yet.</p>
      ) : (
        <ul className="space-y-1 text-sm">
          {entry.associations.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center gap-2">
              <span>
                {KIND_WORDS[a.kind] ?? a.kind}
                {a.amount ? `: ${formatMoney({ amount: a.amount, currency: entry.currency }).text}` : ": all of it"}
                {a.note ? ` (${a.note})` : ""}
              </span>
              {canEdit ? (
                <Button variant="ghost" size="compact" onClick={() => void remove(a)}>
                  Remove
                </Button>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      {error ? (
        <p role="alert" className="text-sm text-danger-fg">
          {error}
        </p>
      ) : null}
      {canEdit && !adding ? (
        <Button variant="secondary" size="compact" onClick={() => setAdding(true)}>
          Add a meaning
        </Button>
      ) : null}
      {adding ? (
        <div className="grid max-w-reading gap-2 sm:grid-cols-3">
          <div className="grid gap-1">
            <label htmlFor={`${idPrefix}-kind`} className="text-sm font-medium">
              What was it
            </label>
            <select id={`${idPrefix}-kind`} className={FIELD} value={kind} onChange={(e) => setKind(e.target.value)}>
              {Object.entries(KIND_WORDS).map(([value, words]) => (
                <option key={value} value={value}>
                  {words}
                </option>
              ))}
            </select>
          </div>
          <div className="grid gap-1">
            <label htmlFor={`${idPrefix}-amount`} className="text-sm font-medium">
              Part of the payment
            </label>
            <input
              id={`${idPrefix}-amount`}
              className={FIELD}
              inputMode="decimal"
              placeholder="Leave empty for all of it"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
            />
          </div>
          <div className="grid gap-1">
            <label htmlFor={`${idPrefix}-note`} className="text-sm font-medium">
              Note
            </label>
            <input id={`${idPrefix}-note`} className={FIELD} value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
          <div className="flex gap-2 sm:col-span-3">
            <Button onClick={() => void add()}>Save meaning</Button>
            <Button variant="secondary" onClick={() => setAdding(false)}>
              Cancel
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
