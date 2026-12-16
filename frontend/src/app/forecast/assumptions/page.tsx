import type { Metadata } from "next";
import { Suspense } from "react";

import { AssumptionsList } from "@/components/forecast/AssumptionsList";
import { NoForecast } from "@/components/forecast/NoForecast";
import { ProjectionLabel } from "@/components/forecast/ProjectionLabel";
import { SpendingEstimatesView } from "@/components/forecast/SpendingEstimatesView";
import { AssumptionsBody } from "@/components/plan/ForecastBodies";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Skeleton } from "@/components/ui/Skeleton";
import type { Assumption, SpendingEstimates } from "@/lib/forecast";
import { forecastGet } from "@/lib/forecastApi";

export const metadata: Metadata = { title: "What the forecast assumes" };

async function AssumptionsView() {
  const [body, spending] = await Promise.all([
    forecastGet<{ assumptions: Assumption[] }>("/assumptions"),
    forecastGet<SpendingEstimates>("/spending-estimates"),
  ]);
  if (body === null) return <NoForecast />;
  if (await newDesignOn()) {
    return (
      <AssumptionsBody assumptions={body.assumptions}>
        {spending ? <SpendingEstimatesView spending={spending} /> : null}
      </AssumptionsBody>
    );
  }
  return (
    <div className="space-y-4">
      <ProjectionLabel />
      <AssumptionsList assumptions={body.assumptions} />
      {spending ? <SpendingEstimatesView spending={spending} /> : null}
    </div>
  );
}

export default function AssumptionsPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">What the forecast assumes</h1>
      <Suspense fallback={<Skeleton label="Loading the assumptions" rows={5} />}>
        <AssumptionsView />
      </Suspense>
    </div>
  );
}
