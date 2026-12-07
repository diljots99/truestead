"use client";

import { useState } from "react";

import { FormProblem } from "@/components/obligations/Problem";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { POLICY_TYPE_OPTIONS } from "@/lib/insurance";
import { useSend } from "@/lib/useSend";

export interface Person {
  id: string;
  display_name: string;
}

/** Add a policy by hand. Only the type, insurer, holder and start date are needed; the rest can follow. */
export function PolicyForm({ people }: { people: Person[] }) {
  const { send, problem } = useSend();
  const [type, setType] = useState("term_life");
  const [insurer, setInsurer] = useState("");
  const [number, setNumber] = useState("");
  const [who, setWho] = useState(people[0]?.id ?? "");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [sum, setSum] = useState("");
  const [premium, setPremium] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const body: Record<string, unknown> = {
      policy_type: type,
      insurer_name: insurer,
      proposer_person_id: who,
      original_start_date: start,
      term_start_date: start,
      term_end_date: end || null,
      insured: [{ person_id: who, role: "insured_member" }],
    };
    if (number) body.number = number;
    if (sum) body.sum_assured = sum;
    if (premium) body.premium = { amount: premium, frequency: "yearly", first_due_date: start };
    await send("POST", "/insurance/policies", body);
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="max-w-reading space-y-3">
      <FormProblem text={problem} />
      <label htmlFor="type" className="block text-sm font-medium">
        Type of policy
      </label>
      <select id="type" className={FIELD} value={type} onChange={(e) => setType(e.target.value)}>
        {POLICY_TYPE_OPTIONS.map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
      <label htmlFor="insurer" className="block text-sm font-medium">
        Insurer
      </label>
      <input
        id="insurer"
        className={FIELD}
        value={insurer}
        onChange={(e) => setInsurer(e.target.value)}
        required
      />
      <label htmlFor="number" className="block text-sm font-medium">
        Policy number
      </label>
      <input id="number" className={FIELD} value={number} onChange={(e) => setNumber(e.target.value)} />
      <p className="text-sm text-fg-secondary">Only the last four characters are shown after you save.</p>
      <label htmlFor="who" className="block text-sm font-medium">
        Policy holder
      </label>
      <select id="who" className={FIELD} value={who} onChange={(e) => setWho(e.target.value)}>
        {people.map((p) => (
          <option key={p.id} value={p.id}>
            {p.display_name}
          </option>
        ))}
      </select>
      <label htmlFor="start" className="block text-sm font-medium">
        Term starts
      </label>
      <input
        id="start"
        type="date"
        className={FIELD}
        value={start}
        onChange={(e) => setStart(e.target.value)}
        required
      />
      <label htmlFor="end" className="block text-sm font-medium">
        Term ends
      </label>
      <input id="end" type="date" className={FIELD} value={end} onChange={(e) => setEnd(e.target.value)} />
      <label htmlFor="sum" className="block text-sm font-medium">
        Sum insured
      </label>
      <input
        id="sum"
        inputMode="decimal"
        className={FIELD}
        value={sum}
        onChange={(e) => setSum(e.target.value)}
      />
      <label htmlFor="premium" className="block text-sm font-medium">
        Yearly premium
      </label>
      <input
        id="premium"
        inputMode="decimal"
        className={FIELD}
        value={premium}
        onChange={(e) => setPremium(e.target.value)}
      />
      <button type="submit" className={BUTTON_PRIMARY}>
        Add policy
      </button>
    </form>
  );
}
