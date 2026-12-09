"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import { problemText } from "@/lib/categories";
import { parseAmountInput } from "@/lib/format/money";

import type { AccountOption } from "./RecordForm";

type Kind = "expense" | "income" | "transfer";

const FREQUENCIES = [
  { value: "weekly", label: "Every week" },
  { value: "monthly", label: "Every month" },
  { value: "quarterly", label: "Every 3 months" },
  { value: "yearly", label: "Every year" },
  { value: "every_n_days", label: "Every N days" },
  { value: "every_n_months", label: "Every N months" },
] as const;

/** Set up rent, salary, a SIP or any repeating payment (F01 US6). Amount may be left unknown. */
export function RecurringForm({ accounts, today }: { accounts: AccountOption[]; today: string }) {
  const router = useRouter();
  const [kind, setKind] = useState<Kind>("expense");
  const [frequency, setFrequency] = useState<string>("monthly");
  const [varies, setVaries] = useState(false);
  const [amountText, setAmountText] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());
  const money = accounts.filter((a) => a.type === "asset" || a.type === "liability");
  const monthly = ["monthly", "quarterly", "yearly", "every_n_months"].includes(frequency);

  async function submit(form: HTMLFormElement) {
    const data = new FormData(form);
    const amount = varies ? null : parseAmountInput(amountText);
    if (!varies && (!amount || amount === "0.00")) {
      setProblem("Enter the amount, like 15,000, or tick “The amount changes each time”.");
      return;
    }
    const text = (name: string) => String(data.get(name) ?? "");
    const number = (name: string) => (text(name) ? Number(text(name)) : null);
    setBusy(true);
    setProblem(null);
    const { error } = await api.POST("/recurring-items", {
      params: { header: { "Idempotency-Key": key.current } },
      headers: { "X-CSRFToken": csrfToken() },
      body: {
        name: text("name"),
        kind,
        currency: "INR",
        amount: amount ? { amount, currency: "INR" } : null,
        ...(kind !== "income" ? { from_account_id: text("from_account") } : {}),
        ...(kind !== "expense" ? { to_account_id: text("to_account") } : {}),
        frequency: frequency as (typeof FREQUENCIES)[number]["value"],
        interval_n: number("interval_n"),
        anchor_day: monthly ? number("anchor_day") : null,
        start_date: text("start_date"),
        end_date: text("end_date") || null,
      },
    });
    setBusy(false);
    if (error) {
      setProblem(problemText(error, "Couldn't save this. Check your connection and try again."));
      return;
    }
    key.current = newIdempotencyKey();
    form.reset();
    setAmountText("");
    router.refresh();
  }

  const select = (id: string, name: string, label: string) => (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-sm font-medium">
        {label}
      </label>
      <select id={id} name={name} className={FIELD}>
        {money.map((a) => (
          <option key={a.id} value={a.id}>
            {a.name}
          </option>
        ))}
      </select>
    </div>
  );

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
        <Alert tone="danger" title="Not saved" live>
          {problem}
        </Alert>
      ) : null}
      <div className="space-y-1">
        <label htmlFor="rec-name" className="block text-sm font-medium">
          Name
        </label>
        <input id="rec-name" name="name" required maxLength={200} placeholder="Rent" className={FIELD} />
      </div>
      <div className="space-y-1">
        <label htmlFor="rec-kind" className="block text-sm font-medium">
          What is it
        </label>
        <select
          id="rec-kind"
          value={kind}
          onChange={(e) => setKind(e.target.value as Kind)}
          className={FIELD}
        >
          <option value="expense">Money out (rent, bills)</option>
          <option value="income">Money in (salary)</option>
          <option value="transfer">Between my accounts (a SIP)</option>
        </select>
      </div>
      {kind !== "income"
        ? select("rec-from", "from_account", kind === "transfer" ? "Moved from" : "Paid from")
        : null}
      {kind !== "expense"
        ? select("rec-to", "to_account", kind === "transfer" ? "Moved to" : "Received into")
        : null}
      <div className="space-y-1">
        <label htmlFor="rec-amount" className="block text-sm font-medium">
          Amount
        </label>
        <input
          id="rec-amount"
          inputMode="decimal"
          autoComplete="off"
          placeholder="0.00"
          disabled={varies}
          value={amountText}
          onChange={(e) => setAmountText(e.target.value)}
          className={`${FIELD} tabular text-right`}
        />
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={varies} onChange={(e) => setVaries(e.target.checked)} />
          The amount changes each time
        </label>
      </div>
      <div className="space-y-1">
        <label htmlFor="rec-frequency" className="block text-sm font-medium">
          How often
        </label>
        <select
          id="rec-frequency"
          value={frequency}
          onChange={(e) => setFrequency(e.target.value)}
          className={FIELD}
        >
          {FREQUENCIES.map((f) => (
            <option key={f.value} value={f.value}>
              {f.label}
            </option>
          ))}
        </select>
      </div>
      {frequency.startsWith("every_n") ? (
        <div className="space-y-1">
          <label htmlFor="rec-interval" className="block text-sm font-medium">
            Every how many {frequency === "every_n_days" ? "days" : "months"}
          </label>
          <input id="rec-interval" name="interval_n" inputMode="numeric" className={FIELD} />
        </div>
      ) : null}
      {monthly ? (
        <div className="space-y-1">
          <label htmlFor="rec-anchor" className="block text-sm font-medium">
            Due on day of the month <span className="font-normal text-fg-muted">(optional)</span>
          </label>
          <input id="rec-anchor" name="anchor_day" inputMode="numeric" placeholder="5" className={FIELD} />
        </div>
      ) : null}
      <div className="space-y-1">
        <label htmlFor="rec-start" className="block text-sm font-medium">
          Starting
        </label>
        <input id="rec-start" name="start_date" type="date" defaultValue={today} className={FIELD} />
      </div>
      <div className="space-y-1">
        <label htmlFor="rec-end" className="block text-sm font-medium">
          Ending <span className="font-normal text-fg-muted">(optional)</span>
        </label>
        <input id="rec-end" name="end_date" type="date" className={FIELD} />
      </div>
      <button type="submit" disabled={busy} aria-busy={busy || undefined} className={BUTTON_PRIMARY}>
        {busy ? "Saving…" : "Add recurring item"}
      </button>
    </form>
  );
}
