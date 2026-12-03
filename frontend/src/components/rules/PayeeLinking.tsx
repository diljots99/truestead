"use client";

import { useState } from "react";

import { BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { f05 } from "@/lib/f05";

export interface PayeeView {
  id: string;
  name: string;
  is_person: boolean;
  aliases: string[];
}

/** Payees seen on your lines: rename, mark as a person, or merge two that are the same. */
export function PayeeLinking({ initial }: { initial: PayeeView[] }) {
  const [payees, setPayees] = useState(initial);
  const [names, setNames] = useState<Record<string, string>>({});
  const [target, setTarget] = useState<Record<string, string>>({});
  const [undo, setUndo] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function rename(p: PayeeView) {
    const name = names[p.id] ?? p.name;
    const result = await f05("PATCH", `/payees/${p.id}`, { name });
    if (result.ok) setPayees((all) => all.map((x) => (x.id === p.id ? { ...x, name } : x)));
    else setError(result.message);
  }

  async function mark(p: PayeeView) {
    const result = await f05("PATCH", `/payees/${p.id}`, { is_person: !p.is_person });
    if (result.ok) setPayees((all) => all.map((x) => (x.id === p.id ? { ...x, is_person: !x.is_person } : x)));
    else setError(result.message);
  }

  async function merge(p: PayeeView) {
    const into = target[p.id];
    const result = await f05<{ merge_id: string }>("POST", `/payees/${p.id}/merge`, { into_payee_id: into });
    if (!result.ok) {
      setError(result.message);
      return;
    }
    setPayees((all) => all.filter((x) => x.id !== p.id));
    setUndo(result.data.merge_id);
    setNote(`Merged ${p.name} into ${payees.find((x) => x.id === into)?.name}.`);
  }

  async function undoMerge() {
    const result = await f05("POST", `/payees/merges/${undo}/undo`, {});
    if (result.ok) {
      setNote("Merge undone. Reload to see both payees.");
      setUndo(null);
    } else setError(result.message);
  }

  return (
    <div className="space-y-3">
      {error ? (
        <p role="alert" className="text-sm text-danger-fg">
          {error}
        </p>
      ) : null}
      <p role="status" className="text-sm text-fg-secondary">
        {note}
        {undo ? (
          <button type="button" onClick={() => void undoMerge()} className="ml-2 underline">
            Undo merge
          </button>
        ) : null}
      </p>
      {payees.length === 0 ? <p className="text-fg-secondary">No payees yet. They appear as lines are categorised.</p> : null}
      <ul className="divide-y divide-line-subtle rounded-card border border-line-subtle bg-surface">
        {payees.map((p) => (
          <li key={p.id} className="space-y-2 px-4 py-3">
            <div className="flex flex-wrap items-end gap-2">
              <div className="space-y-1">
                <label htmlFor={`name-${p.id}`} className="block text-sm font-medium">
                  Name of {p.name}
                </label>
                <input
                  id={`name-${p.id}`}
                  value={names[p.id] ?? p.name}
                  onChange={(e) => setNames((n) => ({ ...n, [p.id]: e.target.value }))}
                  className={FIELD}
                />
              </div>
              <button type="button" onClick={() => void rename(p)} className={BUTTON_SECONDARY}>
                Rename {p.name}
              </button>
              <label className="flex min-h-10 items-center gap-2 text-sm">
                <input type="checkbox" checked={p.is_person} onChange={() => void mark(p)} className="size-4" />
                {p.name} is a person
              </label>
            </div>
            {p.aliases.length > 0 ? <p className="text-xs text-fg-muted">Also seen as {p.aliases.join(", ")}</p> : null}
            {payees.length > 1 ? (
              <div className="flex flex-wrap items-end gap-2">
                <div className="space-y-1">
                  <label htmlFor={`into-${p.id}`} className="block text-sm font-medium">
                    Merge {p.name} into
                  </label>
                  <select
                    id={`into-${p.id}`}
                    value={target[p.id] ?? ""}
                    onChange={(e) => setTarget((t) => ({ ...t, [p.id]: e.target.value }))}
                    className={FIELD}
                  >
                    <option value="">Choose a payee</option>
                    {payees
                      .filter((x) => x.id !== p.id)
                      .map((x) => (
                        <option key={x.id} value={x.id}>
                          {x.name}
                        </option>
                      ))}
                  </select>
                </div>
                <button type="button" disabled={!target[p.id]} onClick={() => void merge(p)} className={BUTTON_SECONDARY}>
                  Merge {p.name}
                </button>
              </div>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
