"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Money } from "@/components/Money";
import { AllCaughtUp } from "@/components/triage/AllCaughtUp";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from "@/components/ui/field";
import { useOptionalToast } from "@/components/ui/Toast";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { problemText } from "@/lib/categories";
import { displayDate } from "@/lib/dates";
import { reasonText } from "@/lib/transfers";

type Proposal = components["schemas"]["TransferProposal"];

/** The prototype's "To confirm" transfers: one card per likely move between your own accounts. */
export function TransferCards({ proposals, canEdit }: { proposals: Proposal[]; canEdit: boolean }) {
  const router = useRouter();
  const toaster = useOptionalToast();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function decide(id: string, yes: boolean) {
    setBusy(true);
    setProblem(null);
    const { error } = yes
      ? await api.POST("/transfer-proposals/{proposalId}/confirm", {
          params: { path: { proposalId: id }, header: { "Idempotency-Key": newIdempotencyKey() } },
          headers: { "X-CSRFToken": csrfToken() },
          body: {},
        })
      : await api.POST("/transfer-proposals/{proposalId}/dismiss", {
          params: { path: { proposalId: id } },
          headers: { "X-CSRFToken": csrfToken() },
        });
    setBusy(false);
    if (error) {
      setProblem(problemText(error, "Couldn't save this. Check your connection and try again."));
      return;
    }
    toaster?.toast(yes ? "Marked as one transfer." : "Kept as two separate lines.");
    router.refresh();
  }

  if (proposals.length === 0) return <AllCaughtUp>No transfers waiting.</AllCaughtUp>;
  return (
    <div className="space-y-3">
      {problem ? (
        <Alert tone="danger" title="Nothing was changed" live>
          {problem}
        </Alert>
      ) : null}
      {proposals.map((p) => (
        <section
          key={p.id}
          aria-label={`Transfer from ${p.outflow.account.nickname} to ${p.inflow.account.nickname}`}
          className="space-y-2 rounded-card border border-line-subtle bg-surface p-4"
        >
          <h2 className="text-base font-semibold">
            <Money value={p.outflow.amount} /> on {displayDate(p.outflow.entry_date)}
          </h2>
          <p>
            {p.outflow.account.nickname} to {p.inflow.account.nickname}. {p.reasons.map(reasonText).join(". ")}. These
            look like one move between your own accounts.
          </p>
          {canEdit ? (
            <div className="flex flex-wrap gap-2">
              <button type="button" className={BUTTON_PRIMARY} disabled={busy} onClick={() => void decide(p.id, true)}>
                Yes, it&apos;s a transfer
              </button>
              <button type="button" className={BUTTON_SECONDARY} disabled={busy} onClick={() => void decide(p.id, false)}>
                No, keep separate
              </button>
            </div>
          ) : null}
        </section>
      ))}
    </div>
  );
}
