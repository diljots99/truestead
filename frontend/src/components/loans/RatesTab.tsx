"use client";

import { useState } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { csrfToken } from "@/lib/api/client";
import { type TermView, loansPost } from "@/lib/loans";

/** Rate and EMI history, and a form to record a change. Past EMIs keep their facts. */
export function RatesTab({ loanId, initial }: { loanId: string; initial: TermView[] }) {
  const [terms, setTerms] = useState(initial);
  const [from, setFrom] = useState("");
  const [rate, setRate] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  async function record() {
    setProblem(null);
    const out = await loansPost<{ id: string }>(
      `/loans/${loanId}/terms`,
      { effective_from: from, fixed_rate: rate, change_kind: "other" },
      fetch,
      csrfToken(),
    );
    if (out.data) {
      setTerms([
        ...terms,
        {
          id: out.data.id,
          effective_from: from,
          rate_kind: "fixed",
          effective_rate: rate,
          emi_amount: null,
          tenure_months_remaining: null,
          change_kind: "other",
          superseded: false,
        },
      ]);
    }
    setProblem(out.problem);
  }

  return (
    <div className="space-y-4">
      <ul className="space-y-1">
        {terms
          .filter((t) => !t.superseded)
          .map((t) => (
            <li key={t.id}>
              From {t.effective_from}: {t.effective_rate ? `${t.effective_rate}%` : "rate unknown"}
              {t.emi_amount ? (
                <>
                  , EMI <Money value={t.emi_amount} />
                </>
              ) : null}
            </li>
          ))}
      </ul>
      <label className="block">
        <span>Effective from</span>
        <input
          className={FIELD}
          placeholder="2026-12-01"
          value={from}
          onChange={(e) => setFrom(e.target.value)}
        />
      </label>
      <label className="block">
        <span>New rate (% a year)</span>
        <input className={FIELD} inputMode="decimal" value={rate} onChange={(e) => setRate(e.target.value)} />
      </label>
      <button type="button" className={BUTTON_PRIMARY} onClick={record}>
        Record rate change
      </button>
      {problem ? (
        <Alert tone="danger" title="Couldn't record the change" live>
          {problem}
        </Alert>
      ) : null}
    </div>
  );
}
