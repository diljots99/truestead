"use client";

import { CircleAlert, CircleCheck, Plus, X } from "lucide-react";
import { useId } from "react";

import { BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { checkPercentTotal, parsePercent } from "@/lib/format/percent";

export interface PersonOption {
  id: string;
  display_name: string;
}

export interface ShareRow {
  personId: string;
  legal: string;
  responsibility: string;
  /** Responsibility follows the legal share until the person edits it. */
  linked: boolean;
}

export const BLANK_ROW: ShareRow = { personId: "", legal: "", responsibility: "", linked: true };

/** What the API takes: responsibility is left out while it still follows legal. */
export function toApiShares(rows: ShareRow[]) {
  return rows.map((r) => ({
    person_id: r.personId,
    legal_pct: parsePercent(r.legal) ?? r.legal,
    ...(r.linked ? {} : { responsibility_pct: parsePercent(r.responsibility) ?? r.responsibility }),
  }));
}

/** True when both columns add up to exactly 100 and every row has a person. */
export function sharesComplete(rows: ShareRow[]): boolean {
  return (
    rows.length > 0 &&
    rows.every((r) => r.personId) &&
    new Set(rows.map((r) => r.personId)).size === rows.length &&
    checkPercentTotal(rows.map((r) => r.legal)).ok &&
    checkPercentTotal(rows.map((r) => (r.linked ? r.legal : r.responsibility))).ok
  );
}

/**
 * Who legally holds an account and who bears it, as two columns of percentages that must each add
 * up to 100% (design-system/components.md "ShareEditor"). Controlled: the parent owns the rows.
 */
export function ShareEditor({
  people,
  rows,
  onChange,
  disabled = false,
  loading = false,
  error = null,
}: {
  people: PersonOption[];
  rows: ShareRow[];
  onChange: (rows: ShareRow[]) => void;
  disabled?: boolean;
  loading?: boolean;
  error?: string | null;
}) {
  const id = useId();
  if (loading) {
    return (
      <div role="status" aria-busy="true" className="h-24 animate-pulse rounded-control bg-surface-sunken">
        <span className="sr-only">Loading people</span>
      </div>
    );
  }
  const legal = checkPercentTotal(rows.map((r) => r.legal));
  const responsibility = checkPercentTotal(rows.map((r) => (r.linked ? r.legal : r.responsibility)));
  const update = (index: number, patch: Partial<ShareRow>) =>
    onChange(rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  const taken = new Set(rows.map((r) => r.personId));

  const total = (label: string, check: ReturnType<typeof checkPercentTotal>) => (
    <p className={`flex items-center gap-2 text-sm ${check.ok ? "text-success-fg" : "text-warning-fg"}`}>
      {check.ok ? <CircleCheck aria-hidden="true" className="size-4" /> : <CircleAlert aria-hidden="true" className="size-4" />}
      <span>
        {label} {check.text}
      </span>
    </p>
  );

  return (
    <div className="space-y-4">
      {error ? (
        <div role="alert" className="flex items-start gap-2 rounded-control border border-danger-border bg-danger-bg p-3 text-sm text-danger-fg">
          <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}
      {rows.length === 0 ? <p className="text-fg-secondary">Add the first holder.</p> : null}
      <ul className="space-y-3">
        {rows.map((row, index) => {
          const name = people.find((p) => p.id === row.personId)?.display_name ?? `Person ${index + 1}`;
          const legalBad = row.legal !== "" && parsePercent(row.legal) === null;
          const respBad = !row.linked && row.responsibility !== "" && parsePercent(row.responsibility) === null;
          return (
            <li key={index} className="grid gap-3 rounded-card border border-line-subtle p-3 hover:bg-hover sm:grid-cols-[1fr_8rem_8rem_auto]">
              <div className="space-y-1">
                <label htmlFor={`${id}-p${index}`} className="block text-sm font-medium">
                  Person {index + 1}
                </label>
                <select
                  id={`${id}-p${index}`}
                  value={row.personId}
                  disabled={disabled}
                  onChange={(e) => update(index, { personId: e.target.value })}
                  className={FIELD}
                >
                  <option value="">Choose a person</option>
                  {people.map((p) => (
                    <option key={p.id} value={p.id} disabled={taken.has(p.id) && p.id !== row.personId}>
                      {p.display_name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1">
                <label htmlFor={`${id}-l${index}`} className="block text-sm font-medium">
                  {name} legal %
                </label>
                <input
                  id={`${id}-l${index}`}
                  inputMode="decimal"
                  autoComplete="off"
                  disabled={disabled}
                  value={row.legal}
                  aria-invalid={legalBad ? true : undefined}
                  onChange={(e) => update(index, { legal: e.target.value })}
                  className={`${FIELD} tabular text-right`}
                />
              </div>
              <div className="space-y-1">
                <label htmlFor={`${id}-r${index}`} className="block text-sm font-medium">
                  {name} responsibility %
                </label>
                <input
                  id={`${id}-r${index}`}
                  inputMode="decimal"
                  autoComplete="off"
                  disabled={disabled}
                  value={row.linked ? row.legal : row.responsibility}
                  aria-invalid={respBad ? true : undefined}
                  onChange={(e) => update(index, { responsibility: e.target.value, linked: false })}
                  className={`${FIELD} tabular text-right`}
                />
              </div>
              <button
                type="button"
                disabled={disabled}
                onClick={() => onChange(rows.filter((_, i) => i !== index))}
                aria-label={`Remove ${name}`}
                className="mt-6 inline-flex size-10 items-center justify-center rounded-control text-fg-secondary hover:bg-hover disabled:opacity-50"
              >
                <X aria-hidden="true" className="size-4" />
              </button>
            </li>
          );
        })}
      </ul>
      <div role="status" className="space-y-1">
        {total("Legal shares", legal)}
        {total("Responsibility shares", responsibility)}
      </div>
      <button type="button" disabled={disabled} onClick={() => onChange([...rows, { ...BLANK_ROW }])} className={`${BUTTON_SECONDARY} inline-flex items-center gap-2`}>
        <Plus aria-hidden="true" className="size-4" />
        Add a person
      </button>
    </div>
  );
}
