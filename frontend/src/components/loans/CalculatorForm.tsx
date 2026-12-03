"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { csrfToken } from "@/lib/api/client";
import { loansPost } from "@/lib/loans";

interface Result {
  label: string;
  assumptions: string[];
  total?: { amount: string };
  options?: { kind: string; months_saved: number; new_emi: { amount: string } }[];
}

/** Part-payment and foreclosure what-ifs. Nothing is saved; results say how sure they are. */
export function CalculatorForm({ loanId }: { loanId: string }) {
  const [amount, setAmount] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  async function run(which: "part-payment" | "foreclosure") {
    setProblem(null);
    const body = which === "part-payment" ? { loan_id: loanId, amount } : { loan_id: loanId };
    const out = await loansPost<Result>(`/calculators/${which}`, body, fetch, csrfToken());
    setResult(out.data);
    setProblem(out.problem);
  }

  return (
    <div className="space-y-3">
      <label className="block">
        <span>Part-payment amount</span>
        <input
          className={FIELD}
          inputMode="decimal"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
        />
      </label>
      <div className="flex gap-2">
        <button type="button" className={BUTTON_PRIMARY} onClick={() => run("part-payment")}>
          Work out a part-payment
        </button>
        <button type="button" className={BUTTON_PRIMARY} onClick={() => run("foreclosure")}>
          Work out closing the loan
        </button>
      </div>
      {problem ? (
        <Alert tone="danger" title="Couldn't work that out" live>
          {problem}
        </Alert>
      ) : null}
      {result ? (
        <section aria-label="Result" className="space-y-1">
          <p className="font-medium">{result.label}</p>
          {result.total ? <p>Total to close: ₹{result.total.amount}</p> : null}
          {result.options?.map((o) => (
            <p key={o.kind}>
              {o.kind === "tenure" ? "Keep the EMI" : "Lower the EMI"}: EMI ₹{o.new_emi.amount},{" "}
              {o.months_saved} months saved
            </p>
          ))}
          <ul className="list-disc pl-5 text-sm">
            {result.assumptions.map((a) => (
              <li key={a}>{a}</li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
