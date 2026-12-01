"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { CategoryOption } from "@/lib/categories";
import { problemText } from "@/lib/categories";
import { parseAmountInput } from "@/lib/format/money";

import type { AccountOption } from "./RecordForm";

/** What the form needs to know about the entry being corrected. */
export interface CorrectableEntry {
  id: string;
  kind: string;
  date: string;
  description: string;
  amount: string;
  accountId: string;
  categoryId: string;
}

type Mode = "replace" | "reverse";

/**
 * Correct a posted entry (FR-007, US2). Nothing is edited: the entry is reversed and, when the
 * person gives the right values, a replacement is recorded. A reason is always required.
 */
export function CorrectionForm({
  entry,
  accounts,
  categories,
  today,
}: {
  entry: CorrectableEntry;
  accounts: AccountOption[];
  categories: CategoryOption[];
  today: string;
}) {
  const router = useRouter();
  const canReplace = entry.kind === "expense" || entry.kind === "income";
  const [mode, setMode] = useState<Mode>(canReplace ? "replace" : "reverse");
  const [amountText, setAmountText] = useState(entry.amount);
  const [amountError, setAmountError] = useState<string | null>(null);
  const [reasonError, setReasonError] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());

  const money = accounts.filter((a) => a.type === "asset" || a.type === "liability");
  const options = categories.filter((c) => c.kind === entry.kind && c.active);
  const expense = entry.kind === "expense";

  async function submit(form: HTMLFormElement) {
    const data = new FormData(form);
    const reason = String(data.get("reason")).trim();
    setReasonError(reason ? null : "Say why you are correcting this entry.");
    let amount: string | null = null;
    if (mode === "replace") {
      amount = parseAmountInput(amountText);
      if (!amount || amount === "0.00") amount = null;
      setAmountError(amount ? null : "Enter an amount above ₹0.00, like 450 or 1,23,450.50.");
    }
    if (!reason || (mode === "replace" && !amount)) return;
    const account = String(data.get("account") ?? "");
    const category = String(data.get("category") ?? "");
    const replacement =
      mode === "replace"
        ? {
            kind: entry.kind as "expense" | "income",
            date: String(data.get("date")),
            description: String(data.get("description")),
            amount: { amount: amount as string, currency: "INR" },
            ...(expense ? { from_account_id: account } : { to_account_id: account }),
            ...(category ? { category_id: category } : {}),
            post: true,
          }
        : undefined;
    setBusy(true);
    setProblem(null);
    const { data: result, error } = await api.POST("/entries/{entryId}/corrections", {
      params: { path: { entryId: entry.id }, header: { "Idempotency-Key": key.current } },
      headers: { "X-CSRFToken": csrfToken() },
      body: { reason, ...(replacement ? { replacement } : {}) },
    });
    setBusy(false);
    if (error || !result) {
      setProblem(problemText(error, "Couldn't correct this. Check your connection and try again."));
      return;
    }
    key.current = newIdempotencyKey();
    router.push(`/entries/${entry.id}`);
    router.refresh();
  }

  return (
    <form
      className="max-w-reading space-y-5"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        void submit(event.currentTarget);
      }}
    >
      {problem ? (
        <Alert tone="danger" title="Nothing was changed" live>
          {problem}
        </Alert>
      ) : null}

      <fieldset className="space-y-2">
        <legend className="mb-2 text-sm font-medium">What should happen</legend>
        {canReplace ? (
          <label className="flex items-start gap-2">
            <input
              type="radio"
              name="mode"
              value="replace"
              checked={mode === "replace"}
              onChange={() => setMode("replace")}
              className="mt-1"
            />
            <span>
              Replace it with the right values
              <span className="block text-sm text-fg-secondary">
                The old entry is reversed and a corrected one is recorded.
              </span>
            </span>
          </label>
        ) : (
          <p className="text-sm text-fg-secondary">
            This entry can only be reversed here. Record the right entry again afterwards.
          </p>
        )}
        <label className="flex items-start gap-2">
          <input
            type="radio"
            name="mode"
            value="reverse"
            checked={mode === "reverse"}
            onChange={() => setMode("reverse")}
            className="mt-1"
          />
          <span>
            Remove it: it shouldn&apos;t have been recorded
            <span className="block text-sm text-fg-secondary">
              The entry is reversed. Both stay in the history.
            </span>
          </span>
        </label>
      </fieldset>

      {mode === "replace" ? (
        <div className="space-y-5 rounded-card border border-line-subtle bg-surface p-4">
          <div className="space-y-1">
            <label htmlFor="amount" className="block text-sm font-medium">
              Right amount
            </label>
            <div className="flex">
              <span className="flex items-center rounded-l-control border border-r-0 border-line-input bg-surface-sunken px-3 text-fg-secondary">
                ₹
              </span>
              <input
                id="amount"
                inputMode="decimal"
                autoComplete="off"
                value={amountText}
                onChange={(e) => {
                  setAmountText(e.target.value);
                  if (amountError) setAmountError(null);
                }}
                aria-invalid={amountError ? true : undefined}
                aria-describedby={amountError ? "amount-error" : undefined}
                className={`${FIELD} tabular rounded-l-none text-right ${amountError ? "border-danger-icon" : ""}`}
              />
            </div>
            {amountError ? (
              <p id="amount-error" className="text-sm text-danger-fg">
                {amountError}
              </p>
            ) : null}
          </div>
          <div className="space-y-1">
            <label htmlFor="account" className="block text-sm font-medium">
              {expense ? "Paid from" : "Received into"}
            </label>
            <select id="account" name="account" defaultValue={entry.accountId} className={FIELD}>
              {money.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label htmlFor="category" className="block text-sm font-medium">
              Category <span className="font-normal text-fg-muted">(optional)</span>
            </label>
            <select id="category" name="category" defaultValue={entry.categoryId} className={FIELD}>
              <option value="">Uncategorised: decide later</option>
              {options.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label htmlFor="date" className="block text-sm font-medium">
              Date
            </label>
            <input
              id="date"
              name="date"
              type="date"
              defaultValue={entry.date}
              max={today}
              className={FIELD}
            />
          </div>
          <div className="space-y-1">
            <label htmlFor="description" className="block text-sm font-medium">
              Note <span className="font-normal text-fg-muted">(optional)</span>
            </label>
            <input
              id="description"
              name="description"
              maxLength={500}
              defaultValue={entry.description}
              className={FIELD}
            />
          </div>
        </div>
      ) : null}

      <div className="space-y-1">
        <label htmlFor="reason" className="block text-sm font-medium">
          Why are you correcting it?
        </label>
        <textarea
          id="reason"
          name="reason"
          rows={3}
          maxLength={1000}
          aria-invalid={reasonError ? true : undefined}
          aria-describedby={reasonError ? "reason-error" : "reason-hint"}
          className={`${FIELD} py-2 ${reasonError ? "border-danger-icon" : ""}`}
        />
        {reasonError ? (
          <p id="reason-error" className="text-sm text-danger-fg">
            {reasonError}
          </p>
        ) : (
          <p id="reason-hint" className="text-sm text-fg-muted">
            Kept in the entry&apos;s history, for example &quot;Typed 450 instead of 540&quot;.
          </p>
        )}
      </div>

      <div className="flex flex-wrap gap-3">
        <button type="submit" disabled={busy} aria-busy={busy || undefined} className={BUTTON_PRIMARY}>
          {busy ? "Correcting…" : mode === "replace" ? "Correct this entry" : "Reverse this entry"}
        </button>
        <button type="button" disabled={busy} onClick={() => router.back()} className={BUTTON_SECONDARY}>
          Cancel
        </button>
      </div>
    </form>
  );
}
