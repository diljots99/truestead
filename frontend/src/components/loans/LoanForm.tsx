"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { csrfToken } from "@/lib/api/client";
import { KIND_LABEL, loansPost } from "@/lib/loans";

/** Add a loan in three steps. An outstanding amount you leave blank stays Unknown, never zero. */
export function LoanForm({ ownerPersonId }: { ownerPersonId: string }) {
  const [step, setStep] = useState(1);
  const [kind, setKind] = useState("personal");
  const [nickname, setNickname] = useState("");
  const [lender, setLender] = useState("");
  const [rate, setRate] = useState("");
  const [emi, setEmi] = useState("");
  const [outstanding, setOutstanding] = useState("");
  const [asOf, setAsOf] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [createdId, setCreatedId] = useState<string | null>(null);

  function next() {
    if (step === 1 && !nickname.trim()) {
      setProblem("Give the loan a name, like “Home loan”.");
      return;
    }
    setProblem(null);
    setStep(step + 1);
  }

  async function save() {
    setProblem(null);
    const out = await loansPost<{ id: string }>(
      "/loans",
      {
        kind,
        nickname,
        open_date: asOf,
        holders: [{ person_id: ownerPersonId, legal_pct: "100" }],
        lender_name: lender,
        terms: rate ? { fixed_rate: rate, emi_amount: emi || null } : undefined,
        opening_outstanding: outstanding || null,
        opening_date: asOf,
      },
      fetch,
      csrfToken(),
    );
    setProblem(out.problem);
    if (out.data) setCreatedId(out.data.id);
  }

  if (createdId) {
    return <Alert tone="success" title="Loan added." live />;
  }
  return (
    <div className="space-y-4">
      <p className="text-fg-secondary">Step {step} of 3</p>
      {step === 1 ? (
        <>
          <label className="block">
            <span>What kind of loan</span>
            <select className={FIELD} value={kind} onChange={(e) => setKind(e.target.value)}>
              {Object.entries(KIND_LABEL).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span>Name</span>
            <input className={FIELD} value={nickname} onChange={(e) => setNickname(e.target.value)} />
          </label>
          <label className="block">
            <span>Lender</span>
            <input className={FIELD} value={lender} onChange={(e) => setLender(e.target.value)} />
          </label>
        </>
      ) : null}
      {step === 2 ? (
        <>
          <label className="block">
            <span>Rate (% a year)</span>
            <input
              className={FIELD}
              inputMode="decimal"
              value={rate}
              onChange={(e) => setRate(e.target.value)}
            />
          </label>
          <label className="block">
            <span>EMI</span>
            <input
              className={FIELD}
              inputMode="decimal"
              value={emi}
              onChange={(e) => setEmi(e.target.value)}
            />
          </label>
        </>
      ) : null}
      {step === 3 ? (
        <>
          <label className="block">
            <span>Outstanding amount (leave blank if you don&apos;t know)</span>
            <input
              className={FIELD}
              inputMode="decimal"
              value={outstanding}
              onChange={(e) => setOutstanding(e.target.value)}
            />
          </label>
          <label className="block">
            <span>As of date</span>
            <input
              className={FIELD}
              placeholder="2026-12-01"
              value={asOf}
              onChange={(e) => setAsOf(e.target.value)}
            />
          </label>
        </>
      ) : null}
      {step < 3 ? (
        <button type="button" className={BUTTON_PRIMARY} onClick={next}>
          Next
        </button>
      ) : (
        <button type="button" className={BUTTON_PRIMARY} onClick={save}>
          Add the loan
        </button>
      )}
      {problem ? (
        <Alert tone="danger" title="Check this" live>
          {problem}
        </Alert>
      ) : null}
    </div>
  );
}
