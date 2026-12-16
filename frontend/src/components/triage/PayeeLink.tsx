"use client";

import { useEffect, useState } from "react";

import { BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { f05 } from "@/lib/f05";

export interface PayeeChoice {
  id: string;
  name: string;
}

interface Link {
  payee_id: string | null;
  payee_name: string | null;
}

const NEW = "__new";

/** "Who was it with": the prototype's payee select, saved as soon as it is chosen. Mount with key={entryId}. */
export function PayeeLink({ entryId, payees }: { entryId: string; payees: PayeeChoice[] }) {
  const [linked, setLinked] = useState<Link>({ payee_id: null, payee_name: null });
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const [said, setSaid] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    void f05<Link>("GET", `/entries/${entryId}/payee`).then((result) => {
      if (live && result.ok) setLinked(result.data);
    });
    return () => {
      live = false;
    };
  }, [entryId]);

  async function save(body: { payee_id?: string | null; name?: string }) {
    setBusy(true);
    setSaid("");
    const result = await f05<Link>("PUT", `/entries/${entryId}/payee`, body, "Couldn't link this. Try again.");
    setBusy(false);
    if (!result.ok) {
      setSaid(result.message);
      return;
    }
    setLinked(result.data);
    setAdding(false);
    setName("");
    setSaid(result.data.payee_name ? `Linked to ${result.data.payee_name}.` : "Link removed.");
  }

  const known = payees.some((p) => p.id === linked.payee_id);
  return (
    <div className="space-y-1">
      <label htmlFor="payee-link" className="block text-sm font-medium">
        Who was it with (optional)
      </label>
      <select
        id="payee-link"
        className={FIELD}
        disabled={busy}
        aria-describedby="payee-help"
        value={adding ? NEW : (linked.payee_id ?? "")}
        onChange={(e) => {
          if (e.target.value === NEW) setAdding(true);
          else {
            setAdding(false);
            void save({ payee_id: e.target.value || null });
          }
        }}
      >
        <option value="">Not linked</option>
        {linked.payee_id && !known ? <option value={linked.payee_id}>{linked.payee_name}</option> : null}
        {payees.map((p) => (
          <option key={p.id} value={p.id}>
            {p.name}
          </option>
        ))}
        <option value={NEW}>Add a new person or business…</option>
      </select>
      <p id="payee-help" className="text-sm text-fg-muted">
        Linking helps your rules and UPI ids learn who this is.
      </p>
      {adding ? (
        <div className="flex flex-wrap items-end gap-2">
          <label htmlFor="payee-new" className="sr-only">
            Name of the person or business
          </label>
          <input id="payee-new" className={FIELD} maxLength={200} value={name} onChange={(e) => setName(e.target.value)} />
          <button type="button" className={BUTTON_SECONDARY} disabled={busy || !name.trim()} onClick={() => void save({ name })}>
            Add and link
          </button>
        </div>
      ) : null}
      <p role="status" className="text-sm text-fg-secondary">
        {said}
      </p>
    </div>
  );
}
