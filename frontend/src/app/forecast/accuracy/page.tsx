import type { Metadata } from "next";
import { Suspense } from "react";

import { AccuracySummary } from "@/components/forecast/AccuracySummary";
import { AccuracyBody } from "@/components/plan/ForecastBodies";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { Accuracy, AccuracyRecord } from "@/lib/forecast";
import { forecastGet } from "@/lib/forecastApi";

export const metadata: Metadata = { title: "How accurate the forecast has been" };

async function AccuracyView() {
  const [summary, records] = await Promise.all([
    forecastGet<Accuracy>("/accuracy"),
    forecastGet<{ results: AccuracyRecord[] }>("/accuracy/records"),
  ]);
  if (summary === null) {
    return (
      <Alert tone="danger" title="Couldn't load the accuracy figures">
        Try again in a moment.
      </Alert>
    );
  }
  if (await newDesignOn()) return <AccuracyBody summary={summary} records={records?.results ?? []} />;
  return <AccuracySummary summary={summary} records={records?.results ?? []} />;
}

export default function AccuracyPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">How accurate the forecast has been</h1>
      <Suspense fallback={<Skeleton label="Loading accuracy" rows={3} />}>
        <AccuracyView />
      </Suspense>
    </div>
  );
}
