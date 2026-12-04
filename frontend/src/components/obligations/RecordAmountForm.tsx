"use client";

import { useState } from "react";

import { FormProblem } from "@/components/obligations/Problem";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { useSend } from "@/lib/useSend";

/** Type in what the bill says, when nobody could read it for you. */
export function RecordAmountForm({ occurrenceId }: { occurrenceId: string }) {
  const { send, problem } = useSend();
  const [amount, setAmount] = useState("");
  const [due, setDue] = useState("");
  const [number, setNumber] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    await send("PUT", `/occurrences/${occurrenceId}/bill`, {
      amount_due: { amount, currency: "INR" },
      ...(due ? { due_date: due } : {}),
      ...(number ? { bill_number: number } : {}),
    });
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="max-w-sm space-y-2">
      <h2 className="text-xl font-semibold">Record the bill</h2>
      <FormProblem text={problem} />
      <label htmlFor="bill-amount" className="block text-sm font-medium">
        Amount due
      </label>
      <input
        id="bill-amount"
        inputMode="decimal"
        className={FIELD}
        value={amount}
        onChange={(e) => setAmount(e.target.value)}
        required
      />
      <label htmlFor="bill-due" className="block text-sm font-medium">
        Due date
      </label>
      <input
        id="bill-due"
        type="date"
        className={FIELD}
        value={due}
        onChange={(e) => setDue(e.target.value)}
      />
      <label htmlFor="bill-number" className="block text-sm font-medium">
        Bill number
      </label>
      <input id="bill-number" className={FIELD} value={number} onChange={(e) => setNumber(e.target.value)} />
      <button type="submit" className={BUTTON_PRIMARY}>
        Save the amount
      </button>
    </form>
  );
}
