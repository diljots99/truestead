import { AssumptionsList } from "@/components/goals/AssumptionsList";
import { Money } from "@/components/Money";
import { type ProjectionSet, basisWords, runWords, standingWords } from "@/lib/goals";

/** An estimate, visually apart from facts: dashed border and an "Estimate" label throughout. */
export function ProjectionCard({ set }: { set: ProjectionSet }) {
  return (
    <section aria-label="Estimate" className="space-y-4 rounded-card border border-dashed border-line-input bg-surface p-4">
      <p className="text-sm font-medium">
        Estimate: {standingWords(set.status.status)}
      </p>
      {set.projections.length === 0 ? (
        <p className="text-sm text-fg-secondary">
          {set.not_projectable_reason === "needs_two_months_history"
            ? "There isn't enough history yet to estimate when this will be reached. Plan a monthly amount, or give it two months."
            : "Nothing to estimate yet."}
        </p>
      ) : (
        set.projections.map((p) => (
          <div key={p.basis} className="space-y-1">
            <h3 className="font-medium">{basisWords(p.basis)}</h3>
            <p className="text-sm">With growth: {runWords(p.with_assumptions)}</p>
            <p className="text-sm">Without growth: {runWords(p.no_growth)}</p>
            <AssumptionsList assumptions={p.assumptions} />
          </div>
        ))
      )}
      <div className="space-y-1">
        <h3 className="font-medium">To reach the target by its date</h3>
        {set.required.with_assumptions ? (
          <p className="text-sm">
            About <Money value={set.required.with_assumptions} /> a month with growth, or{" "}
            <Money value={set.required.no_growth} /> a month with none. Still to save: <Money value={set.required.remaining} />.
          </p>
        ) : (
          <p className="text-sm text-fg-secondary">
            No monthly amount can be worked out: the goal has no future target date, or the target isn&apos;t known.
          </p>
        )}
        <AssumptionsList assumptions={set.required.assumptions} />
      </div>
    </section>
  );
}
