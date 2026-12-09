"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { CategoryOption } from "@/lib/categories";
import { problemText } from "@/lib/categories";
import { parseAmountInput } from "@/lib/format/money";

export interface AccountOption {
  id: string;
  name: string;
  type: string;
}

type Kind = "expense" | "income" | "transfer" | "card_payment" | "loan_payment";

const KINDS: { kind: Kind; label: string; submit: string }[] = [
  { kind: "expense", label: "Money out", submit: "Record money out" },
  { kind: "income", label: "Money in", submit: "Record money in" },
  { kind: "transfer", label: "Between my accounts", submit: "Record transfer" },
  { kind: "card_payment", label: "Card bill", submit: "Record card bill payment" },
  { kind: "loan_payment", label: "Loan payment", submit: "Record loan payment" },
];

/** Kinds that move money between two of the owner's accounts (never income or expense). */
const MOVES: Kind[] = ["transfer", "card_payment", "loan_payment"];

/** Record money in or out in plain language (F01 US1, patterns.md §2). No debits or credits. */
export function RecordForm({
  accounts,
  categories,
  today,
}: {
  accounts: AccountOption[];
  categories: CategoryOption[];
  today: string;
}) {
  const router = useRouter();
  const [kind, setKind] = useState<Kind>("expense");
  const [amountText, setAmountText] = useState("");
  const [amountError, setAmountError] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey()); // reused on retry, renewed after success

  const money = accounts.filter((a) => a.type === "asset" || a.type === "liability");
  const sources =
    kind === "card_payment" || kind === "loan_payment" ? money.filter((a) => a.type === "asset") : money;
  const targets =
    kind === "card_payment" || kind === "loan_payment" ? money.filter((a) => a.type === "liability") : money;
  const categoryKind = kind === "income" ? "income" : "expense";
  const hasCategory = kind === "expense" || kind === "income" || kind === "loan_payment";
  const options = categories.filter((c) => c.kind === categoryKind && c.active);
  const [interestText, setInterestText] = useState("");

  function checkAmount(): string | null {
    const parsed = parseAmountInput(amountText);
    const message =
      parsed && parsed !== "0.00" ? null : "Enter an amount above ₹0.00, like 450 or 1,23,450.50.";
    setAmountError(message);
    return message ? null : parsed;
  }

  async function submit(form: HTMLFormElement, post: boolean) {
    const amount = checkAmount();
    if (!amount) return;
    const data = new FormData(form);
    const account = String(data.get("account"));
    const fromAccount = String(data.get("from_account") ?? "");
    const toAccount = String(data.get("to_account") ?? "");
    const category = hasCategory ? String(data.get("category")) : "";
    const interest = interestText.trim() ? parseAmountInput(interestText) : null;
    if (kind === "loan_payment" && interestText.trim() && (!interest || interest === "0.00")) {
      setProblem("Enter the interest part as an amount, like 2,000, or leave it empty.");
      return;
    }
    if (kind === "transfer" && !fromAccount && !toAccount) {
      setProblem("Choose at least one of the two accounts.");
      return;
    }
    setBusy(true);
    setProblem(null);
    const reference = (data.get("reference") as string).trim();
    const { data: entry, error } = await api.POST("/transactions", {
      params: { header: { "Idempotency-Key": key.current } },
      headers: { "X-CSRFToken": csrfToken() },
      body: {
        kind,
        date: String(data.get("date")),
        description: String(data.get("description")),
        amount: { amount, currency: "INR" },
        ...(reference ? { reference } : {}),
        ...(MOVES.includes(kind)
          ? {
              ...(fromAccount ? { from_account_id: fromAccount } : {}),
              ...(toAccount ? { to_account_id: toAccount } : {}),
              ...(kind === "loan_payment" && interest
                ? { interest_amount: { amount: interest, currency: "INR" } }
                : {}),
            }
          : kind === "expense"
            ? { from_account_id: account }
            : { to_account_id: account }),
        ...(category ? { category_id: category } : {}),
        post,
      },
    });
    setBusy(false);
    if (error || !entry) {
      setProblem(problemText(error, "Couldn't record this. Check your connection and try again."));
      return;
    }
    key.current = newIdempotencyKey();
    router.push(`/entries/${entry.id}`);
  }

  return (
    <form
      className="max-w-reading space-y-5"
      onSubmit={(event) => {
        event.preventDefault();
        void submit(event.currentTarget, true);
      }}
      noValidate
    >
      {problem ? (
        <Alert tone="danger" title="Not recorded" live>
          {problem}
        </Alert>
      ) : null}

      <fieldset>
        <legend className="mb-2 text-sm font-medium">Money</legend>
        <div className="inline-flex flex-wrap rounded-control border border-line-input p-1" role="radiogroup">
          {KINDS.map(({ kind: k, label }) => (
            <button
              key={k}
              type="button"
              role="radio"
              aria-checked={kind === k}
              onClick={() => setKind(k)}
              className={`min-h-8 rounded-control px-3 text-sm font-medium ${
                kind === k ? "bg-action-primary text-fg-on-primary" : "text-fg-secondary hover:bg-hover"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </fieldset>

      <div className="space-y-1">
        <label htmlFor="amount" className="block text-sm font-medium">
          Amount
        </label>
        <div className="flex">
          <span className="flex items-center rounded-l-control border border-r-0 border-line-input bg-surface-sunken px-3 text-fg-secondary">
            ₹
          </span>
          <input
            id="amount"
            name="amount"
            inputMode="decimal"
            autoComplete="off"
            placeholder="0.00"
            value={amountText}
            onChange={(e) => {
              setAmountText(e.target.value);
              if (amountError) setAmountError(null);
            }}
            onBlur={() => amountText && checkAmount()}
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

      {MOVES.includes(kind) ? (
        <>
          <div className="space-y-1">
            <label htmlFor="from_account" className="block text-sm font-medium">
              {kind === "transfer" ? "Moved from" : "Paid from"}
            </label>
            <select
              id="from_account"
              name="from_account"
              className={FIELD}
              defaultValue={kind === "transfer" ? "" : sources[0]?.id}
            >
              {kind === "transfer" ? <option value="">Another account (record its side later)</option> : null}
              {sources.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label htmlFor="to_account" className="block text-sm font-medium">
              {kind === "transfer" ? "Moved to" : kind === "card_payment" ? "Card" : "Loan"}
            </label>
            <select
              id="to_account"
              name="to_account"
              className={FIELD}
              defaultValue={kind === "transfer" ? "" : targets[0]?.id}
            >
              {kind === "transfer" ? <option value="">Another account (record its side later)</option> : null}
              {targets.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          </div>
        </>
      ) : (
        <div className="space-y-1">
          <label htmlFor="account" className="block text-sm font-medium">
            {kind === "expense" ? "Paid from" : "Received into"}
          </label>
          <select id="account" name="account" required className={FIELD}>
            {money.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </div>
      )}

      {kind === "loan_payment" ? (
        <div className="space-y-1">
          <label htmlFor="interest" className="block text-sm font-medium">
            Of this, interest <span className="font-normal text-fg-muted">(the rest reduces the loan)</span>
          </label>
          <input
            id="interest"
            inputMode="decimal"
            autoComplete="off"
            placeholder="0.00"
            value={interestText}
            onChange={(e) => setInterestText(e.target.value)}
            className={`${FIELD} tabular text-right`}
          />
        </div>
      ) : null}

      {hasCategory ? (
        <div className="space-y-1">
          <label htmlFor="category" className="block text-sm font-medium">
            {kind === "loan_payment" ? "Interest category" : "Category"}{" "}
            <span className="font-normal text-fg-muted">(optional)</span>
          </label>
          <select id="category" name="category" className={FIELD} defaultValue="">
            <option value="">Uncategorised: decide later</option>
            {options.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
      ) : null}

      <div className="space-y-1">
        <label htmlFor="date" className="block text-sm font-medium">
          Date
        </label>
        <input id="date" name="date" type="date" defaultValue={today} max={today} className={FIELD} />
      </div>

      <div className="space-y-1">
        <label htmlFor="description" className="block text-sm font-medium">
          Note <span className="font-normal text-fg-muted">(optional)</span>
        </label>
        <input id="description" name="description" maxLength={500} className={FIELD} />
      </div>

      <div className="space-y-1">
        <label htmlFor="reference" className="block text-sm font-medium">
          Payment reference <span className="font-normal text-fg-muted">(optional)</span>
        </label>
        <input
          id="reference"
          name="reference"
          maxLength={64}
          className={FIELD}
          aria-describedby="reference-help"
        />
        <p id="reference-help" className="text-sm text-fg-secondary">
          A UPI, NEFT or cheque number. It helps match the other side of a transfer.
        </p>
      </div>

      <div className="flex flex-wrap gap-3">
        <button type="submit" disabled={busy} aria-busy={busy || undefined} className={BUTTON_PRIMARY}>
          {busy ? "Recording…" : KINDS.find((k) => k.kind === kind)?.submit}
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={(e) => void submit(e.currentTarget.form as HTMLFormElement, false)}
          className={BUTTON_SECONDARY}
        >
          Save as draft
        </button>
      </div>
    </form>
  );
}
