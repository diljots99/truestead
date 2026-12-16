import Link from "next/link";

import { Money } from "@/components/Money";
import { OverviewHeader, type Overview } from "@/components/goals/OverviewHeader";
import { ReorderList } from "@/components/goals/ReorderList";
import { EstimateChip, PlanToolbar, ProtoBar } from "@/components/plan/PlanParts";
import { EmptyState } from "@/components/ui/EmptyState";
import { LinkButton, SectionCard } from "@/components/ui/Page";
import { type Goal, barWidth, dateWords, standingWords } from "@/lib/goals";

/** One goal as the prototype shows it: name, money saved, "of target by date", a bar, percent saved. */
export function GoalCard({ goal }: { goal: Goal }) {
  const s = goal.progress_summary;
  const shown = goal.visible_progress && s && !s.no_money_linked;
  return (
    <section aria-label={goal.name} className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
      <h2 className="text-base font-semibold">{goal.name}</h2>
      {shown ? (
        <>
          <p className="text-2xl font-semibold tabular">
            <Money value={s.counted} />
          </p>
          <p className="text-sm text-fg-secondary">
            of <Money value={goal.effective_target} />
            {goal.target_date ? ` by ${dateWords(goal.target_date)}` : ""}
          </p>
          <ProtoBar percent={barWidth(s.percent)} label={`${goal.name}: ${s.percent ?? 0}% saved`} />
          <p>{s.percent === null ? "No target amount yet" : `${Math.round(Number(s.percent))}% saved`}</p>
          {goal.status_estimate ? (
            <p className="flex flex-wrap items-center gap-2 text-sm text-fg-secondary">
              <EstimateChip />
              {standingWords(goal.status_estimate.status)}
            </p>
          ) : null}
        </>
      ) : (
        <p className="text-sm text-fg-secondary">
          {goal.visible_progress ? "No money linked yet. Open the goal to link an account." : "Only your own contributions to this goal are shown."}
        </p>
      )}
      {goal.status !== "active" ? (
        <p className="text-sm text-fg-secondary">
          {goal.status === "achieved" ? "Reached" : goal.status === "spent" ? "Spent" : "Closed"}
          {goal.closed_on ? ` on ${dateWords(goal.closed_on)}` : ""}
        </p>
      ) : null}
      <Link
        href={`/goals/${goal.id}`}
        className="inline-flex min-h-9 items-center rounded-control border border-line-input px-3 text-sm font-medium hover:bg-surface-sunken"
      >
        Add money<span className="sr-only"> to {goal.name}</span>
      </Link>
    </section>
  );
}

/** The goals list (new design): actions, the all-goals estimate, a card per goal, then the order. */
export function GoalsBody({ goals, overview }: { goals: Goal[]; overview: Overview | null }) {
  return (
    <div className="space-y-4">
      <PlanToolbar>
        <LinkButton href="/goals/new" primary>
          New goal
        </LinkButton>
        <LinkButton href="/goals/settings">Growth assumptions</LinkButton>
      </PlanToolbar>
      {overview ? <OverviewHeader overview={overview} /> : null}
      {goals.length === 0 ? (
        <EmptyState
          title="No goals yet"
          body="A goal is a target amount and a date, backed by money you already track."
          action={<LinkButton href="/goals/new">Start a goal</LinkButton>}
        />
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2">
            {goals.map((g) => (
              <GoalCard key={g.id} goal={g} />
            ))}
          </div>
          {goals.length > 1 ? (
            <SectionCard title="Order of goals">
              <p className="text-sm text-fg-secondary">The first goal gets money first.</p>
              <ReorderList goals={goals} canReorder bare />
            </SectionCard>
          ) : null}
        </>
      )}
    </div>
  );
}
