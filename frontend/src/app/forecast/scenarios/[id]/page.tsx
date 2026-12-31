import type { Metadata } from "next";
import { Suspense } from "react";

import { OverrideForm } from "@/components/forecast/ForecastForms";
import { NoForecast } from "@/components/forecast/NoForecast";
import { ScenarioCompare } from "@/components/forecast/ScenarioCompare";
import { ScenarioCompareBody } from "@/components/plan/ForecastBodies";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Skeleton } from "@/components/ui/Skeleton";
import type { Comparison } from "@/lib/forecast";
import { forecastGet } from "@/lib/forecastApi";

export const metadata: Metadata = { title: "Compare a scenario" };

async function CompareView({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const comparison = await forecastGet<Comparison>(`/scenarios/${id}/comparison`);
  if (comparison === null) return <NoForecast />;
  if (await newDesignOn()) {
    return (
      <ScenarioCompareBody comparison={comparison}>
        <OverrideForm scenarioId={id} />
      </ScenarioCompareBody>
    );
  }
  return (
    <div className="space-y-6">
      <OverrideForm scenarioId={id} />
      <ScenarioCompare comparison={comparison} />
    </div>
  );
}

export default function ScenarioPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Compare a scenario</h1>
      <Suspense fallback={<Skeleton label="Loading the comparison" rows={4} />}>
        <CompareView params={params} />
      </Suspense>
    </div>
  );
}
