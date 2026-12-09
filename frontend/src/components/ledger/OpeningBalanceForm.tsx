"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import { problemText } from "@/lib/categories";
import { parseAmountInput } from "@/lib/format/money";

/**
 * Set the balance an account already has when tracking starts (F01 US5). For a card or loan the
 * amount is what is owed, so the wording changes with the account type.
 */
export function OpeningBalanceForm({
  accountId,
  accountType,
  today,
  financial = false,
}: {
  accountId: string;
  accountType: string;
  today: string;
  /** True when `accountId` is a financial account (F02) rather than a ledger account. */
  financial?: boolean;
}) {
  const router = useRouter();
  const owed = accountType === "liability";
  const [amountText, setAmountText] = useState("");
  const [amountError, setAmountError] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());

  async function submit(form: HTMLFormElement) {
    const parsed = parseAmountInput(amountText);
    if (!parsed || parsed === "0.00") {
      setAmountError("Enter an amount above ₹0.00, like 25,000. Leave this out if the balance is nil.");
      return;
    }
    setAmountError(null);
    setBusy(true);
    setProblem(null);
    const day = String(new FormData(form).get("as_of"));
    const params = { path: { accountId }, header: { "Idempotency-Key": key.current } };
    const { data, error } = financial
      ? await api.POST("/financial-accounts/{accountId}/opening-balance", {
          params,
          headers: { "X-CSRFToken": csrfToken() },
          body: { date: day, amount: { amount: parsed, currency: "INR" } },
        })
      : await api.POST("/ledger-accounts/{accountId}/opening-balance", {
          params,
          headers: { "X-CSRFToken": csrfToken() },
          body: { as_of: day, amount: { amount: parsed, currency: "INR" } },
        });
    setBusy(false);
    if (error || !data) {
      setProblem(
        problemText(error, "Couldn't set the opening balance. Check your connection and try again."),
      );
      return;
    }
    key.current = newIdempotencyKey();
    router.refresh();
  }

  return (
    <form
      className="max-w-reading space-y-4"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        void submit(event.currentTarget);
      }}
    >
      {problem ? (
        <Alert tone="danger" title="Not set" live>
          {problem}
        </Alert>
      ) : null}
      <div className="space-y-1">
        <label htmlFor="opening-amount" className="block text-sm font-medium">
          {owed ? "Amount owed at the start" : "Balance at the start"}
        </label>
        <div className="flex">
          <span className="flex items-center rounded-l-control border border-r-0 border-line-input bg-surface-sunken px-3 text-fg-secondary">
            ₹
          </span>
          <input
            id="opening-amount"
            inputMode="decimal"
            autoComplete="off"
            placeholder="0.00"
            value={amountText}
            onChange={(e) => {
              setAmountText(e.target.value);
              if (amountError) setAmountError(null);
            }}
            aria-invalid={amountError ? true : undefined}
            aria-describedby={amountError ? "opening-amount-error" : undefined}
            className={`${FIELD} tabular rounded-l-none text-right`}
          />
        </div>
        {amountError ? (
          <p id="opening-amount-error" className="text-sm text-danger-fg">
            {amountError}
          </p>
        ) : null}
      </div>
      <div className="space-y-1">
        <label htmlFor="opening-date" className="block text-sm font-medium">
          As of
        </label>
        <input
          id="opening-date"
          name="as_of"
          type="date"
          defaultValue={today}
          max={today}
          className={FIELD}
        />
      </div>
      <button type="submit" disabled={busy} aria-busy={busy || undefined} className={BUTTON_PRIMARY}>
        {busy ? "Saving…" : "Set opening balance"}
      </button>
    </form>
  );
}
