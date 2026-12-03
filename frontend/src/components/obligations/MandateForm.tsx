"use client";

import { useState } from "react";

import { Money } from "@/components/Money";
import { FormProblem } from "@/components/obligations/Problem";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { displayDate } from "@/lib/dates";
import type { ApiMoney } from "@/lib/format/money";
import { useSend } from "@/lib/useSend";

export interface AutopayCheck {
  paying_account_id: string;
  due_date: string;
  balance: ApiMoney | null;
  balance_may_be_out_of_date?: boolean;
  amount_due_total: ApiMoney;
  unknown_amount_count?: number;
  shortfall: ApiMoney;
}

const TYPES: [string, string][] = [
  ["nach", "Bank mandate (NACH)"],
  ["upi_autopay", "UPI AutoPay"],
  ["card_si", "Card standing instruction"],
];

/** Record an autopay set-up. This app never starts a payment; it only watches that the account can cover it. */
export function MandateForm({
  obligationId,
  accounts,
}: {
  obligationId: string;
  accounts: { id: string; name: string }[];
}) {
  const { send, problem } = useSend();
  const [type, setType] = useState("nach");
  const [account, setAccount] = useState(accounts[0]?.id ?? "");
  const [limit, setLimit] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    await send("POST", `/obligations/${obligationId}/mandates`, {
      type,
      paying_account_id: account,
      frequency: "monthly",
      ...(limit ? { max_amount: { amount: limit, currency: "INR" } } : {}),
    });
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="max-w-sm space-y-2">
      <h2 className="text-xl font-semibold">Autopay</h2>
      <FormProblem text={problem} />
      <label htmlFor="mandate-type" className="block text-sm font-medium">
        How it is paid
      </label>
      <select id="mandate-type" className={FIELD} value={type} onChange={(e) => setType(e.target.value)}>
        {TYPES.map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
      <label htmlFor="mandate-account" className="block text-sm font-medium">
        Paid from
      </label>
      <select
        id="mandate-account"
        className={FIELD}
        value={account}
        onChange={(e) => setAccount(e.target.value)}
      >
        {accounts.map((a) => (
          <option key={a.id} value={a.id}>
            {a.name}
          </option>
        ))}
      </select>
      <label htmlFor="mandate-limit" className="block text-sm font-medium">
        Most it can take each time
      </label>
      <input
        id="mandate-limit"
        inputMode="decimal"
        className={FIELD}
        value={limit}
        onChange={(e) => setLimit(e.target.value)}
      />
      <button type="submit" className={BUTTON_PRIMARY}>
        Save autopay
      </button>
    </form>
  );
}

/** Accounts that may not have enough when an autopay is due. */
export function AutopayWarnings({ checks }: { checks: AutopayCheck[] }) {
  const short = checks.filter((c) => /[1-9]/.test(c.shortfall.amount));
  if (short.length === 0) return <p className="text-fg-secondary">Every autopay looks covered.</p>;
  return (
    <div className="space-y-2">
      {short.map((c) => (
        <Alert key={`${c.paying_account_id}-${c.due_date}`} tone="warning" title="This account may run short">
          {displayDate(c.due_date)}: <Money value={c.amount_due_total} /> is due and the balance is{" "}
          {c.balance ? <Money value={c.balance} /> : "not known"}. You may be short by{" "}
          <Money value={c.shortfall} />.
          {c.balance_may_be_out_of_date ? " The balance may be out of date." : ""}
          {c.unknown_amount_count ? ` ${c.unknown_amount_count} amounts are not known yet.` : ""}
        </Alert>
      ))}
    </div>
  );
}
