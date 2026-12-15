import type { Metadata } from "next";
import { Suspense } from "react";

import { CloseGoal } from "@/components/goals/CloseGoal";
import { type GoalDetail, GoalTabs, type Outcome } from "@/components/goals/GoalTabs";
import type { EmergencyMethod, Snapshot } from "@/components/goals/EmergencyFundMethod";
import { GoalDetailHead } from "@/components/plan/GoalDetailHead";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import type { ContributionAverage, ContributionMonth, Goal, Progress, ProjectionSet } from "@/lib/goals";

export const metadata: Metadata = { title: "Goal" };

async function View({ id, newDesign }: { id: string; newDesign: boolean }) {
  const goal = await serverGet<Goal>(`/goals/${id}`);
  if (!goal) {
    return (
      <Alert tone="danger" title="We couldn't find that goal">
        It may have been removed, or it isn&apos;t shared with you.
      </Alert>
    );
  }
  const full = goal.visible_progress;
  const closed = goal.status === "spent" || goal.status === "abandoned";
  const [progress, projection, contributions, method, snaps, outcome] = await Promise.all([
    full ? serverGet<Progress>(`/goals/${id}/progress`) : null,
    full ? serverGet<ProjectionSet>(`/goals/${id}/projection`) : null,
    serverGet<{ months: ContributionMonth[]; average: ContributionAverage }>(`/goals/${id}/contributions`),
    goal.type === "emergency_fund" && full ? serverGet<EmergencyMethod>(`/goals/${id}/emergency-fund`) : null,
    goal.type === "emergency_fund" && full
      ? serverGet<{ items: Snapshot[] }>(`/goals/${id}/emergency-fund/snapshots`)
      : null,
    closed ? serverGet<Outcome>(`/goals/${id}/outcome`) : null,
  ]);
  const detail: GoalDetail = {
    goal,
    progress,
    projection,
    contributions,
    emergency: method ? { method, snapshots: snaps?.items ?? [] } : null,
    outcome,
  };
  return (
    <div className="space-y-6">
      {newDesign ? <GoalDetailHead goal={goal} progress={progress} /> : null}
      <GoalTabs detail={detail} />
      {goal.status === "active" || goal.status === "achieved" ? (
        <CloseGoal goalId={id} today={new Date().toISOString().slice(0, 10)} />
      ) : null}
    </div>
  );
}

export default async function GoalPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const newDesign = await newDesignOn();
  return (
    <div className="space-y-4">
      <h1 className={newDesign ? "sr-only" : "font-serif text-3xl font-semibold"}>Goal</h1>
      <Suspense fallback={<Skeleton label="Loading the goal" rows={4} />}>
        <View id={id} newDesign={newDesign} />
      </Suspense>
    </div>
  );
}
