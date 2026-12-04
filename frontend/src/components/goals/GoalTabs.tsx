"use client";

import { ContributionTable } from "@/components/goals/ContributionTable";
import { EarmarkDialog } from "@/components/goals/EarmarkDialog";
import { EmergencyFundMethod, type EmergencyMethod, type Snapshot } from "@/components/goals/EmergencyFundMethod";
import { FactBadge } from "@/components/goals/FactBadge";
import { ProjectionCard } from "@/components/goals/ProjectionCard";
import { SourceTable } from "@/components/goals/SourceTable";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { Tabs } from "@/components/ui/Tabs";
import type { ApiMoney } from "@/lib/format/money";
import {
  type ContributionAverage,
  type ContributionMonth,
  type Goal,
  type Progress,
  type ProjectionSet,
  dateWords,
  percentWords,
} from "@/lib/goals";

export interface Outcome {
  kind: "spent" | "abandoned";
  saved: ApiMoney;
  target: ApiMoney | null;
  spent: ApiMoney | null;
  closed_on: string;
}

export interface GoalDetail {
  goal: Goal;
  progress: Progress | null;
  projection: ProjectionSet | null;
  contributions: { months: ContributionMonth[]; average: ContributionAverage } | null;
  emergency: { method: EmergencyMethod; snapshots: Snapshot[] } | null;
  outcome: Outcome | null;
}

function ProgressTab({ progress }: { progress: Progress }) {
  return (
    <div className="space-y-3">
      <p className="font-serif text-2xl font-semibold">
        <Money value={progress.counted} /> <span className="text-base font-normal text-fg-secondary">of </span>
        <Money value={progress.target.effective} />
      </p>
      <p className="flex flex-wrap items-center gap-2 text-sm">
        {percentWords(progress.percent)} <FactBadge status={progress.fact_status} />
        <span className="text-fg-secondary">as of {dateWords(progress.as_of)}</span>
      </p>
      {progress.target.inflation_note ? (
        <p className="text-sm text-fg-secondary">{progress.target.inflation_note}.</p>
      ) : null}
      {progress.target.kind === "fixed" ? <p className="text-sm text-fg-secondary">No inflation assumed.</p> : null}
      {progress.excludes_unknown_sources ? (
        <Alert tone="warning" title="This total leaves out money whose value is Unknown">
          The sources below say why. Nothing unknown is counted as ₹0.
        </Alert>
      ) : null}
      {progress.below_target_since_achievement ? (
        <Alert tone="info" title="Reached, and now below the target">
          This goal was reached on {progress.achieved_on ? dateWords(progress.achieved_on) : "an earlier day"}. The money has fallen
          since. It stays marked as reached.
        </Alert>
      ) : null}
    </div>
  );
}

/** The goal's views: progress (fact), sources, estimate, contributions, and its history. */
export function GoalTabs({ detail }: { detail: GoalDetail }) {
  const { goal, progress, projection, contributions, emergency, outcome } = detail;
  const tabs = [
    { id: "progress", label: "Progress" },
    { id: "sources", label: "Sources", count: progress?.sources.length },
    { id: "projection", label: "Estimate" },
    { id: "contributions", label: "Contributions" },
    ...(emergency ? [{ id: "emergency", label: "Emergency fund" }] : []),
    { id: "history", label: "History" },
  ];
  return (
    <Tabs
      label={`${goal.name} views`}
      tabs={tabs}
      render={(id) => {
        if (id === "progress") {
          return progress ? <ProgressTab progress={progress} /> : <Alert tone="danger" title="Couldn't load progress">Try again in a moment.</Alert>;
        }
        if (id === "sources") {
          return (
            <div className="space-y-3">
              <SourceTable sources={progress?.sources ?? []} />
              {goal.status === "active" ? (
                <p className="text-sm text-fg-secondary">
                  To link a whole account or holding, or earmark part of an account, use the account&apos;s page or the earmark
                  button on a source.
                </p>
              ) : null}
              {goal.status === "active" && progress?.sources[0]?.source_type === "account" ? (
                <EarmarkDialog goalId={goal.id} accountId={progress.sources[0].source_id} />
              ) : null}
            </div>
          );
        }
        if (id === "projection") {
          return projection ? <ProjectionCard set={projection} /> : <Alert tone="danger" title="Couldn't load the estimate">Try again in a moment.</Alert>;
        }
        if (id === "contributions") {
          return contributions ? (
            <ContributionTable months={contributions.months} average={contributions.average} ownRowsOnly={!goal.visible_progress} />
          ) : (
            <p className="text-sm text-fg-secondary">Contributions aren&apos;t available.</p>
          );
        }
        if (id === "emergency" && emergency) {
          return <EmergencyFundMethod method={emergency.method} snapshots={emergency.snapshots} canEdit={goal.status === "active"} />;
        }
        return outcome ? (
          <dl className="grid gap-2 text-sm sm:grid-cols-2">
            <dt className="text-fg-secondary">{outcome.kind === "spent" ? "Spent" : "Closed"} on</dt>
            <dd>{dateWords(outcome.closed_on)}</dd>
            <dt className="text-fg-secondary">Saved at the end</dt>
            <dd><Money value={outcome.saved} /></dd>
            <dt className="text-fg-secondary">Target</dt>
            <dd><Money value={outcome.target} /></dd>
            {outcome.spent ? (
              <>
                <dt className="text-fg-secondary">Spent</dt>
                <dd><Money value={outcome.spent} /></dd>
              </>
            ) : null}
          </dl>
        ) : (
          <p className="text-sm text-fg-secondary">
            {goal.achieved_on ? `Reached on ${dateWords(goal.achieved_on)}. ` : ""}A summary is kept here once the goal is closed.
          </p>
        );
      }}
    />
  );
}
