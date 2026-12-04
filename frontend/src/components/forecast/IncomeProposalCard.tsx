"use client";

import { Money } from "@/components/Money";
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from "@/components/ui/field";
import { type Proposal } from "@/lib/forecast";
import { useSend } from "@/lib/useSend";

/** A regular credit the ledger noticed. Nothing counts as expected income until it is confirmed. */
export function IncomeProposalCard({ proposal, accountName }: { proposal: Proposal; accountName?: string }) {
  const { send, problem } = useSend();
  const base = `/forecast/income-proposals/${proposal.id}`;
  return (
    <article className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
      <h3 className="font-medium">
        {proposal.kind === "salary" ? "Looks like a salary" : "Looks like regular income"}
        {accountName ? ` into ${accountName}` : ""}
      </h3>
      <p className="text-sm">
        About <Money value={proposal.proposed_amount} /> (usually <Money value={proposal.range_low} /> to{" "}
        <Money value={proposal.range_high} />) around day {proposal.day_of_month} of the month.
      </p>
      <div className="flex gap-3">
        <button type="button" className={BUTTON_PRIMARY} onClick={() => send("POST", `${base}/confirm`, {})}>
          Count it as expected income
        </button>
        <button
          type="button"
          className={BUTTON_SECONDARY}
          onClick={() => send("POST", `${base}/dismiss`, {})}
        >
          Not income
        </button>
      </div>
      {problem ? (
        <p role="alert" className="text-sm text-danger-fg">
          {problem}
        </p>
      ) : null}
    </article>
  );
}
