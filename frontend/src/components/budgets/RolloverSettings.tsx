"use client";

import { useState } from "react";

import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { displayDate } from "@/lib/dates";
import { type CategoryChoice, f05 } from "@/lib/f05";

export interface RolloverRule {
  id: string;
  scope: string;
  category_id: string | null;
  mode: string;
  effective_from_period: string;
}

/** Carry what is left (or overspent) into the next month. A change applies from next month on. */
export function RolloverSettings({
  rules,
  categories,
  canSetHousehold,
}: {
  rules: RolloverRule[];
  categories: CategoryChoice[];
  canSetHousehold: boolean;
}) {
  const [list, setList] = useState(rules);
  const [scope, setScope] = useState(canSetHousehold ? "household" : "personal");
  const [category, setCategory] = useState("");
  const [mode, setMode] = useState("on");
  const [message, setMessage] = useState("");
  const name = (id: string | null) => categories.find((c) => c.category_id === id)?.name ?? "Every category";

  async function save() {
    const result = await f05<{ id: string; effective_from_period: string }>("PUT", "/budgets/rollover", {
      scope,
      mode,
      category_id: category || null,
    });
    if (!result.ok) {
      setMessage(result.message);
      return;
    }
    setList((l) => [
      ...l,
      { id: result.data.id, scope, mode, category_id: category || null, effective_from_period: result.data.effective_from_period },
    ]);
    setMessage(`Saved. It applies from ${displayDate(result.data.effective_from_period)}.`);
  }

  return (
    <div className="space-y-4">
      <ul className="divide-y divide-line-subtle rounded-card border border-line-subtle bg-surface">
        {list.length === 0 ? <li className="px-4 py-3 text-fg-secondary">Nothing carries over yet.</li> : null}
        {list.map((r) => (
          <li key={r.id} className="px-4 py-2 text-sm">
            {name(r.category_id)}: {r.mode === "on" ? "carry over" : "start fresh"} from {displayDate(r.effective_from_period)}
          </li>
        ))}
      </ul>
      <form
        className="grid gap-3 sm:grid-cols-3"
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <div className="space-y-1">
          <label htmlFor="roll-scope" className="block text-sm font-medium">
            For
          </label>
          <select id="roll-scope" value={scope} onChange={(e) => setScope(e.target.value)} className={FIELD}>
            {canSetHousehold ? <option value="household">Household</option> : null}
            <option value="personal">Mine</option>
          </select>
        </div>
        <div className="space-y-1">
          <label htmlFor="roll-category" className="block text-sm font-medium">
            Category
          </label>
          <select id="roll-category" value={category} onChange={(e) => setCategory(e.target.value)} className={FIELD}>
            <option value="">Every category</option>
            {categories.map((c) => (
              <option key={c.category_id} value={c.category_id}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <label htmlFor="roll-mode" className="block text-sm font-medium">
            Leftovers
          </label>
          <select id="roll-mode" value={mode} onChange={(e) => setMode(e.target.value)} className={FIELD}>
            <option value="on">Carry over</option>
            <option value="off">Start fresh</option>
          </select>
        </div>
        <button type="submit" className={BUTTON_PRIMARY}>
          Save rollover
        </button>
      </form>
      <p role="status" className="text-sm text-fg-secondary">
        {message}
      </p>
    </div>
  );
}
