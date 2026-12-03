"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { type CategoryChoice, conditionText, f05 } from "@/lib/f05";
import { ApplyPreviewDialog } from "./ApplyPreviewDialog";
import { RuleEditor, type RuleView } from "./RuleEditor";
import { RuleOrder } from "./RuleOrder";

/** Your rules: switch on or off, delete, apply to earlier lines, order, and add a new one. */
export function RulesManager({ initial, categories }: { initial: RuleView[]; categories: CategoryChoice[] }) {
  const [rules, setRules] = useState(initial);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const nameOf = (id: string | null) => categories.find((c) => c.category_id === id)?.name ?? "a split";

  async function toggle(rule: RuleView) {
    const result = await f05<RuleView>("PATCH", `/categorisation/rules/${rule.id}`, { enabled: !rule.enabled });
    if (result.ok) setRules((rs) => rs.map((r) => (r.id === rule.id ? result.data : r)));
    else setError(result.message);
  }

  async function remove(rule: RuleView) {
    const result = await f05("DELETE", `/categorisation/rules/${rule.id}`);
    if (result.ok) {
      setRules((rs) => rs.filter((r) => r.id !== rule.id));
      setNote(`Deleted “${rule.name}”. Lines it already categorised keep their category.`);
    } else setError(result.message);
  }

  return (
    <div className="space-y-6">
      {error ? (
        <Alert tone="danger" title="That didn't work" live>
          {error}
        </Alert>
      ) : null}
      <p role="status" className="text-sm text-fg-secondary">
        {note}
      </p>
      {rules.length === 0 ? (
        <div className="rounded-card border border-line-subtle bg-surface p-6">
          <h2 className="text-xl font-semibold">No rules of your own yet</h2>
          <p className="text-fg-secondary">The starter rules still work. Add a rule below, or correct a line and accept the one we suggest.</p>
        </div>
      ) : (
        <ul className="divide-y divide-line-subtle rounded-card border border-line-subtle bg-surface">
          {rules.map((r) => (
            <li key={r.id} className="space-y-2 px-4 py-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">{r.name}</span>
                <span className="text-sm text-fg-secondary">
                  {r.conditions.map(conditionText).join(" and ")} → {nameOf(r.category_id)}
                </span>
                <span className="text-xs text-fg-muted">Used {r.usage_count} times</span>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={() => void toggle(r)} className={BUTTON_SECONDARY}>
                  {r.enabled ? "Turn off" : "Turn on"}
                </button>
                <button type="button" onClick={() => void remove(r)} className={BUTTON_SECONDARY}>
                  Delete
                </button>
              </div>
              {r.category_id ? (
                <ApplyPreviewDialog ruleId={r.id} ruleName={r.name} onDone={(n) => setNote(`Changed ${n} earlier lines.`)} />
              ) : null}
            </li>
          ))}
        </ul>
      )}
      {rules.length > 1 ? (
        <section className="space-y-2">
          <h2 className="text-lg font-semibold">Order</h2>
          <RuleOrder key={rules.map((r) => r.id).join()} rules={rules} />
        </section>
      ) : null}
      <RuleEditor categories={categories} onSaved={(r) => setRules((rs) => [...rs, r])} />
    </div>
  );
}
