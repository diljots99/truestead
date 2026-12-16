import type { Metadata } from "next";

import { GoalForm } from "@/components/goals/GoalForm";
import { BackLink } from "@/components/plan/PlanParts";
import { ProtoCard } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "New goal" };

export default async function NewGoalPage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <BackLink href="/goals">Goals</BackLink>
        <h1 className="font-serif text-3xl font-semibold">New goal</h1>
        <ProtoCard title="Name it, set a target and a date">
          <GoalForm canCreateHousehold />
        </ProtoCard>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">New goal</h1>
      <GoalForm canCreateHousehold />
    </div>
  );
}
