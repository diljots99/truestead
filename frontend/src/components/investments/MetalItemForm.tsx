"use client";

import { useState } from "react";

import {
  type PersonOption,
  type ShareRow,
  ShareEditor,
  sharesComplete,
  toApiShares,
} from "@/components/accounts/ShareEditor";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { parseAmountInput } from "@/lib/format/money";

import { useAction } from "./useAction";

/** Add gold or silver you hold: weight, purity, what you paid and any making charges (inside cost). */
export function MetalItemForm({
  people,
  ownerPersonId,
  today,
}: {
  people: PersonOption[];
  ownerPersonId: string;
  today: string;
}) {
  const { run, problem, setProblem, busy } = useAction();
  const [rows, setRows] = useState<ShareRow[]>([
    { personId: ownerPersonId, legal: "100", responsibility: "100", linked: true },
  ]);

  async function submit(form: HTMLFormElement) {
    const value = (name: string) => (form.elements.namedItem(name) as HTMLInputElement).value.trim();
    const weight = parseAmountInput(value("weight"));
    const cost = value("cost") ? parseAmountInput(value("cost")) : undefined;
    const making = value("making") ? parseAmountInput(value("making")) : undefined;
    if (!value("description") || weight === null || cost === null || making === null) {
      setProblem("Describe the item and enter its weight in grams, and any amounts like 240000.00.");
      return;
    }
    if (!sharesComplete(rows)) {
      setProblem("Who holds it must add up to 100% in both columns.");
      return;
    }
    await run("POST", "/metal-items", {
      metal: value("metal"),
      description: value("description"),
      weight_grams: weight,
      purity: value("purity"),
      effective_from: today,
      purchase_date: value("purchased") || undefined,
      cost,
      making_charges: making,
      shares: toApiShares(rows),
    });
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void submit(event.currentTarget);
      }}
      className="max-w-reading space-y-4"
      noValidate
    >
      {problem ? (
        <Alert tone="danger" title="This item wasn't saved" live>
          {problem}
        </Alert>
      ) : null}
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="space-y-1 text-sm">
          <span>Metal</span>
          <select name="metal" className={FIELD} defaultValue="gold">
            <option value="gold">Gold</option>
            <option value="silver">Silver</option>
          </select>
        </label>
        <label className="space-y-1 text-sm">
          <span>What it is</span>
          <input name="description" className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>Weight (grams)</span>
          <input name="weight" inputMode="decimal" className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>Purity</span>
          <select name="purity" className={FIELD} defaultValue="22K">
            {["24K", "22K", "18K", "14K", "999", "925", "unknown"].map((p) => (
              <option key={p} value={p}>
                {p === "unknown" ? "I don't know" : p}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm">
          <span>Bought on</span>
          <input name="purchased" type="date" max={today} className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>Total paid (₹)</span>
          <input name="cost" inputMode="decimal" className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>Making charges, included in that (₹)</span>
          <input name="making" inputMode="decimal" className={FIELD} />
        </label>
      </div>
      <fieldset className="space-y-2">
        <legend className="font-semibold">Who holds it</legend>
        <ShareEditor people={people} rows={rows} onChange={setRows} />
      </fieldset>
      <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
        {busy ? "Saving the item" : "Save the item"}
      </button>
    </form>
  );
}
