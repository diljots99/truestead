"use client";

import { useEffect, useState } from "react";

import { EntryAssociations } from "@/components/payees/EntryAssociations";
import { MergePayee } from "@/components/payees/MergePayee";
import { Button } from "@/components/ui/Button";
import { FIELD } from "@/components/ui/field";
import { displayDate } from "@/lib/dates";
import { f05 } from "@/lib/f05";
import { formatMoney } from "@/lib/format/money";
import {
  type BalanceDetail,
  type PayeeEntry,
  type PayeeRow,
  KIND_WORDS,
  balanceWords,
} from "@/lib/payees";

interface EntryPage {
  count: number;
  results: PayeeEntry[];
}

const FAILED = "We couldn't load this. Check your connection, then try again.";

/** One person: UPI ids, name variants, notes, what they owe or are owed, and their payments. */
export function PayeeDetail({
  person,
  canEdit,
  onChanged,
  onClose,
}: {
  person: PayeeRow;
  canEdit: boolean;
  onChanged: () => void;
  onClose: () => void;
}) {
  const [entries, setEntries] = useState<PayeeEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [balance, setBalance] = useState<BalanceDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [upi, setUpi] = useState("");
  const [notes, setNotes] = useState(person.notes);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let current = true;
    Promise.all([
      f05<EntryPage>("GET", `/payees/${person.id}/entries?page=${page}&page_size=10`, undefined, FAILED),
      f05<BalanceDetail>("GET", `/payees/${person.id}/balance`, undefined, FAILED),
    ]).then(([list, bal]) => {
      if (!current) return;
      if (!list.ok) return setError(list.message);
      if (!bal.ok) return setError(bal.message);
      setError(null);
      setEntries(list.data.results);
      setTotal(list.data.count);
      setBalance(bal.data);
    });
    return () => {
      current = false;
    };
  }, [person.id, page, attempt]);

  function refresh() {
    setAttempt((n) => n + 1);
    onChanged();
  }

  async function addUpi() {
    const result = await f05("POST", `/payees/${person.id}/upi-ids`, { value: upi });
    if (!result.ok) return setError(result.message);
    setUpi("");
    refresh();
  }

  async function removeUpi(id: string) {
    const result = await f05("DELETE", `/upi-ids/${id}`);
    if (!result.ok) return setError(result.message);
    refresh();
  }

  async function reread(id: string) {
    const result = await f05<{ entries: number; changed: number }>("POST", `/upi-ids/${id}/rescan`, {});
    if (!result.ok) return setError(result.message);
    refresh();
  }

  async function saveNotes() {
    const result = await f05("PATCH", `/payees/${person.id}`, { notes });
    if (!result.ok) return setError(result.message);
    refresh();
  }

  const lastPage = Math.max(1, Math.ceil(total / 10));

  return (
    <section aria-labelledby="person-heading" className="space-y-6 rounded-card border border-line-subtle bg-surface p-4">
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 id="person-heading" className="font-serif text-2xl font-semibold">
            {person.name}
          </h2>
          <p className="text-fg-secondary">{balanceWords(
              balance ? { amount: balance.balance, currency: balance.currency, direction: balance.direction } : person.balance,
            )}</p>
        </div>
        <Button variant="secondary" onClick={onClose}>
          Close
        </Button>
      </header>
      {error ? (
        <p role="alert" className="text-danger-fg">
          {error}
        </p>
      ) : null}

      <div className="space-y-2">
        <h3 className="font-semibold">UPI ids</h3>
        {person.upi_ids.length === 0 ? <p className="text-sm text-fg-secondary">No UPI id yet.</p> : null}
        <ul className="space-y-1">
          {person.upi_ids.map((u) => (
            <li key={u.id} className="flex flex-wrap items-center gap-2 text-sm">
              <span>{u.value}</span>
              {canEdit ? (
                <>
                  <Button variant="ghost" size="compact" onClick={() => void reread(u.id)}>
                    {`Re-read payments for ${u.value}`}
                  </Button>
                  <Button variant="ghost" size="compact" onClick={() => void removeUpi(u.id)}>
                    {`Remove ${u.value}`}
                  </Button>
                </>
              ) : null}
            </li>
          ))}
        </ul>
        {canEdit ? (
          <form
            className="flex flex-wrap items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              void addUpi();
            }}
          >
            <div className="grid gap-1">
              <label htmlFor="new-upi" className="text-sm font-medium">
                Add a UPI id
              </label>
              <input id="new-upi" className={FIELD} value={upi} onChange={(e) => setUpi(e.target.value)} />
            </div>
            <Button type="submit" variant="secondary">
              Add UPI id
            </Button>
          </form>
        ) : null}
      </div>

      <div className="space-y-1">
        <h3 className="font-semibold">Names seen on statements</h3>
        {person.name_variants.length === 0 ? (
          <p className="text-sm text-fg-secondary">No other names.</p>
        ) : (
          <p className="text-sm">{person.name_variants.join(", ")}</p>
        )}
      </div>

      <div className="space-y-2">
        <label htmlFor="person-notes" className="font-semibold">
          Notes
        </label>
        <textarea
          id="person-notes"
          className={`${FIELD} min-h-20`}
          value={notes}
          readOnly={!canEdit}
          onChange={(e) => setNotes(e.target.value)}
        />
        {canEdit ? (
          <Button variant="secondary" onClick={() => void saveNotes()}>
            Save notes
          </Button>
        ) : null}
      </div>

      <div className="space-y-2">
        <h3 className="font-semibold">Money lent and repaid</h3>
        {balance && balance.rows.length > 0 ? (
          <table className="w-full max-w-reading text-sm">
            <caption className="sr-only">Running balance with {person.name}</caption>
            <thead>
              <tr className="text-left">
                <th scope="col">Date</th>
                <th scope="col">What</th>
                <th scope="col">Amount</th>
                <th scope="col">Balance after</th>
              </tr>
            </thead>
            <tbody>
              {balance.rows.map((r) => (
                <tr key={r.association_id}>
                  <td>{displayDate(r.date)}</td>
                  <td>{KIND_WORDS[r.kind] ?? r.kind}</td>
                  <td>{formatMoney({ amount: r.amount, currency: balance.currency ?? "INR" }).text}</td>
                  <td>
                    {r.running === null
                      ? "Unknown"
                      : formatMoney({ amount: r.running, currency: balance.currency! }).text}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="text-sm text-fg-secondary">
            Nothing lent or repaid yet. Add a meaning to a payment below to start a running balance.
          </p>
        )}
      </div>

      <div className="space-y-3">
        <h3 className="font-semibold">Payments</h3>
        {entries.length === 0 ? <p className="text-sm text-fg-secondary">No payments are linked to this person.</p> : null}
        <ul className="space-y-4">
          {entries.map((e) => (
            <li key={e.entry_id} className="space-y-1 border-t border-line-subtle pt-3">
              <p className="text-sm">
                <span className="font-medium">{displayDate(e.date)}</span>
                {" · "}
                {e.direction === "in" ? "Received " : e.direction === "out" ? "Paid " : ""}
                {formatMoney({ amount: e.amount, currency: e.currency }).text}
              </p>
              <p className="text-sm text-fg-secondary">{e.narration}</p>
              <EntryAssociations entry={e} payeeId={person.id} canEdit={canEdit} onChanged={refresh} />
            </li>
          ))}
        </ul>
        {total > 10 ? (
          <nav aria-label="Payments pages" className="flex items-center gap-2">
            <Button variant="secondary" size="compact" disabled={page <= 1} onClick={() => setPage(page - 1)}>
              Newer
            </Button>
            <span className="text-sm">{`Page ${page} of ${lastPage}`}</span>
            <Button variant="secondary" size="compact" disabled={page >= lastPage} onClick={() => setPage(page + 1)}>
              Older
            </Button>
          </nav>
        ) : null}
      </div>

      {canEdit ? <MergePayee person={person} onMerged={onChanged} /> : null}
    </section>
  );
}
