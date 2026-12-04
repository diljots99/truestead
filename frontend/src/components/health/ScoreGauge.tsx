import { Skeleton } from "@/components/ui/Skeleton";
import { Alert } from "@/components/ui/Alert";
import { type Score, bandLabel } from "@/lib/health";

interface Props {
  score: Score | null;
  loading?: boolean;
}

const R = 54;
const CIRCUMFERENCE = 2 * Math.PI * R;

/** The overall score as a ring with the number and its band written in text. Loading, failed,
 * no-score, partial and complete states each say what they are in words. */
export function ScoreGauge({ score, loading = false }: Props) {
  if (loading) return <Skeleton label="Loading your score" rows={2} />;
  if (score === null) {
    return (
      <Alert tone="danger" title="Couldn't load your score">
        Try again in a moment.
      </Alert>
    );
  }
  if (score.status === "none" || score.score_display === null) {
    return (
      <section
        aria-label="Financial health score"
        className="space-y-2 rounded-card border border-line-subtle bg-surface p-4"
      >
        <h2 className="text-sm font-medium text-fg-secondary">Financial health score</h2>
        <p className="font-serif text-3xl font-semibold">No score yet</p>
        <p className="text-sm text-fg-secondary">{score.completeness_label}</p>
      </section>
    );
  }
  const filled = (score.score_display / 100) * CIRCUMFERENCE;
  return (
    <section
      aria-label="Financial health score"
      className="flex items-center gap-4 rounded-card border border-line-subtle bg-surface p-4"
    >
      <svg
        viewBox="0 0 120 120"
        role="img"
        aria-label={`${score.score_display} out of 100`}
        className="size-28 shrink-0"
      >
        <circle cx="60" cy="60" r={R} fill="none" strokeWidth="10" className="stroke-line-subtle" />
        <circle
          cx="60"
          cy="60"
          r={R}
          fill="none"
          strokeWidth="10"
          strokeDasharray={`${filled} ${CIRCUMFERENCE}`}
          transform="rotate(-90 60 60)"
          className="stroke-series-1"
        />
      </svg>
      <div className="space-y-1">
        <h2 className="text-sm font-medium text-fg-secondary">Financial health score</h2>
        <p className="font-serif text-3xl font-semibold">
          {score.score_display} <span className="text-base font-normal text-fg-secondary">out of 100</span>
        </p>
        <p className="text-sm font-medium">{bandLabel(score.score_display)}</p>
        <p className="text-sm text-fg-secondary">{score.completeness_label}</p>
        {score.is_month_to_date ? <p className="text-sm text-fg-secondary">This month so far.</p> : null}
        {score.facts_changed ? (
          <p className="text-sm text-fg-secondary">Some recorded facts changed after this month ended.</p>
        ) : null}
      </div>
    </section>
  );
}
