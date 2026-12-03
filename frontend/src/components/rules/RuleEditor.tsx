"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { CONDITION_WORDS, type CategoryChoice, type Condition, f05 } from "@/lib/f05";

const KINDS = Object.keys(CONDITION_WORDS).filter((k) => k !== "amount_between");

export interface RuleView {
  id: string;
  name: string;
  conditions: Condition[];
  category_id: string | null;
  enabled: boolean;
  origin: string;
  usage_count: number;
}

/**
 * Create a rule from one condition and a category. Rules the app learns or you write give the
 * category on their own ("Automatic"); you can always change a line afterwards.
 */
export function RuleEditor({
  categories,
  onSaved,
}: {
  categories: CategoryChoice[];
  onSaved: (rule: RuleView) => void;
}) {
  const [kind, setKind] = useState("payee_equals");
  const [value, setValue] = useState("");
  const [category, setCategory] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function save() {
    setBusy(true);
    setError(null);
    const result = await f05<RuleView>(
      "POST",
      "/categorisation/rules",
      { conditions: [{ kind, value }], category_id: category, ...(name ? { name } : {}) },
      "Couldn't save that rule. Check it and try again.",
    );
    setBusy(false);
    if (!result.ok) {
      setError(result.message);
      return;
    }
    setValue("");
    setName("");
    onSaved(result.data);
  }

  return (
    <form
      className="space-y-3 rounded-card border border-line-subtle bg-surface p-4"
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
    >
      <h2 className="text-lg font-semibold">New rule</h2>
      <p className="text-sm text-fg-secondary">
        Automatic: when a line matches, it gets this category by itself. You can change any line later.
      </p>
      {error ? (
        <Alert tone="danger" title="Rule not saved" live>
          {error}
        </Alert>
      ) : null}
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <label htmlFor="rule-kind" className="block text-sm font-medium">
            When
          </label>
          <select id="rule-kind" value={kind} onChange={(e) => setKind(e.target.value)} className={FIELD}>
            {KINDS.map((k) => (
              <option key={k} value={k}>
                {CONDITION_WORDS[k]}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <label htmlFor="rule-value" className="block text-sm font-medium">
            Text to match
          </label>
          <input id="rule-value" value={value} onChange={(e) => setValue(e.target.value)} className={FIELD} />
        </div>
        <div className="space-y-1">
          <label htmlFor="rule-category" className="block text-sm font-medium">
            Category
          </label>
          <select id="rule-category" value={category} onChange={(e) => setCategory(e.target.value)} className={FIELD}>
            <option value="">Choose a category</option>
            {categories.map((c) => (
              <option key={c.category_id} value={c.category_id}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-1">
          <label htmlFor="rule-name" className="block text-sm font-medium">
            Name (optional)
          </label>
          <input id="rule-name" value={name} onChange={(e) => setName(e.target.value)} className={FIELD} />
        </div>
      </div>
      <button type="submit" disabled={busy || !value || !category} aria-busy={busy || undefined} className={BUTTON_PRIMARY}>
        {busy ? "Saving…" : "Save rule"}
      </button>
    </form>
  );
}
