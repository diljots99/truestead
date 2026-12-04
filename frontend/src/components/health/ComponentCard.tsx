import Link from "next/link";

import { GapLine } from "@/components/health/GapLine";
import { type Component, dateWords, metricWords, unknownWords } from "@/lib/health";

/** One part of the score: its measure, score and weight, or why it is unknown (never zero). */
export function ComponentCard({
  component: c,
  weakest = false,
}: {
  component: Component;
  weakest?: boolean;
}) {
  return (
    <section aria-label={c.title} className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
      <h2 className="font-medium">{c.title}</h2>
      {weakest ? <p className="text-sm font-medium">Weakest part right now</p> : null}
      {c.status === "known" ? (
        <>
          <p className="font-serif text-2xl font-semibold">{metricWords(c.metric, c.metric_unit)}</p>
          <p className="text-sm text-fg-secondary">
            Scores {c.score} of 100, counts for {c.effective_weight_pct ?? c.weight_pct}% of the total
            {c.contribution !== null ? `, adds ${c.contribution} points` : ""}.
          </p>
        </>
      ) : c.status === "unknown" ? (
        <>
          <p className="font-serif text-2xl font-semibold">Unknown</p>
          <p className="text-sm text-fg-secondary">{unknownWords(c.unknown_reason, c.unknown_message)}</p>
        </>
      ) : (
        <p className="text-sm text-fg-secondary">Not counted: its weight is 0%.</p>
      )}
      {c.is_stale ? (
        <p className="text-sm text-fg-secondary">
          Out of date:{" "}
          {c.stale_accounts
            .map((a) =>
              a.last_reconciled
                ? `${a.name} (checked ${dateWords(a.last_reconciled)})`
                : `${a.name} (never checked)`,
            )
            .join(", ")}
          .
        </p>
      ) : null}
      {c.notes.map((n) => (
        <p key={n} className="text-sm text-fg-secondary">
          {n}
        </p>
      ))}
      <GapLine gap={c.gap} />
      <Link
        className="text-sm text-fg-link underline hover:text-fg-link-hover"
        href={`/health-score/${c.key}`}
      >
        See how this is worked out<span className="sr-only">: {c.title}</span>
      </Link>
    </section>
  );
}
