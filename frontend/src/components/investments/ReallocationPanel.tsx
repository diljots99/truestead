"use client";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY } from "@/components/ui/field";
import { Money } from "@/components/Money";

import { useAction } from "./useAction";

export interface ReallocationChange {
  sale_id: string;
  sale_date: string;
  old_gain: string;
  new_gain: string;
}

/** After a back-dated purchase: which sales change gain, and one button to apply it. */
export function ReallocationPanel({ holdingId, changes }: { holdingId: string; changes: ReallocationChange[] }) {
  const { run, problem, busy } = useAction();
  if (changes.length === 0) return null;
  return (
    <section aria-label="Re-allocation" className="space-y-3">
      <Alert tone="warning" title="A back-dated purchase changes which units were sold">
        Applying it re-works the gain on these sales. Nothing changes until you apply it.
      </Alert>
      {problem ? (
        <Alert tone="danger" title="That wasn't applied" live>
          {problem}
        </Alert>
      ) : null}
      <table className="w-full text-left">
        <caption className="sr-only">Sales that change</caption>
        <thead>
          <tr>
            <th scope="col">Sold on</th>
            <th scope="col">Gain now</th>
            <th scope="col">Gain after</th>
          </tr>
        </thead>
        <tbody>
          {changes.map((c) => (
            <tr key={c.sale_id}>
              <th scope="row">{c.sale_date}</th>
              <td>
                <Money value={{ amount: c.old_gain, currency: "INR" }} />
              </td>
              <td>
                <Money value={{ amount: c.new_gain, currency: "INR" }} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <button
        type="button"
        disabled={busy}
        className={BUTTON_PRIMARY}
        onClick={() => void run("POST", `/reallocations/${holdingId}/apply`, {})}
      >
        {busy ? "Applying" : "Apply this re-allocation"}
      </button>
    </section>
  );
}
