"use client";

import { useState } from "react";

import { ApplyPreviewDialog } from "@/components/rules/ApplyPreviewDialog";
import { RuleEditor, type RuleView } from "@/components/rules/RuleEditor";
import { Alert } from "@/components/ui/Alert";
import { EmptyState } from "@/components/ui/EmptyState";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { ProtoTable } from "@/components/ui/Page";
import { type CategoryChoice, conditionText, f05 } from "@/lib/f05";

/** The prototype's Rules: when a description contains the words, set the category. Apply to earlier lines, or delete. */
export function RulesScreen({ initial, categories }: { initial: RuleView[]; categories: CategoryChoice[] }) {
  const [rules, setRules] = useState(initial);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const nameOf = (id: string | null) => categories.find((c) => c.category_id === id)?.name ?? "A split";

  async function remove(rule: RuleView) {
    const result = await f05("DELETE", `/categorisation/rules/${rule.id}`);
    if (result.ok) {
      setRules((rs) => rs.filter((r) => r.id !== rule.id));
      setNote(`Deleted “${rule.name}”. Lines it already categorised keep their category.`);
    } else setError(result.message);
  }

  return (
    <div className="space-y-4">
      {error ? (
        <Alert tone="danger" title="That didn't work" live>
          {error}
        </Alert>
      ) : null}
      <p role="status" className="text-sm text-fg-secondary">
        {note}
      </p>
      {rules.length === 0 ? (
        <EmptyState title="No rules of your own yet" body="The starter rules still work. Add a rule below, or accept one we suggest." />
      ) : (
        <ProtoTable
          caption="When a description contains the words, set the category"
          columns={[{ h: "Contains" }, { h: "Category" }, { h: "Used", num: true }, { h: "Action" }]}
          rows={rules.map((r) => [
            r.conditions.map(conditionText).join(" and "),
            nameOf(r.category_id),
            r.usage_count,
            <span key="a" className="flex flex-wrap items-center gap-2">
              {r.category_id ? (
                <ApplyPreviewDialog ruleId={r.id} ruleName={r.name} onDone={(n) => setNote(`Changed ${n} earlier lines.`)} />
              ) : null}
              <button type="button" className={BUTTON_SECONDARY} onClick={() => void remove(r)}>
                Delete<span className="sr-only"> {r.name}</span>
              </button>
            </span>,
          ])}
        />
      )}
      <div id="new-rule">
        <RuleEditor categories={categories} onSaved={(r) => setRules((rs) => [...rs, r])} />
      </div>
    </div>
  );
}
