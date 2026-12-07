import type { Metadata } from "next";

import { GoalForm } from "@/components/goals/GoalForm";

export const metadata: Metadata = { title: "New goal" };

export default function NewGoalPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">New goal</h1>
      <GoalForm canCreateHousehold />
    </div>
  );
}
