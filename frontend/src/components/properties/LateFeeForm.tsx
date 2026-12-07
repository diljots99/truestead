"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { useSend } from "@/lib/useSend";

const BASES = [
  { value: "fixed", label: "A fixed amount" },
  { value: "per_day", label: "An amount for each day late" },
  { value: "percent_of_overdue", label: "A percentage of what is overdue" },
];

/** Set the late-fee rule from a date. Fees become lines on the next bill; nothing is posted. */
export function LateFeeForm({ tenancyId }: { tenancyId: string }) {
  const { send, problem } = useSend();
  const [basis, setBasis] = useState("fixed");
  const [value, setValue] = useState("");
  const [grace, setGrace] = useState("5");
  const [cap, setCap] = useState("");
  const [from, setFrom] = useState("");
  const [done, setDone] = useState(false);

  return (
    <form
      className="max-w-reading space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        void send("PUT", `/tenancies/${tenancyId}/late-fee-rule`, {
          covers: ["rent"],
          grace_days: Number(grace),
          basis,
          value,
          cap: cap || null,
          applies_from: from,
        }).then(setDone);
      }}
    >
      <label className="block">
        <span className="text-sm">How the fee is worked out</span>
        <select className={FIELD} value={basis} onChange={(e) => setBasis(e.target.value)}>
          {BASES.map((b) => (
            <option key={b.value} value={b.value}>
              {b.label}
            </option>
          ))}
        </select>
      </label>
      <label className="block">
        <span className="text-sm">Fee amount or percentage</span>
        <input className={FIELD} inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} />
      </label>
      <label className="block">
        <span className="text-sm">Days of grace</span>
        <input className={FIELD} inputMode="numeric" value={grace} onChange={(e) => setGrace(e.target.value)} />
      </label>
      <label className="block">
        <span className="text-sm">Most you will charge for one month (optional)</span>
        <input className={FIELD} inputMode="decimal" value={cap} onChange={(e) => setCap(e.target.value)} />
      </label>
      <label className="block">
        <span className="text-sm">Starts on</span>
        <input className={FIELD} type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
      </label>
      {problem ? (
        <Alert tone="danger" title="Couldn't save the rule" live>
          {problem}
        </Alert>
      ) : null}
      {done ? <Alert tone="success" title="Late-fee rule saved." live /> : null}
      <button type="submit" className={BUTTON_PRIMARY}>
        Save rule
      </button>
    </form>
  );
}
