import type { Metadata } from "next";
import { Suspense } from "react";

import { ChangeExplanation } from "@/components/networth/ChangeExplanation";
import { TrendChart } from "@/components/networth/TrendChart";
import { Skeleton } from "@/components/ui/Skeleton";
import type { Explanation, History } from "@/lib/networth";
import { Controls, type SearchParams, chosenFrom, dashboardGet } from "@/lib/networthApi";

export const metadata: Metadata = { title: "Net worth over time" };

async function View({ searchParams }: { searchParams: SearchParams }) {
  const chosen = await chosenFrom(searchParams);
  const [history, explanation, controls] = await Promise.all([
    dashboardGet<History>("/history", chosen, "granularity=month&mark_viewed=true"),
    dashboardGet<Explanation>("/history/explanation", chosen),
    Controls({ path: "/net-worth/history", chosen }),
  ]);
  return (
    <div className="space-y-6">
      {controls}
      <TrendChart history={history} />
      {explanation ? <ChangeExplanation explanation={explanation} /> : null}
    </div>
  );
}

export default function HistoryPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Net worth over time</h1>
      <Suspense fallback={<Skeleton label="Loading the history" rows={4} />}>
        <View searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
