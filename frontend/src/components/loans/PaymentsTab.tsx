"use client";

import { useState } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { csrfToken } from "@/lib/api/client";
import { type RepaymentView, loansPost } from "@/lib/loans";

/** Payments on a loan with their split, and a form to record one. Principal is never spending. */
export function PaymentsTab({
  loanId,
  initial,
  accountId,
}: {
  loanId: string;
  initial: RepaymentView[];
  accountId: string;
}) {
  const [rows, setRows] = useState(initial);
  const [paidOn, setPaidOn] = useState("");
  const [amount, setAmount] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  async function record() {
    setProblem(null);
    const out = await loansPost<RepaymentView>(
      `/loans/${loanId}/repayments`,
      { paid_on: paidOn, amount, from_financial_account_id: accountId },
      fetch,
      csrfToken(),
    );
    if (out.data) setRows([...rows, out.data]);
    setProblem(out.problem);
  }

  return (
    <div className="space-y-4">
      {rows.length === 0 ? (
        <p className="text-fg-secondary">No payments recorded yet.</p>
      ) : (
        <ul className="space-y-1">
          {rows.map((r) => (
            <li key={r.id}>
              {r.paid_on}: principal <Money value={r.principal} />, interest <Money value={r.interest} />
              {" · "}
              {r.split_status}
            </li>
          ))}
        </ul>
      )}
      <label className="block">
        <span>Payment date</span>
        <input
          className={FIELD}
          placeholder="2026-12-05"
          value={paidOn}
          onChange={(e) => setPaidOn(e.target.value)}
        />
      </label>
      <label className="block">
        <span>Amount paid</span>
        <input
          className={FIELD}
          inputMode="decimal"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
        />
      </label>
      <button type="button" className={BUTTON_PRIMARY} onClick={record}>
        Record payment
      </button>
      {problem ? (
        <Alert tone="danger" title="Couldn't record the payment" live>
          {problem}
        </Alert>
      ) : null}
    </div>
  );
}
