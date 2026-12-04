"use client";

import { useEffect, useRef, useState } from "react";

import { Money } from "@/components/Money";
import { FIELD } from "@/components/ui/field";
import { dateWords } from "@/lib/networth";
import {
  type AdjustmentRow,
  type LoanCost,
  OPTION_WORDS,
  type Option,
  type Result,
  type Strategy,
  overrideBody,
  typedTotal,
} from "@/lib/optimizer";

export const DEBOUNCE_MS = 300;

interface Props {
  costs: LoanCost[];
  start: Strategy;
  /** Asks for a fresh evaluation of the adjusted amounts. */
  evaluate: (override: NonNullable<ReturnType<typeof overrideBody>>) => Promise<Result | null>;
}

/** Change how much goes to each loan and see the result straight away. Each loan shows both
 * ways of using a prepayment (keep the EMI, or keep the end date) with what each does. */
export function AllocationEditor({ costs, start, evaluate }: Props) {
  const [rows, setRows] = useState<AdjustmentRow[]>(() =>
    costs.map((c) => {
      const given = start.allocations.find((a) => a.loan_id === c.loan_id);
      return {
        loanId: c.loan_id,
        amountText: given ? given.amount.amount : "",
        option: given && given.option !== "not_applicable" ? given.option : "reduce_tenure",
      };
    }),
  );
  const [adjusted, setAdjusted] = useState<Strategy | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const first = useRef(true);

  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    const body = overrideBody(rows);
    if (body === null) {
      return;
    }
    const timer = setTimeout(async () => {
      const result = await evaluate(body);
      setProblem(result === null ? "Couldn't work that out. Check the amounts and try again." : null);
      setAdjusted(result?.strategies.find((s) => s.id === "adjusted") ?? null);
    }, DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [rows, evaluate]);

  const invalid = overrideBody(rows) === null;
  const shown = adjusted ?? start;

  function edit(index: number, patch: Partial<AdjustmentRow>) {
    setRows(rows.map((r, i) => (i === index ? { ...r, ...patch } : r)));
  }

  return (
    <section aria-labelledby="optimizer-adjust" className="space-y-3">
      <h2 id="optimizer-adjust" className="font-medium">
        Adjust it yourself
      </h2>
      <p className="text-sm text-fg-secondary">Typed so far: {typedTotal(rows)} rupees.</p>
      <ul className="space-y-3">
        {costs.map((c, i) => {
          const allocation = shown.allocations.find((a) => a.loan_id === c.loan_id);
          return (
            <li key={c.loan_id} className="space-y-2 rounded-control border border-line-default p-3">
              <div className="flex flex-wrap items-end gap-3">
                <p className="min-w-40 flex-1 font-medium">{c.label}</p>
                <label className="text-sm">
                  <span className="block text-fg-secondary">Amount to prepay</span>
                  <input
                    className={`${FIELD} w-40`}
                    inputMode="decimal"
                    value={rows[i].amountText}
                    onChange={(e) => edit(i, { amountText: e.target.value })}
                  />
                </label>
                <label className="text-sm">
                  <span className="block text-fg-secondary">How to use it</span>
                  <select
                    className={FIELD}
                    value={rows[i].option}
                    onChange={(e) => edit(i, { option: e.target.value as Option })}
                  >
                    <option value="reduce_tenure">{OPTION_WORDS.reduce_tenure}</option>
                    <option value="reduce_emi">{OPTION_WORDS.reduce_emi}</option>
                  </select>
                </label>
              </div>
              {allocation ? (
                <ul className="space-y-1 text-sm text-fg-secondary">
                  {allocation.options.map((o) => (
                    <li key={o.option}>
                      {OPTION_WORDS[o.option]}: saves <Money value={o.interest_saved} />, EMI{" "}
                      <Money value={o.new_emi} />
                      {o.new_payoff_date ? `, ends ${dateWords(o.new_payoff_date)}` : ""}.
                    </li>
                  ))}
                </ul>
              ) : null}
            </li>
          );
        })}
      </ul>
      {invalid ? (
        <p role="alert" className="text-sm text-danger-fg">
          Amounts are rupees, like 50,000 or 1,25,000.50.
        </p>
      ) : null}
      {problem ? (
        <p role="alert" className="text-sm text-danger-fg">
          {problem}
        </p>
      ) : null}
      <p aria-live="polite" className="text-sm">
        Interest saved with these amounts: <Money value={shown.totals.interest_saved} />. Not placed:{" "}
        <Money value={shown.unallocated} />.
      </p>
    </section>
  );
}
