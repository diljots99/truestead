"use client";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { monthWords } from "@/lib/networth";
import { OPTION_WORDS, PROGRESS_WORDS, type Plan } from "@/lib/optimizer";
import { useSend } from "@/lib/useSend";

const STATUS_WORDS = { active: "In progress", completed: "Finished", abandoned: "Stopped" } as const;

/** A saved prepayment plan with how far you are, worked out from the prepayments you have recorded.
 * Nothing here pays anything: you make each prepayment with your lender, then record it. */
export function PlanView({ plan, nameOf }: { plan: Plan; nameOf: (loanId: string) => string }) {
  const { send, problem } = useSend();
  return (
    <section aria-labelledby="optimizer-plan" className="space-y-4">
      <div className="flex flex-wrap items-baseline gap-3">
        <h2 id="optimizer-plan" className="font-serif text-2xl font-semibold">
          {plan.name}
        </h2>
        <span className="text-sm text-fg-secondary">{STATUS_WORDS[plan.status]}</span>
      </div>
      {plan.monthly_extra ? (
        <p className="text-sm">
          Extra each month: <Money value={plan.monthly_extra} />.{" "}
          {plan.remind ? "You will get a reminder each month." : "Reminders are off."}
        </p>
      ) : null}
      <ul className="space-y-2">
        {plan.items.map((item) => (
          <li key={item.id} className="space-y-1 rounded-control border border-line-default p-3 text-sm">
            <p className="font-medium">{nameOf(item.loan_id)}</p>
            <p>
              Planned: <Money value={item.planned_amount} />
              {item.planned_month ? ` in ${monthWords(item.planned_month.slice(0, 7))}` : ""}.{" "}
              {OPTION_WORDS[item.option]}.
            </p>
            <p>
              {PROGRESS_WORDS[item.progress.status]}. Recorded so far:{" "}
              <Money value={item.progress.recorded_amount} />.
            </p>
          </li>
        ))}
      </ul>
      {plan.note ? <p className="text-sm text-fg-secondary">{plan.note}</p> : null}
      <Alert tone="info" title="Make prepayments with your lender">
        {plan.disclaimer} Record each one on the loan, and this page keeps up.
      </Alert>
      {plan.status === "active" ? (
        <div className="space-y-2">
          <button
            type="button"
            className={BUTTON_SECONDARY}
            onClick={() => send("PATCH", `/optimizer/plans/${plan.id}`, { status: "abandoned" })}
          >
            Stop this plan
          </button>
          {problem ? (
            <p role="alert" className="text-sm text-danger-fg">
              {problem}
            </p>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
