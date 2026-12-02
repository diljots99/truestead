import { FactStatusBadge } from "@/components/ledger/FactStatusBadge";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { type EmiPlanView, factWord } from "@/lib/cards";

const STATE_WORDS: Record<string, string> = {
  active: "Active",
  pre_closed: "Being pre-closed",
  completed: "Finished",
};

/** One EMI plan: both principal figures when the issuer's differs from ours, never merged silently. */
export function EmiPlanCard({ plan }: { plan: EmiPlanView }) {
  return (
    <section
      aria-label={`EMI of ${plan.principal.amount}`}
      className="space-y-3 rounded-card border border-line-default bg-surface p-4"
    >
      <header className="flex flex-wrap items-center gap-2">
        <h3 className="text-lg font-semibold">
          EMI on <Money value={plan.principal} />
        </h3>
        <span className="text-sm text-fg-secondary">{STATE_WORDS[plan.state] ?? plan.state}</span>
      </header>
      <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-fg-secondary">Principal not yet billed</dt>
          <dd className="flex items-center gap-2">
            <Money value={plan.remaining_principal} />
            <FactStatusBadge status={factWord(plan.remaining_principal_status)} />
          </dd>
        </div>
        <div>
          <dt className="text-fg-secondary">Monthly instalment</dt>
          <dd>
            <Money value={plan.instalment_amount} />
          </dd>
        </div>
        <div>
          <dt className="text-fg-secondary">Instalments billed</dt>
          <dd>
            {plan.instalments_billed}
            {plan.instalments_remaining === null
              ? ""
              : ` of ${plan.instalments_billed + plan.instalments_remaining}`}
          </dd>
        </div>
        <div>
          <dt className="text-fg-secondary">Interest rate a year</dt>
          <dd>{plan.annual_rate === null ? "Unknown" : `${plan.annual_rate}%`}</dd>
        </div>
      </dl>
      {plan.principal_mismatch ? (
        <Alert tone="warning" title="The issuer's figure differs from the plan">
          <p>
            The statement says <Money value={plan.principal_mismatch.issuer} /> is left. The plan works out{" "}
            <Money value={plan.principal_mismatch.computed} />. We show the issuer&apos;s figure and have not
            changed the plan.
          </p>
        </Alert>
      ) : null}
    </section>
  );
}
