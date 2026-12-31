"use client";

import { useState } from "react";

import { FormProblem } from "@/components/obligations/Problem";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { parseDays, useSend } from "@/lib/useSend";

const KINDS: [string, string][] = [
  ["bill", "Bill"],
  ["emi", "Loan EMI"],
  ["premium", "Insurance premium"],
  ["tax", "Tax"],
  ["fee", "Fee"],
  ["maintenance", "Maintenance"],
  ["other", "Other"],
];
const SCHEDULES: [string, string][] = [
  ["monthly", "Every month"],
  ["weekly", "Every week"],
  ["quarterly", "Every 3 months"],
  ["half_yearly", "Every 6 months"],
  ["yearly", "Every year"],
  ["one_off", "Just once"],
];

export interface Person {
  id: string;
  name: string;
}

/** Add a bill or payment, or rename one. Leave the amount empty when it changes each time. */
export function ObligationForm({
  people,
  editing,
  newDesign = false,
  heading,
  schedule: firstSchedule = "monthly",
  onSaved,
}: {
  people: Person[];
  editing?: { id: string; payee_label: string };
  /** New design: the prototype's labels. */
  newDesign?: boolean;
  /** Overrides the heading; empty leaves it out (a dialog has its own title). */
  heading?: string;
  schedule?: string;
  onSaved?: () => void;
}) {
  const title = heading ?? (editing ? "Rename" : newDesign ? "Add a repeating bill" : "Add a bill or payment");
  const { send, problem } = useSend();
  const [payee, setPayee] = useState(editing?.payee_label ?? "");
  const [kind, setKind] = useState("bill");
  const [amount, setAmount] = useState("");
  const [schedule, setSchedule] = useState(firstSchedule);
  const [anchor, setAnchor] = useState("");
  const [who, setWho] = useState(people[0]?.id ?? "");
  const [offsets, setOffsets] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (editing) {
      await send("PATCH", `/obligations/${editing.id}`, { payee_label: payee });
      return;
    }
    const days = parseDays(offsets);
    const saved = await send("POST", "/obligations", {
      kind,
      payee_label: payee,
      terms: {
        effective_from: anchor,
        amount: amount ? { amount, currency: "INR" } : null,
        amount_is_fixed: Boolean(amount),
        schedule_kind: schedule,
        anchor_date: anchor,
        payment_method: "manual",
        responsible_person_id: who,
        reminder_offsets: days.length > 0 ? days : null,
      },
    });
    if (saved) onSaved?.();
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="max-w-reading space-y-3">
      {title ? <h2 className="text-xl font-semibold">{title}</h2> : null}
      <FormProblem text={problem} />
      <label htmlFor="payee" className="block text-sm font-medium">
        Who is it paid to
      </label>
      <input id="payee" className={FIELD} value={payee} onChange={(e) => setPayee(e.target.value)} required />
      {editing ? null : (
        <>
          <label htmlFor="kind" className="block text-sm font-medium">
            What kind
          </label>
          <select id="kind" className={FIELD} value={kind} onChange={(e) => setKind(e.target.value)}>
            {KINDS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <label htmlFor="amount" className="block text-sm font-medium">
            {newDesign ? "Amount (₹, blank if it changes)" : "Amount"}
          </label>
          <input
            id="amount"
            inputMode="decimal"
            className={FIELD}
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
          />
          <p className="text-sm text-fg-secondary">Leave empty if the amount is different each time.</p>
          <label htmlFor="schedule" className="block text-sm font-medium">
            How often
          </label>
          <select
            id="schedule"
            className={FIELD}
            value={schedule}
            onChange={(e) => setSchedule(e.target.value)}
          >
            {SCHEDULES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <label htmlFor="anchor" className="block text-sm font-medium">
            {newDesign ? "Next due" : "Next due date"}
          </label>
          <input
            id="anchor"
            type="date"
            className={FIELD}
            value={anchor}
            onChange={(e) => setAnchor(e.target.value)}
            required
          />
          <label htmlFor="who" className="block text-sm font-medium">
            Who pays it
          </label>
          <select id="who" className={FIELD} value={who} onChange={(e) => setWho(e.target.value)}>
            {people.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
          <label htmlFor="offsets" className="block text-sm font-medium">
            Remind me this many days before
          </label>
          <input
            id="offsets"
            className={FIELD}
            placeholder="7, 2, 0"
            value={offsets}
            onChange={(e) => setOffsets(e.target.value)}
          />
        </>
      )}
      <button type="submit" className={BUTTON_PRIMARY}>
        Save
      </button>
    </form>
  );
}
