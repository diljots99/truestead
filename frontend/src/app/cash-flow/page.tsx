import type { Metadata } from "next";
import { Suspense } from "react";

import { CashFlowView } from "@/components/networth/CashFlowView";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { type CashFlowSeries, rateWords } from "@/lib/networth";
import { Controls, type SearchParams, chosenFrom, dashboardGet } from "@/lib/networthApi";

export const metadata: Metadata = { title: "What you saved" };

async function View({ searchParams }: { searchParams: SearchParams }) {
  const chosen = await chosenFrom(searchParams);
  const [series, controls] = await Promise.all([
    dashboardGet<CashFlowSeries>("/cash-flow", chosen),
    Controls({ path: "/cash-flow", chosen }),
  ]);
  return (
    <div className="space-y-6">
      {controls}
      {series ? (
        <>
          <p className="text-sm text-fg-secondary">
            Average savings rate over full months: {rateWords(series.average_savings_rate)}
          </p>
          <div className="grid gap-3 lg:grid-cols-2">
            {[...series.months].reverse().map((m) => (
              <CashFlowView key={m.month} flow={m} />
            ))}
          </div>
        </>
      ) : (
        <Alert tone="danger" title="Couldn't load what you saved">
          Try again in a moment.
        </Alert>
      )}
    </div>
  );
}

export default function CashFlowPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">What you saved</h1>
      <Suspense fallback={<Skeleton label="Loading what you saved" rows={4} />}>
        <View searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
