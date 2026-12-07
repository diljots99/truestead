import Link from "next/link";

import { FactBadge } from "@/components/goals/FactBadge";
import { Money } from "@/components/Money";
import { type Goal, barWidth, dateWords, percentWords, standingWords } from "@/lib/goals";

export type GoalProgressState = "default" | "loading" | "error" | "empty" | "disabled";

const CARD =
  "block space-y-2 rounded-card border border-line-subtle bg-surface p-4 hover:bg-surface-raised " +
  "focus-visible:outline-2 focus-visible:outline-line-focus active:bg-surface-sunken";

/**
 * One goal's progress: a fact (money counted so far, percent text) beside a labelled estimate.
 * States: default, hover, focus-visible, active (card classes), disabled (closed goals), loading,
 * error and empty (no money linked). The percent is always written, never colour or bar alone.
 */
export function GoalProgress({ goal, state = "default" }: { goal: Goal; state?: GoalProgressState }) {
  if (state === "loading") {
    return (
      <div aria-busy="true" className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
        <span className="sr-only">Loading {goal.name}</span>
        <div aria-hidden="true" className="h-5 w-1/2 rounded-control bg-surface-sunken motion-safe:animate-pulse" />
        <div aria-hidden="true" className="h-3 rounded-control bg-surface-sunken motion-safe:animate-pulse" />
      </div>
    );
  }
  if (state === "error") {
    return (
      <div role="alert" className="rounded-card border border-danger-border bg-danger-bg p-4 text-sm text-danger-fg">
        We couldn&apos;t load {goal.name}. Check your connection and reload the page.
      </div>
    );
  }
  const summary = goal.progress_summary;
  const closed = state === "disabled" || goal.status !== "active";
  const body = (
    <>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="font-medium">{goal.name}</h3>
        {goal.status === "achieved" ? <span className="text-sm font-medium">Reached</span> : null}
        {goal.status === "spent" || goal.status === "abandoned" ? (
          <span className="text-sm text-fg-secondary">
            {goal.status === "spent" ? "Spent" : "Closed"}
            {goal.closed_on ? ` on ${dateWords(goal.closed_on)}` : ""}
          </span>
        ) : null}
      </div>
      {!goal.visible_progress || !summary ? (
        <p className="text-sm text-fg-secondary">Only your own contributions to this goal are shown.</p>
      ) : state === "empty" || summary.no_money_linked ? (
        <p className="text-sm text-fg-secondary">No money linked yet. Link an account to start.</p>
      ) : (
        <>
          <p className="font-serif text-xl font-semibold">
            <Money value={summary.counted} /> <span className="text-sm font-normal text-fg-secondary">of </span>
            <Money value={goal.effective_target} />
          </p>
          <div
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={barWidth(summary.percent)}
            aria-label={`${goal.name} progress`}
            className="h-2 rounded-control bg-surface-sunken"
          >
            <div className="h-2 rounded-control bg-action-primary" style={{ width: `${barWidth(summary.percent)}%` }} />
          </div>
          <p className="text-sm">{percentWords(summary.percent)}</p>
          <p className="flex flex-wrap items-center gap-2 text-sm text-fg-secondary">
            <FactBadge status={summary.fact_status} />
            {summary.has_unknown_sources ? <span>Leaves out sources whose value is Unknown.</span> : null}
            {summary.over_earmarked ? <span>Some earmarks are more than the account holds.</span> : null}
          </p>
          {goal.status_estimate ? (
            <p className="text-sm text-fg-secondary">
              <span className="font-medium">Estimate:</span> {standingWords(goal.status_estimate.status)}
              {goal.target_date ? `, target ${dateWords(goal.target_date)}` : ""}
            </p>
          ) : null}
        </>
      )}
    </>
  );
  if (closed) {
    return (
      <section aria-label={goal.name} className="space-y-2 rounded-card border border-line-subtle bg-surface-sunken p-4">
        {body}
        <Link className="text-sm text-fg-link underline" href={`/goals/${goal.id}`}>
          Open {goal.name}
        </Link>
      </section>
    );
  }
  return (
    <Link href={`/goals/${goal.id}`} className={CARD}>
      {body}
    </Link>
  );
}
