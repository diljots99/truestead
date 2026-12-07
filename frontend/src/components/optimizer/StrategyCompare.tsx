"use client";

import { useState } from "react";

import { Money } from "@/components/Money";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { dateWords } from "@/lib/networth";
import { OBJECTIVES, type Objective, type Result, type Strategy } from "@/lib/optimizer";

function bestFor(result: Result, strategyId: string): Objective[] {
  return (Object.entries(result.best_by_objective) as [Objective, string][])
    .filter(([, id]) => id === strategyId)
    .map(([objective]) => objective);
}

/** The strategies side by side. The suggested one is labelled in words, and the best for each
 * objective is named, so no one signal rests on colour. */
export function StrategyCompare({ result }: { result: Result }) {
  const [all, setAll] = useState(false);
  const shown = result.strategies.filter(
    (s) => all || s.id === result.proposal.strategy_id || bestFor(result, s.id).length > 0,
  );
  return (
    <section aria-labelledby="optimizer-strategies" className="space-y-3">
      <h2 id="optimizer-strategies" className="font-medium">
        Ways to split it
      </h2>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Strategies compared</caption>
          <thead>
            <tr className="border-b border-line-default text-fg-secondary">
              <th scope="col" className="py-2 pr-3 font-medium">
                Way
              </th>
              <th scope="col" className="py-2 pr-3 font-medium">
                Interest saved
              </th>
              <th scope="col" className="py-2 pr-3 font-medium">
                Charges
              </th>
              <th scope="col" className="py-2 pr-3 font-medium">
                EMI freed a month
              </th>
              <th scope="col" className="py-2 pr-3 font-medium">
                Loans closed
              </th>
              <th scope="col" className="py-2 pr-3 font-medium">
                Debt-free
              </th>
              <th scope="col" className="py-2 font-medium">
                Cash kept
              </th>
            </tr>
          </thead>
          <tbody>
            {shown.map((s: Strategy) => {
              const best = bestFor(result, s.id);
              return (
                <tr key={s.id} className="border-b border-line-default align-top">
                  <th scope="row" className="py-2 pr-3 font-medium">
                    {s.name}
                    {s.id === result.proposal.strategy_id ? (
                      <span className="block text-xs font-normal">Suggested</span>
                    ) : null}
                    {best.length > 0 ? (
                      <span className="block text-xs font-normal text-fg-secondary">
                        Best for {best.map((o) => OBJECTIVES[o].toLowerCase()).join(", ")}
                      </span>
                    ) : null}
                  </th>
                  <td className="py-2 pr-3">
                    <Money value={s.totals.interest_saved} />
                  </td>
                  <td className="py-2 pr-3">
                    <Money value={s.totals.charges} />
                  </td>
                  <td className="py-2 pr-3">
                    <Money value={s.totals.emi_freed_monthly} />
                    {s.totals.emi_freed_from ? (
                      <span className="block text-xs text-fg-secondary">
                        from {dateWords(s.totals.emi_freed_from)}
                      </span>
                    ) : null}
                  </td>
                  <td className="py-2 pr-3 tabular">{s.totals.loans_closed.length}</td>
                  <td className="py-2 pr-3">
                    {s.totals.debt_free_date ? dateWords(s.totals.debt_free_date) : "Not in this plan"}
                  </td>
                  <td className="py-2">
                    <Money value={s.totals.liquidity_kept} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {result.strategies.length > shown.length || all ? (
        <button type="button" className={BUTTON_SECONDARY} onClick={() => setAll(!all)}>
          {all ? "Show fewer ways" : `Show all ${result.strategies.length} ways`}
        </button>
      ) : null}
    </section>
  );
}
