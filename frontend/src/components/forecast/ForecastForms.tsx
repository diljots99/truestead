"use client";

import { useState } from "react";

import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { useSend } from "@/lib/useSend";

/** Set the lowest balance an account should keep. */
export function MinimumEditor({ accountId, accountName }: { accountId: string; accountName: string }) {
  const { send, problem } = useSend();
  const [amount, setAmount] = useState("");
  return (
    <form
      className="flex flex-wrap items-end gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        void send("PUT", `/forecast/account-minimums/${accountId}`, {
          minimum: { amount, currency: "INR" },
        });
      }}
    >
      <label className="space-y-1 text-sm">
        <span className="block font-medium">Lowest balance to keep in {accountName}</span>
        <input
          className={FIELD}
          inputMode="decimal"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
        />
      </label>
      <button type="submit" className={BUTTON_PRIMARY}>
        Save the minimum
      </button>
      {problem ? (
        <p role="alert" className="w-full text-sm text-danger-fg">
          {problem}
        </p>
      ) : null}
    </form>
  );
}

/** Start a scenario: a what-if kept apart from your forecast. */
export function ScenarioCreate() {
  const { send, problem } = useSend();
  const [name, setName] = useState("");
  return (
    <form
      className="flex flex-wrap items-end gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        void send("POST", "/forecast/scenarios", { name }).then((ok) => ok && setName(""));
      }}
    >
      <label className="space-y-1 text-sm">
        <span className="block font-medium">Name of the what-if</span>
        <input className={FIELD} value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <button type="submit" className={BUTTON_PRIMARY}>
        Start a scenario
      </button>
      {problem ? (
        <p role="alert" className="w-full text-sm text-danger-fg">
          {problem}
        </p>
      ) : null}
    </form>
  );
}

const RECURRENCES = [
  { value: "one_off", label: "Once" },
  { value: "weekly", label: "Every week" },
  { value: "monthly", label: "Every month" },
  { value: "quarterly", label: "Every three months" },
  { value: "yearly", label: "Every year" },
];

/** Add something you know will happen that no record shows yet, such as rent you pay in cash. */
export function PlannedItemForm({ accounts }: { accounts: { id: string; name: string }[] }) {
  const { send, problem } = useSend();
  const [form, setForm] = useState({
    name: "",
    direction: "out",
    account_id: accounts[0]?.id ?? "",
    amount: "",
    recurrence: "monthly",
    first_date: "",
  });
  const set = (key: string) => (e: { target: { value: string } }) =>
    setForm({ ...form, [key]: e.target.value });
  return (
    <form
      className="grid gap-3 sm:grid-cols-2"
      onSubmit={(e) => {
        e.preventDefault();
        void send("POST", "/forecast/planned-items", {
          ...form,
          amount: { amount: form.amount, currency: "INR" },
        });
      }}
    >
      <label className="space-y-1 text-sm">
        <span className="block font-medium">What is it</span>
        <input className={FIELD} value={form.name} onChange={set("name")} />
      </label>
      <label className="space-y-1 text-sm">
        <span className="block font-medium">Money in or out</span>
        <select className={FIELD} value={form.direction} onChange={set("direction")}>
          <option value="out">Money out</option>
          <option value="in">Money in</option>
        </select>
      </label>
      <label className="space-y-1 text-sm">
        <span className="block font-medium">Account</span>
        <select className={FIELD} value={form.account_id} onChange={set("account_id")}>
          {accounts.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
      </label>
      <label className="space-y-1 text-sm">
        <span className="block font-medium">Amount</span>
        <input className={FIELD} inputMode="decimal" value={form.amount} onChange={set("amount")} />
      </label>
      <label className="space-y-1 text-sm">
        <span className="block font-medium">How often</span>
        <select className={FIELD} value={form.recurrence} onChange={set("recurrence")}>
          {RECURRENCES.map((r) => (
            <option key={r.value} value={r.value}>
              {r.label}
            </option>
          ))}
        </select>
      </label>
      <label className="space-y-1 text-sm">
        <span className="block font-medium">First date</span>
        <input className={FIELD} type="date" value={form.first_date} onChange={set("first_date")} />
      </label>
      <div className="sm:col-span-2">
        <button type="submit" className={BUTTON_PRIMARY}>
          Add to the forecast
        </button>
      </div>
      {problem ? (
        <p role="alert" className="text-sm text-danger-fg sm:col-span-2">
          {problem}
        </p>
      ) : null}
    </form>
  );
}

/** Change one thing in a scenario: pause a bill, change an amount, or move a date. */
export function OverrideForm({ scenarioId }: { scenarioId: string }) {
  const { send, problem } = useSend();
  const [form, setForm] = useState({ kind: "pause_source", source_ref: "", from_date: "", new_amount: "" });
  const set = (key: string) => (e: { target: { value: string } }) =>
    setForm({ ...form, [key]: e.target.value });
  const needsAmount = form.kind === "change_amount" || form.kind === "change_income";
  return (
    <form
      className="grid gap-3 sm:grid-cols-2"
      onSubmit={(e) => {
        e.preventDefault();
        const { new_amount: amount, ...rest } = form;
        void send("POST", `/forecast/scenarios/${scenarioId}/overrides`, {
          ...rest,
          ...(needsAmount ? { new_amount: { amount, currency: "INR" } } : {}),
        });
      }}
    >
      <label className="space-y-1 text-sm">
        <span className="block font-medium">What to change</span>
        <select className={FIELD} value={form.kind} onChange={set("kind")}>
          <option value="pause_source">Pause something</option>
          <option value="change_amount">Change a payment</option>
          <option value="change_income">Change an income</option>
        </select>
      </label>
      <label className="space-y-1 text-sm">
        <span className="block font-medium">Which one (its reference)</span>
        <input className={FIELD} value={form.source_ref} onChange={set("source_ref")} />
      </label>
      <label className="space-y-1 text-sm">
        <span className="block font-medium">From</span>
        <input className={FIELD} type="date" value={form.from_date} onChange={set("from_date")} />
      </label>
      {needsAmount ? (
        <label className="space-y-1 text-sm">
          <span className="block font-medium">New amount</span>
          <input className={FIELD} inputMode="decimal" value={form.new_amount} onChange={set("new_amount")} />
        </label>
      ) : null}
      <div className="sm:col-span-2">
        <button type="submit" className={BUTTON_PRIMARY}>
          Add this change
        </button>
      </div>
      {problem ? (
        <p role="alert" className="text-sm text-danger-fg sm:col-span-2">
          {problem}
        </p>
      ) : null}
    </form>
  );
}
