"use client";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";

import { useAction } from "./useAction";

const KINDS: [string, string][] = [
  ["split", "Split"],
  ["bonus", "Bonus"],
  ["rights", "Rights issue"],
  ["name_change", "Name change"],
  ["merger", "Merger"],
];

/** A split, bonus or other corporate action, applied to every holding of the instrument. */
export function CorporateActionForm({ instrumentId }: { instrumentId: string }) {
  const { run, problem, setProblem, busy } = useAction();

  async function submit(form: HTMLFormElement) {
    const value = (name: string) => (form.elements.namedItem(name) as HTMLInputElement).value.trim();
    const num = Number(value("num"));
    const den = Number(value("den"));
    if (!value("date") || !Number.isInteger(num) || !Number.isInteger(den) || num < 1 || den < 1) {
      setProblem("Enter the date and a ratio of whole numbers, like 1 for 2.");
      return;
    }
    const done = await run("POST", "/corporate-actions", {
      instrument_id: instrumentId,
      kind: value("kind"),
      effective_date: value("date"),
      ratio_num: num,
      ratio_den: den,
      rights_price: value("rights_price") || undefined,
      source_note: value("note"),
    });
    if (done) form.reset();
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void submit(event.currentTarget);
      }}
      className="max-w-reading space-y-3"
      noValidate
    >
      <h2 className="text-lg font-semibold">Record a corporate action</h2>
      {problem ? (
        <Alert tone="danger" title="This wasn't saved" live>
          {problem}
        </Alert>
      ) : null}
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="space-y-1 text-sm">
          <span>Kind</span>
          <select name="kind" className={FIELD} defaultValue="split">
            {KINDS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm">
          <span>Effective date</span>
          <input name="date" type="date" className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>New units</span>
          <input name="num" inputMode="numeric" className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>For every held</span>
          <input name="den" inputMode="numeric" className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>Rights price (₹), for a rights issue</span>
          <input name="rights_price" inputMode="decimal" className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>Where you read about it</span>
          <input name="note" className={FIELD} />
        </label>
      </div>
      <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
        {busy ? "Saving" : "Save the action"}
      </button>
    </form>
  );
}
