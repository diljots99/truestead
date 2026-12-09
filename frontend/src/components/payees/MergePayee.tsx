"use client";

import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { FIELD } from "@/components/ui/field";
import { f05 } from "@/lib/f05";
import type { PayeePage, PayeeRow } from "@/lib/payees";

/**
 * Merge this person into another: their UPI ids, name variants, payments, parts and roles move to
 * the one you keep. Nothing is deleted and the merge can be undone.
 */
export function MergePayee({ person, onMerged }: { person: PayeeRow; onMerged: () => void }) {
  const [search, setSearch] = useState("");
  const [found, setFound] = useState<PayeeRow[] | null>(null);
  const [mergeId, setMergeId] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function look() {
    setError(null);
    const q = new URLSearchParams({ page: "1", page_size: "8", search: search.trim(), ordering: "name" });
    const result = await f05<PayeePage>("GET", `/payees?${q.toString()}`);
    if (!result.ok) return setError(result.message);
    setFound(result.data.results.filter((p) => p.id !== person.id));
  }

  async function merge(into: PayeeRow) {
    setError(null);
    const result = await f05<{ merge_id: string }>("POST", `/payees/${person.id}/merge`, { into_payee_id: into.id });
    if (!result.ok) return setError(result.message);
    setMergeId(result.data.merge_id);
    onMerged();
    setFound(null);
    setMessage(`Merged ${person.name} into ${into.name}.`);
  }

  async function undo() {
    const result = await f05("POST", `/payees/merges/${mergeId}/undo`, {});
    if (!result.ok) return setError(result.message);
    setMergeId(null);
    setMessage("Merge undone.");
    onMerged();
  }

  return (
    <section aria-labelledby={`merge-${person.id}`} className="space-y-2">
      <h3 id={`merge-${person.id}`} className="font-semibold">
        Merge into another person
      </h3>
      <p className="max-w-reading text-sm text-fg-secondary">
        Use this when two entries in the list are the same person. Search for the one to keep.
      </p>
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void look();
        }}
      >
        <div className="grid gap-1">
          <label htmlFor={`merge-search-${person.id}`} className="text-sm font-medium">
            Name or UPI id to keep
          </label>
          <input
            id={`merge-search-${person.id}`}
            className={FIELD}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <Button type="submit" variant="secondary">
          Find people
        </Button>
      </form>
      {error ? (
        <p role="alert" className="text-sm text-danger-fg">
          {error}
        </p>
      ) : null}
      {found && found.length === 0 ? <p className="text-sm text-fg-secondary">Nobody else matches that.</p> : null}
      {found && found.length > 0 ? (
        <ul className="space-y-1">
          {found.map((p) => (
            <li key={p.id} className="flex flex-wrap items-center gap-2 text-sm">
              <span>
                {p.name}
                {p.upi_ids[0] ? ` · ${p.upi_ids[0].value}` : ""}
              </span>
              <Button size="compact" variant="secondary" onClick={() => void merge(p)}>
                {`Merge into ${p.name}`}
              </Button>
            </li>
          ))}
        </ul>
      ) : null}
      <p role="status" className="text-sm text-fg-secondary">
        {message}
        {mergeId ? (
          <Button variant="ghost" size="compact" onClick={() => void undo()}>
            Undo merge
          </Button>
        ) : null}
      </p>
    </section>
  );
}
