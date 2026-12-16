"use client";

import Decimal from "decimal.js";
import Link from "next/link";
import { useState } from "react";

import { NotAvailableYet } from "@/components/ui/Page";
import { FIELD } from "@/components/ui/field";
import { formatMoney } from "@/lib/format/money";

export interface OpenBill {
  id: string;
  name: string;
  period: string;
  due: string;
  left: string;
}

const METHODS = ["UPI", "Net banking", "Card", "Cash", "Cheque", "Auto-debit"];
const inr = (v: Decimal) => formatMoney({ amount: v.toFixed(2), currency: "INR" }).text;

/** The prototype's New payment screen: one payment, any number of bills. Recording is not stored yet. */
export function NewPaymentForm({
  accounts,
  bills,
  today,
}: {
  accounts: { id: string; name: string }[];
  bills: OpenBill[];
  today: string;
}) {
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [total, setTotal] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const applied = Object.values(picked).reduce((t, v) => t.plus(safe(v)), new Decimal(0));
  const count = Object.values(picked).filter((v) => safe(v).gt(0)).length;
  const paid = total.trim() ? safe(total) : null;

  function toggle(b: OpenBill, on: boolean) {
    const next = { ...picked };
    if (on) next[b.id] = new Decimal(b.left).toFixed(2);
    else delete next[b.id];
    setPicked(next);
  }
  function spread() {
    const t = safe(total);
    if (!t.gt(0)) return setMessage("Enter the total you paid first.");
    let left = t;
    const next: Record<string, string> = {};
    for (const b of [...bills].sort((a, b2) => a.due.localeCompare(b2.due))) {
      if (left.lte(0)) break;
      const take = Decimal.min(left, new Decimal(b.left));
      next[b.id] = take.toFixed(2);
      left = left.minus(take);
    }
    setPicked(next);
    setMessage(null);
  }

  return (
    <form
      className="space-y-4 rounded-card border border-line-subtle bg-surface p-4"
      onSubmit={(e) => {
        e.preventDefault();
        setMessage(
          count === 0
            ? "Tick at least one bill and enter an amount."
            : paid && paid.lt(applied)
              ? `The bills add up to ${inr(applied)}, which is more than the ${inr(paid)} you paid.`
              : "Not saved: payments covering many bills are not stored yet.",
        );
      }}
    >
      <div className="flex flex-wrap items-end gap-3">
        <label className="grid gap-1 text-sm font-medium">
          Paid from
          <select className={FIELD} name="from" defaultValue="">
            {accounts.length === 0 ? <option value="">No accounts yet</option> : null}
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-1 text-sm font-medium">
          How
          <select className={FIELD} name="method">
            {METHODS.map((m) => (
              <option key={m}>{m}</option>
            ))}
          </select>
        </label>
        <label className="grid gap-1 text-sm font-medium">
          Date
          <input className={FIELD} type="date" name="date" defaultValue={today} max={today} />
        </label>
        <label className="grid gap-1 text-sm font-medium">
          Reference (optional)
          <input className={FIELD} name="ref" />
        </label>
      </div>
      <h2 className="text-base font-semibold">Which bills did it cover?</h2>
      <p className="text-sm text-fg-secondary">Tick each bill. Change an amount to pay only part of it.</p>
      {bills.length === 0 ? (
        <p className="rounded-card border border-dashed border-line-default p-4 text-fg-secondary">
          No bills are waiting, so there is nothing to pay.{" "}
          <Link href="/upcoming" className="text-fg-link underline">
            See what is coming up
          </Link>
        </p>
      ) : (
        <div className="overflow-x-auto rounded-card border border-line-subtle">
          <table className="w-full border-collapse text-sm">
            <thead className="bg-surface-sunken text-left">
              <tr>
                <th className="px-3 py-2">Include</th>
                <th className="px-3 py-2">Bill</th>
                <th className="px-3 py-2">Due</th>
                <th className="px-3 py-2 text-right">Left to pay</th>
                <th className="px-3 py-2">Paying now</th>
              </tr>
            </thead>
            <tbody>
              {bills.map((b) => (
                <tr key={b.id} className="border-t border-line-subtle">
                  <td className="px-3 py-2">
                    <input
                      type="checkbox"
                      className="size-5"
                      checked={b.id in picked}
                      onChange={(e) => toggle(b, e.target.checked)}
                      aria-label={`Include ${b.name}`}
                    />
                  </td>
                  <td className="px-3 py-2">
                    {b.name} <span className="text-fg-secondary">{b.period}</span>
                  </td>
                  <td className="px-3 py-2">{b.due}</td>
                  <td className="px-3 py-2 text-right tabular">{inr(new Decimal(b.left))}</td>
                  <td className="px-3 py-2">
                    <input
                      className={`${FIELD} w-36 text-right`}
                      inputMode="decimal"
                      value={picked[b.id] ?? ""}
                      aria-label={`Amount for ${b.name} ${b.period}`}
                      onChange={(e) => {
                        const next = { ...picked };
                        if (e.target.value.trim() === "") delete next[b.id];
                        else next[b.id] = e.target.value;
                        setPicked(next);
                      }}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p role="status" className="text-sm font-medium">
        {count} {count === 1 ? "bill" : "bills"} · {inr(applied)}
        {paid ? (paid.gte(applied) ? ` · ${inr(paid.minus(applied))} not yet applied` : "") : ""}
      </p>
      <div className="flex flex-wrap items-end gap-3">
        <label className="grid gap-1 text-sm font-medium">
          Total you actually paid (₹)
          <input
            className={`${FIELD} text-right`}
            inputMode="decimal"
            placeholder="Same as the bills"
            value={total}
            onChange={(e) => setTotal(e.target.value)}
          />
        </label>
        <button type="button" className="min-h-10 rounded-control border border-line-input px-4 text-sm font-medium hover:bg-surface-sunken" onClick={spread}>
          Spread the total, oldest bill first
        </button>
      </div>
      {message ? (
        <p role="alert" className="text-sm text-danger-fg">
          {message}
        </p>
      ) : null}
      <NotAvailableYet>
        Recording is not available yet: the backend has no payment that covers many bills. This screen shows how it will work, and nothing is stored.
      </NotAvailableYet>
      <div className="flex gap-2">
        <button type="submit" className="min-h-10 rounded-control bg-action-primary px-4 text-sm font-medium text-fg-on-primary hover:bg-action-primary-hover">
          Record payment
        </button>
        <Link href="/payments" className="inline-flex min-h-10 items-center rounded-control border border-line-input px-4 text-sm font-medium hover:bg-surface-sunken">
          Cancel
        </Link>
      </div>
    </form>
  );
}

function safe(v: string): Decimal {
  try {
    const d = new Decimal(v.replace(/,/g, "") || 0);
    return d.isFinite() ? d : new Decimal(0);
  } catch {
    return new Decimal(0);
  }
}
