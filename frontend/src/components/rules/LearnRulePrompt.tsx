"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from "@/components/ui/field";
import { type Condition, conditionText, f05 } from "@/lib/f05";
import { ApplyPreviewDialog } from "./ApplyPreviewDialog";

export interface ProposalView {
  id: string;
  name: string;
  source: string;
  conditions: Condition[];
  category_id: string;
  conflict_flag: boolean;
}

/**
 * "Always use this for this payee": a proposed rule you can accept or dismiss. Nothing happens
 * until you accept, and accepting offers to apply the rule to earlier lines too (FR-017, Q9).
 */
export function LearnRulePrompt({
  proposal,
  categoryName,
  onResolved,
}: {
  proposal: ProposalView;
  categoryName: string;
  onResolved: () => void;
}) {
  const [accepted, setAccepted] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function accept() {
    setBusy(true);
    setError(null);
    const result = await f05<{ id: string }>("POST", `/categorisation/rule-proposals/${proposal.id}/accept`, {});
    setBusy(false);
    if (result.ok) setAccepted(result.data.id);
    else setError(result.message);
  }

  async function dismiss() {
    setBusy(true);
    const result = await f05("POST", `/categorisation/rule-proposals/${proposal.id}/dismiss`, {});
    setBusy(false);
    if (result.ok) onResolved();
    else setError(result.message);
  }

  if (accepted) {
    return (
      <div className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
        <p className="font-medium">Rule saved: {proposal.name}</p>
        <ApplyPreviewDialog ruleId={accepted} ruleName={proposal.name} onDone={() => onResolved()} />
        <button type="button" onClick={onResolved} className={BUTTON_SECONDARY}>
          Done
        </button>
      </div>
    );
  }
  return (
    <div className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
      <p className="font-medium">
        Always use {categoryName} for {proposal.name}?
      </p>
      <p className="text-sm text-fg-secondary">
        {proposal.source === "assistant" ? "Suggested by your assistant. " : "You changed this more than once. "}
        {proposal.conditions.map(conditionText).join(" and ")}.
      </p>
      {proposal.conflict_flag ? (
        <p className="text-sm text-fg-secondary">Another rule gives a different category for some of these lines.</p>
      ) : null}
      {error ? (
        <Alert tone="danger" title="That didn't work" live>
          {error}
        </Alert>
      ) : null}
      <div className="flex gap-2">
        <button type="button" disabled={busy} onClick={() => void accept()} className={BUTTON_PRIMARY}>
          Always use this
        </button>
        <button type="button" disabled={busy} onClick={() => void dismiss()} className={BUTTON_SECONDARY}>
          Not now
        </button>
      </div>
    </div>
  );
}
