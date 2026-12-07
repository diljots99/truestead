import type { Metadata } from "next";
import { Suspense } from "react";

import { type RateSettings, RatesForm } from "@/components/goals/RatesForm";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";

export const metadata: Metadata = { title: "Growth assumptions" };

async function View() {
  const settings = await serverGet<RateSettings>("/goals/rate-assumptions");
  if (!settings) {
    return (
      <Alert tone="danger" title="Couldn't load the assumptions">
        Try again in a moment.
      </Alert>
    );
  }
  return <RatesForm settings={settings} canEdit />;
}

export default function GoalSettingsPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Growth assumptions</h1>
      <Suspense fallback={<Skeleton label="Loading the assumptions" rows={4} />}>
        <View />
      </Suspense>
    </div>
  );
}
