"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import { problemText } from "@/lib/categories";
import { parseAmountInput } from "@/lib/format/money";

import type { AccountOption } from "@/components/ledger/RecordForm";

function Field({ id, label, children }: { id: string; label: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-sm font-medium">
        {label}
      </label>
      {children}
    </div>
  );
}

/** The prototype's Journal entry: one debit and one credit that must be equal, with the reason for the adjustment. */
export function JournalScreen({ accounts, today }: { accounts: AccountOption[]; today: string }) {
  const router = useRouter();
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());

  async function submit(form: HTMLFormElement) {
    const d = new FormData(form);
    const get = (n: string) => String(d.get(n) ?? "").trim();
    const debit = parseAmountInput(get("debit"));
    const credit = parseAmountInput(get("credit"));
    if (!get("description")) return setProblem("Add a description so you can find this entry later.");
    if (!get("debit_account") || !get("credit_account")) return setProblem("Choose a debit account and a credit account.");
    if (!debit || !credit || Number(debit) !== Number(credit) || Number(debit) <= 0)
      return setProblem("Debit and credit must be equal and above zero.");
    setBusy(true);
    setProblem(null);
    const { data: entry, error } = await api.POST("/entries", {
      params: { header: { "Idempotency-Key": key.current } },
      headers: { "X-CSRFToken": csrfToken() },
      body: {
        kind: get("reason") ? "adjustment" : "journal",
        date: get("date"),
        description: get("description"),
        reason: get("reason"),
        post: true,
        lines: [
          { account_id: get("debit_account"), side: "D" as const, amount: { amount: debit, currency: "INR" } },
          { account_id: get("credit_account"), side: "C" as const, amount: { amount: credit, currency: "INR" } },
        ],
      },
    });
    setBusy(false);
    if (error || !entry) return setProblem(problemText(error, "Couldn't record this. Check your connection and try again."));
    key.current = newIdempotencyKey();
    router.push(`/entries/${entry.id}`);
  }

  const options = (
    <>
      <option value="">Choose an account</option>
      {accounts.map((a) => (
        <option key={a.id} value={a.id}>
          {a.name}
        </option>
      ))}
    </>
  );
  return (
    <form
      noValidate
      className="max-w-content space-y-4 rounded-card border border-line-subtle bg-surface p-4"
      onSubmit={(e) => {
        e.preventDefault();
        void submit(e.currentTarget);
      }}
    >
      {problem ? (
        <Alert tone="danger" title="Not recorded" live>
          {problem}
        </Alert>
      ) : null}
      <Field id="j-date" label="Date">
        <input id="j-date" name="date" type="date" defaultValue={today} max={today} className={FIELD} />
      </Field>
      <Field id="j-desc" label="Description">
        <input id="j-desc" name="description" maxLength={500} className={FIELD} />
      </Field>
      <Field id="j-reason" label="Why are you adjusting?">
        <input id="j-reason" name="reason" maxLength={1000} className={FIELD} />
      </Field>
      <Field id="j-da" label="Debit account">
        <select id="j-da" name="debit_account" className={FIELD} defaultValue="">
          {options}
        </select>
      </Field>
      <Field id="j-d" label="Debit (₹)">
        <input id="j-d" name="debit" inputMode="decimal" autoComplete="off" className={`${FIELD} tabular`} />
      </Field>
      <Field id="j-ca" label="Credit account">
        <select id="j-ca" name="credit_account" className={FIELD} defaultValue="">
          {options}
        </select>
      </Field>
      <Field id="j-c" label="Credit (₹)">
        <input id="j-c" name="credit" inputMode="decimal" autoComplete="off" className={`${FIELD} tabular`} />
      </Field>
      <button type="submit" disabled={busy} aria-busy={busy || undefined} className={BUTTON_PRIMARY}>
        {busy ? "Recording…" : "Record entry"}
      </button>
    </form>
  );
}
