"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import { problemText } from "@/lib/categories";
import { parseAmountInput } from "@/lib/format/money";

/** Enter a bill yourself when there is no statement file (F19 US1.4). It is marked as entered by you. */
export function ManualBillForm({ accountId }: { accountId: string }) {
  const router = useRouter();
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());

  async function submit(form: HTMLFormElement) {
    const value = (name: string) => (form.elements.namedItem(name) as HTMLInputElement).value;
    const total = parseAmountInput(value("total"));
    const minimum = parseAmountInput(value("minimum"));
    if (!value("statement") || !value("due")) {
      setProblem("Enter the statement date and the due date printed on the bill.");
      return;
    }
    if (total === null || minimum === null) {
      setProblem("Enter the total due and the minimum due as shown on the bill, like 23460.00.");
      return;
    }
    setBusy(true);
    setProblem(null);
    const { error } = await api.POST(
      "/cards/{accountId}/statements" as never,
      {
        params: { path: { accountId }, header: { "Idempotency-Key": key.current } },
        headers: { "X-CSRFToken": csrfToken() },
        body: {
          statement_date: value("statement"),
          due_date: value("due"),
          total_due: { amount: total, currency: "INR" },
          minimum_due: { amount: minimum, currency: "INR" },
        },
      } as never,
    );
    setBusy(false);
    if (error) {
      setProblem(problemText(error, "Couldn't save the bill. Check your connection and try again."));
      return;
    }
    key.current = newIdempotencyKey();
    form.reset();
    router.refresh();
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void submit(event.currentTarget);
      }}
      className="max-w-reading space-y-3"
      noValidate
    >
      <h2 className="text-lg font-semibold">Enter a bill yourself</h2>
      <p className="text-sm text-fg-secondary">
        Use this when you don&apos;t have the statement file. It is marked as entered by you.
      </p>
      {problem ? (
        <Alert tone="danger" title="This bill wasn't saved" live>
          {problem}
        </Alert>
      ) : null}
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="space-y-1 text-sm">
          <span>Statement date</span>
          <input name="statement" type="date" className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>Due date</span>
          <input name="due" type="date" className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>Total due (₹)</span>
          <input name="total" inputMode="decimal" className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>Minimum due (₹)</span>
          <input name="minimum" inputMode="decimal" className={FIELD} />
        </label>
      </div>
      <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
        {busy ? "Saving the bill" : "Save the bill"}
      </button>
    </form>
  );
}
