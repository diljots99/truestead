"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { FIELD } from "@/components/ui/field";
import { dashboardQuery, dateWords } from "@/lib/networth";

export interface PersonOption {
  id: string;
  name: string;
}

interface Props {
  path: string;
  scope: string;
  basis: string;
  asOf: string;
  people: PersonOption[];
  /** A member sees only their own figures and cannot widen the scope. */
  canChooseScope: boolean;
  /** Other parts of the address (a report's period, a date range) that must survive a change. */
  keep?: Record<string, string>;
  /** The new design: the prototype's wording, and a line saying what the totals cover. */
  note?: { today: string };
}

/** Scope, basis and as-of date. Changing one reloads the page with it in the address. */
export function DashboardControls({ path, scope, basis, asOf, people, canChooseScope, keep, note }: Props) {
  const router = useRouter();
  const [value, setValue] = useState({ scope, basis, as_of: asOf });

  function change(next: Partial<typeof value>) {
    const merged = { ...value, ...next };
    setValue(merged);
    const query = new URLSearchParams(dashboardQuery(merged));
    for (const [name, v] of Object.entries(keep ?? {})) query.set(name, v);
    const text = query.toString();
    router.push(text ? `${path}?${text}` : path);
  }

  const person = people.find((p) => p.id === value.scope)?.name;
  const counted = value.basis === "responsibility" ? "who is responsible for it" : "legal ownership";
  const form = (
    <form
      className="flex flex-wrap items-end gap-3"
      aria-label="Choose what to show"
      onSubmit={(e) => e.preventDefault()}
    >
      {canChooseScope ? (
        <label className="space-y-1 text-sm">
          <span className="block text-fg-secondary">{note ? "Whose" : "Whose money"}</span>
          <select className={FIELD} value={value.scope} onChange={(e) => change({ scope: e.target.value })}>
            <option value="household">{note ? "The household" : "Household"}</option>
            {people.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
      ) : null}
      <label className="space-y-1 text-sm">
        <span className="block text-fg-secondary">Counted by</span>
        <select className={FIELD} value={value.basis} onChange={(e) => change({ basis: e.target.value })}>
          <option value="legal">{note ? "Legal ownership" : "Who owns it"}</option>
          <option value="responsibility">Who is responsible for it</option>
        </select>
      </label>
      <label className="space-y-1 text-sm">
        <span className="block text-fg-secondary">As of</span>
        <input
          type="date"
          className={FIELD}
          value={value.as_of}
          onChange={(e) => e.target.value && change({ as_of: e.target.value })}
        />
      </label>
    </form>
  );
  if (!note) return form;
  return (
    <div className="space-y-2">
      <div className="rounded-card border border-line-subtle bg-surface p-4">{form}</div>
      <p className="text-sm text-fg-secondary">
        {person ? `${person}'s part, counted by ${counted}` : "Everything the household has"}, as of{" "}
        {dateWords(value.as_of || note.today)}.
      </p>
    </div>
  );
}
