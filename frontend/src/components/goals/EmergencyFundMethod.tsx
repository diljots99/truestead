"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { Money } from "@/components/Money";
import type { ApiMoney } from "@/lib/format/money";
import { useSend } from "@/lib/useSend";

export interface EmergencyMethod {
  goal_id: string;
  months_multiple: number;
  essential_average: ApiMoney | null;
  essential_basis: string;
  emi_total: ApiMoney | null;
  computed_target: ApiMoney | null;
  override_target: ApiMoney | null;
  effective_target: ApiMoney | null;
  explanation: string;
  unknown_inputs: string[];
}

export interface Snapshot {
  month: string;
  computed_target: ApiMoney;
  change: ApiMoney | null;
  cause: Record<string, ApiMoney>;
}

const CAUSE_WORDS: Record<string, string> = {
  essential_delta: "spending changed",
  emi_delta: "EMIs changed",
  multiple_delta: "months of cover changed",
};

/** The emergency-fund target in words, its inputs, the owner's override beside the computed figure. */
export function EmergencyFundMethod({
  method,
  snapshots,
  canEdit,
}: {
  method: EmergencyMethod;
  snapshots: Snapshot[];
  canEdit: boolean;
}) {
  const { send, problem } = useSend();
  const [months, setMonths] = useState(String(method.months_multiple));
  const [override, setOverride] = useState(method.override_target?.amount ?? "");

  return (
    <section aria-label="How the emergency-fund target is worked out" className="space-y-4">
      <p className="text-sm">{method.explanation}</p>
      <dl className="grid gap-2 text-sm sm:grid-cols-2">
        <dt className="text-fg-secondary">Average monthly spending</dt>
        <dd><Money value={method.essential_average} /></dd>
        <dt className="text-fg-secondary">Monthly EMIs</dt>
        <dd><Money value={method.emi_total} /></dd>
        <dt className="text-fg-secondary">Computed target</dt>
        <dd><Money value={method.computed_target} /></dd>
        {method.override_target ? (
          <>
            <dt className="text-fg-secondary">Your override</dt>
            <dd><Money value={method.override_target} /></dd>
          </>
        ) : null}
      </dl>
      {method.unknown_inputs.length > 0 ? (
        <Alert tone="warning" title="Some inputs are Unknown">
          The target stays Unknown until they can be read.
        </Alert>
      ) : null}
      {canEdit ? (
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={async (e) => {
            e.preventDefault();
            await send("PATCH", `/goals/${method.goal_id}/emergency-fund`, {
              months_multiple: Number(months),
              override_target: override.trim() === "" ? null : override.trim(),
            });
          }}
        >
          <label className="text-sm">
            Months of cover
            <input className={FIELD} inputMode="numeric" value={months} onChange={(e) => setMonths(e.target.value)} />
          </label>
          <label className="text-sm">
            Override target (₹, optional)
            <input className={FIELD} inputMode="decimal" value={override} onChange={(e) => setOverride(e.target.value)} />
          </label>
          <button type="submit" className={BUTTON_PRIMARY}>Save emergency-fund settings</button>
        </form>
      ) : null}
      {problem ? <Alert tone="danger" title="Couldn't save that" live>{problem}</Alert> : null}
      <div className="space-y-2">
        <h3 className="font-medium">Month by month</h3>
        {snapshots.length === 0 ? (
          <p className="text-sm text-fg-secondary">The first month&apos;s snapshot is taken on the 1st.</p>
        ) : (
          <table className="w-full text-left text-sm">
            <caption className="sr-only">Computed emergency-fund target by month</caption>
            <thead>
              <tr className="border-b border-line-subtle">
                <th scope="col" className="py-2 pr-4 font-medium">Month</th>
                <th scope="col" className="py-2 pr-4 font-medium">Target</th>
                <th scope="col" className="py-2 font-medium">Change and why</th>
              </tr>
            </thead>
            <tbody>
              {snapshots.map((s) => (
                <tr key={s.month} className="border-b border-line-subtle align-top">
                  <th scope="row" className="py-2 pr-4 font-normal">{s.month}</th>
                  <td className="py-2 pr-4"><Money value={s.computed_target} /></td>
                  <td className="py-2">
                    {s.change ? <Money value={s.change} flow="in" /> : "First snapshot"}
                    {Object.entries(s.cause).map(([k, v]) => (
                      <span key={k} className="block text-fg-secondary">
                        {CAUSE_WORDS[k] ?? k}: <Money value={v} flow="in" />
                      </span>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </section>
  );
}
