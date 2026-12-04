import { OBJECTIVES, type Result } from "@/lib/optimizer";

/** Why this plan is suggested, and what it gives up against the best plan for each objective. */
export function TradeOffList({ result, nameOf }: { result: Result; nameOf: (strategyId: string) => string }) {
  const { proposal, trade_offs } = result;
  return (
    <section aria-labelledby="optimizer-tradeoffs" className="space-y-3">
      <h2 id="optimizer-tradeoffs" className="font-medium">
        Why this one, and what it gives up
      </h2>
      <ul className="list-disc space-y-1 pl-5 text-sm">
        {proposal.why.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
      {proposal.gives_up.length > 0 ? (
        <ul className="space-y-1 text-sm text-fg-secondary">
          {proposal.gives_up.map((g) => (
            <li key={g.objective}>
              {OBJECTIVES[g.objective]}: {nameOf(g.best_strategy_id)} does better ({g.gap}).
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-fg-secondary">It is the best on every objective you ranked.</p>
      )}
      {trade_offs.length > 0 ? (
        <ul className="list-disc space-y-1 pl-5 text-sm text-fg-secondary">
          {trade_offs.map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
