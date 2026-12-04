"use client";

import { Money } from "@/components/Money";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { type SpendingEstimates } from "@/lib/forecast";
import { dateWords } from "@/lib/networth";
import { useSend } from "@/lib/useSend";

/** How everyday spending is estimated, and the one-off items left out (each can be counted back in). */
export function SpendingEstimatesView({ spending }: { spending: SpendingEstimates }) {
  const { send, problem } = useSend();
  if (spending.estimates.length === 0) {
    return (
      <p className="text-sm text-fg-secondary">There is not enough spending history to estimate from yet.</p>
    );
  }
  return (
    <section className="space-y-4">
      <p className="text-sm text-fg-secondary">
        {spending.method}. Based on {spending.months_used} months.
      </p>
      <ul className="space-y-1 text-sm">
        {spending.estimates.map((e) => (
          <li key={`${e.category_id}-${e.funding}`}>
            {e.funding === "card" ? "On a card" : "From your accounts"}: typically{" "}
            <Money value={e.typical_monthly} />a month, from <Money value={e.low_monthly} /> to{" "}
            <Money value={e.high_monthly} />.
          </li>
        ))}
      </ul>
      {spending.outliers.length > 0 ? (
        <div className="space-y-2">
          <h2 className="font-medium">One-off items</h2>
          <ul className="space-y-2 text-sm">
            {spending.outliers.map((o) => (
              <li key={o.entry_id} className="flex flex-wrap items-center gap-3">
                <span>
                  {dateWords(o.date)}: <Money value={o.amount} /> is {o.included ? "counted" : "left out"}
                </span>
                <button
                  type="button"
                  className={BUTTON_SECONDARY}
                  onClick={() =>
                    send("PUT", `/forecast/outliers/${o.entry_id}/decision`, { include: !o.included })
                  }
                >
                  {o.included ? "Leave it out" : "Count it"}
                </button>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {problem ? (
        <p role="alert" className="text-sm text-danger-fg">
          {problem}
        </p>
      ) : null}
    </section>
  );
}
