import type { Metadata } from "next";
import { Suspense } from "react";

import { ChartsView } from "@/app/net-worth/ChartsView";
import { ChangeExplanation } from "@/components/networth/ChangeExplanation";
import { TrendChart } from "@/components/networth/TrendChart";
import { Skeleton } from "@/components/ui/Skeleton";
import { type Explanation, explanationRange, type History } from "@/lib/networth";
import { Controls, type SearchParams, chosenFrom, dashboardGet } from "@/lib/networthApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Net worth over time" };

async function View({ searchParams }: { searchParams: SearchParams }) {
  const chosen = await chosenFrom(searchParams);
  const [history, controls] = await Promise.all([
    dashboardGet<History>("/history", chosen, "granularity=month&mark_viewed=true"),
    Controls({ path: "/net-worth/history", chosen }),
  ]);
  // The endpoint needs the period, which is the one the chart shows.
  const range = explanationRange(history);
  const explanation = range
    ? await dashboardGet<Explanation>("/history/explanation", chosen, `period_start=${range.from}&period_end=${range.to}`)
    : null;
  return (
    <div className="space-y-6">
      {controls}
      <TrendChart history={history} />
      {explanation ? <ChangeExplanation explanation={explanation} /> : null}
    </div>
  );
}

export default async function HistoryPage({ searchParams }: { searchParams: SearchParams }) {
  if (await newDesignOn()) {
    return (
      <Suspense fallback={<Skeleton label="Loading the history" rows={4} />}>
        <ChartsView searchParams={searchParams} path="/net-worth/history" />
      </Suspense>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Net worth over time</h1>
      <Suspense fallback={<Skeleton label="Loading the history" rows={4} />}>
        <View searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
