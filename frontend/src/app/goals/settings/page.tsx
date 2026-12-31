import type { Metadata } from "next";
import { Suspense } from "react";

import { type RateSettings, RatesForm } from "@/components/goals/RatesForm";
import { BackLink } from "@/components/plan/PlanParts";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";

export const metadata: Metadata = { title: "Growth assumptions" };

async function View({ newDesign }: { newDesign: boolean }) {
  const settings = await serverGet<RateSettings>("/goals/rate-assumptions");
  if (!settings) {
    return (
      <Alert tone="danger" title="Couldn't load the assumptions">
        Try again in a moment.
      </Alert>
    );
  }
  return <RatesForm settings={settings} canEdit newDesign={newDesign} />;
}

export default async function GoalSettingsPage() {
  const newDesign = await newDesignOn();
  return (
    <div className="space-y-4">
      {newDesign ? <BackLink href="/goals">Goals</BackLink> : null}
      <h1 className="font-serif text-3xl font-semibold">Growth assumptions</h1>
      <Suspense fallback={<Skeleton label="Loading the assumptions" rows={4} />}>
        <View newDesign={newDesign} />
      </Suspense>
    </div>
  );
}
