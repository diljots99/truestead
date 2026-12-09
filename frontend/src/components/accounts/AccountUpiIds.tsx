"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/Button";
import { FIELD } from "@/components/ui/field";
import { f05 } from "@/lib/f05";
import type { UpiRef } from "@/lib/payees";

/**
 * The UPI ids of one account. A payment to one of them is recognised as a transfer between your
 * own accounts. An account can have any number.
 */
export function AccountUpiIds({ accountId, canEdit }: { accountId: string; canEdit: boolean }) {
  const [ids, setIds] = useState<UpiRef[] | null>(null);
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let current = true;
    f05<{ results: UpiRef[] }>("GET", `/financial-accounts/${accountId}/upi-ids`, undefined, "We couldn't load the UPI ids.").then(
      (r) => {
        if (!current) return;
        if (r.ok) setIds(r.data.results);
        else setError(r.message);
      },
    );
    return () => {
      current = false;
    };
  }, [accountId, attempt]);

  async function add() {
    setError(null);
    const r = await f05("POST", `/financial-accounts/${accountId}/upi-ids`, { value });
    if (!r.ok) return setError(r.message);
    setValue("");
    setAttempt((n) => n + 1);
  }

  async function remove(id: string) {
    setError(null);
    const r = await f05("DELETE", `/financial-accounts/${accountId}/upi-ids/${id}`);
    if (!r.ok) return setError(r.message);
    setAttempt((n) => n + 1);
  }

  return (
    <section aria-labelledby="upi-heading" className="space-y-3">
      <h2 id="upi-heading" className="text-lg font-semibold">
        UPI ids for this account
      </h2>
      <p className="max-w-reading text-fg-secondary">
        A payment to one of these is shown as a transfer between your own accounts, not as money paid to someone.
      </p>
      {ids && ids.length === 0 ? <p className="text-fg-secondary">No UPI id added yet.</p> : null}
      <ul className="space-y-1">
        {(ids ?? []).map((u) => (
          <li key={u.id} className="flex flex-wrap items-center gap-2">
            <span>{u.value}</span>
            {canEdit ? (
              <Button variant="ghost" size="compact" onClick={() => void remove(u.id)}>
                {`Remove ${u.value}`}
              </Button>
            ) : null}
          </li>
        ))}
      </ul>
      {error ? (
        <p role="alert" className="text-danger-fg">
          {error}
        </p>
      ) : null}
      {canEdit ? (
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            void add();
          }}
        >
          <div className="grid gap-1">
            <label htmlFor="account-upi" className="text-sm font-medium">
              Add a UPI id
            </label>
            <input id="account-upi" className={FIELD} value={value} onChange={(e) => setValue(e.target.value)} />
          </div>
          <Button type="submit" variant="secondary">
            Add UPI id
          </Button>
        </form>
      ) : (
        <p className="text-sm text-fg-secondary">Only the household owner can add or remove UPI ids.</p>
      )}
    </section>
  );
}
