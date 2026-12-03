"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { csrfToken } from "@/lib/api/client";
import { loansPost } from "@/lib/loans";

/** Link a new loan to the one it replaced. One posting: only the fees count as spending. */
export function RefinanceDialog({ loanId }: { loanId: string }) {
  const [name, setName] = useState("");
  const [on, setOn] = useState("");
  const [rate, setRate] = useState("");
  const [done, setDone] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  async function submit() {
    setProblem(null);
    const out = await loansPost<{ new_loan_id: string }>(
      `/loans/${loanId}/refinance`,
      { on, new_loan: { kind: "personal", nickname: name, lender_name: name, terms: { fixed_rate: rate } } },
      fetch,
      csrfToken(),
    );
    setProblem(out.problem);
    if (out.data) setDone(out.data.new_loan_id);
  }

  return (
    <div className="space-y-3">
      <label className="block">
        <span>Name of the new loan</span>
        <input className={FIELD} value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <label className="block">
        <span>Date it started</span>
        <input
          className={FIELD}
          placeholder="2026-12-01"
          value={on}
          onChange={(e) => setOn(e.target.value)}
        />
      </label>
      <label className="block">
        <span>Rate (% a year)</span>
        <input className={FIELD} inputMode="decimal" value={rate} onChange={(e) => setRate(e.target.value)} />
      </label>
      <button type="button" className={BUTTON_PRIMARY} onClick={submit}>
        Link the new loan
      </button>
      {done ? <Alert tone="success" title="The new loan is linked to this one." live /> : null}
      {problem ? (
        <Alert tone="danger" title="Couldn't link the loans" live>
          {problem}
        </Alert>
      ) : null}
    </div>
  );
}
