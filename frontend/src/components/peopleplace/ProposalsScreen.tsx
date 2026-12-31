"use client";

import { useState } from "react";

import { ApplyPreviewDialog } from "@/components/rules/ApplyPreviewDialog";
import type { ProposalView } from "@/components/rules/LearnRulePrompt";
import { Alert } from "@/components/ui/Alert";
import { EmptyState } from "@/components/ui/EmptyState";
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from "@/components/ui/field";
import { ProtoTable } from "@/components/ui/Page";
import { type CategoryChoice, conditionText, f05 } from "@/lib/f05";

/** The prototype's Suggested rules: When text contains, Set category, Action (Accept). Nothing happens until you accept. */
export function ProposalsScreen({ initial, categories }: { initial: ProposalView[]; categories: CategoryChoice[] }) {
  const [items, setItems] = useState(initial);
  const [accepted, setAccepted] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const nameOf = (id: string) => categories.find((c) => c.category_id === id)?.name ?? "this category";

  async function accept(p: ProposalView) {
    setBusy(p.id);
    setError(null);
    const r = await f05<{ id: string }>("POST", `/categorisation/rule-proposals/${p.id}/accept`, {});
    setBusy(null);
    if (r.ok) setAccepted((a) => ({ ...a, [p.id]: r.data.id }));
    else setError(r.message);
  }
  async function dismiss(p: ProposalView) {
    setBusy(p.id);
    const r = await f05("POST", `/categorisation/rule-proposals/${p.id}/dismiss`, {});
    setBusy(null);
    if (r.ok) setItems((all) => all.filter((x) => x.id !== p.id));
    else setError(r.message);
  }

  if (items.length === 0)
    return <EmptyState title="No suggested rules" body="When you change the same payee's category more than once, a rule is suggested here." />;
  return (
    <div className="space-y-3">
      {error ? (
        <Alert tone="danger" title="That didn't work" live>
          {error}
        </Alert>
      ) : null}
      <ProtoTable
        caption="Rules suggested from how you categorised before"
        columns={[{ h: "When text contains" }, { h: "Set category" }, { h: "Why" }, { h: "Action" }]}
        rows={items.map((p) => [
          p.conditions.map(conditionText).join(" and "),
          nameOf(p.category_id),
          p.conflict_flag
            ? "Another rule gives a different category for some of these lines."
            : p.source === "assistant"
              ? "Suggested by your assistant."
              : "You changed this more than once.",
          accepted[p.id] ? (
            <span key="a" className="flex flex-wrap items-center gap-2">
              <span>Rule saved.</span>
              <ApplyPreviewDialog ruleId={accepted[p.id]} ruleName={p.name} onDone={() => setItems((all) => all.filter((x) => x.id !== p.id))} />
              <button type="button" className={BUTTON_SECONDARY} onClick={() => setItems((all) => all.filter((x) => x.id !== p.id))}>
                Done
              </button>
            </span>
          ) : (
            <span key="a" className="flex flex-wrap gap-2">
              <button type="button" disabled={busy === p.id} className={BUTTON_PRIMARY} onClick={() => void accept(p)}>
                Accept<span className="sr-only"> {p.name}</span>
              </button>
              <button type="button" disabled={busy === p.id} className={BUTTON_SECONDARY} onClick={() => void dismiss(p)}>
                Not now<span className="sr-only"> {p.name}</span>
              </button>
            </span>
          ),
        ])}
      />
    </div>
  );
}
