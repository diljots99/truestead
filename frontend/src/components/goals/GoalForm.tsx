"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { rateFromPercent } from "@/lib/goals";
import { useSend } from "@/lib/useSend";

const TYPES: [string, string][] = [
  ["emergency_fund", "Emergency fund"],
  ["wedding", "Wedding"],
  ["vacation", "Holiday"],
  ["home_down_payment", "Home down payment"],
  ["vehicle", "Vehicle"],
  ["education", "Education"],
  ["custom", "Something else"],
];

/** Create a goal. An emergency fund asks for months of cover; any other goal asks for an amount and date. */
export function GoalForm({ canCreateHousehold }: { canCreateHousehold: boolean }) {
  const router = useRouter();
  const { send, problem } = useSend();
  const [name, setName] = useState("");
  const [type, setType] = useState("custom");
  const [scope, setScope] = useState(canCreateHousehold ? "household" : "personal");
  const [amount, setAmount] = useState("");
  const [date, setDate] = useState("");
  const [months, setMonths] = useState("6");
  const [inflation, setInflation] = useState("");
  const [local, setLocal] = useState<string | null>(null);
  const fund = type === "emergency_fund";

  async function submit() {
    const body: Record<string, unknown> = { name: name.trim(), type, scope };
    if (fund) {
      body.emergency_months = Number(months);
    } else {
      body.target_amount = { amount: amount.trim(), currency: "INR" };
      body.target_date = date;
      if (inflation.trim() !== "") {
        const rate = rateFromPercent(inflation);
        if (rate === null) {
          setLocal("Write the inflation rate as a percent, like 6 or 6.5.");
          return;
        }
        body.inflation_rate = rate;
      }
    }
    setLocal(null);
    if (await send("POST", "/goals", body)) router.push("/goals");
  }

  return (
    <form
      className="max-w-xl space-y-4"
      onSubmit={async (e) => {
        e.preventDefault();
        await submit();
      }}
    >
      <label className="block text-sm">
        Name
        <input className={FIELD} value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <label className="block text-sm">
        What is it for?
        <select className={FIELD} value={type} onChange={(e) => setType(e.target.value)}>
          {TYPES.map(([value, label]) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </select>
      </label>
      {canCreateHousehold ? (
        <label className="block text-sm">
          Whose goal is it?
          <select className={FIELD} value={scope} onChange={(e) => setScope(e.target.value)}>
            <option value="household">The household&apos;s</option>
            <option value="personal">Mine alone</option>
          </select>
        </label>
      ) : null}
      {fund ? (
        <label className="block text-sm">
          Months of cover
          <input className={FIELD} inputMode="numeric" value={months} onChange={(e) => setMonths(e.target.value)} />
        </label>
      ) : (
        <>
          <label className="block text-sm">
            Target amount in today&apos;s money (₹)
            <input className={FIELD} inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
          </label>
          <label className="block text-sm">
            Target date
            <input className={FIELD} type="date" value={date} onChange={(e) => setDate(e.target.value)} />
          </label>
          <label className="block text-sm">
            Yearly price rise for this goal, in percent (optional)
            <input className={FIELD} inputMode="decimal" value={inflation} onChange={(e) => setInflation(e.target.value)} />
          </label>
          <p className="text-sm text-fg-secondary">
            {inflation.trim() === ""
              ? "No inflation assumed: the target stays the amount you enter."
              : "The target is raised by this rate each year up to the target date, and we show both amounts."}
          </p>
        </>
      )}
      {local ? <Alert tone="danger" title="Check the inflation rate" live>{local}</Alert> : null}
      {problem ? <Alert tone="danger" title="Couldn't create the goal" live>{problem}</Alert> : null}
      <button type="submit" className={BUTTON_PRIMARY}>Create goal</button>
    </form>
  );
}
