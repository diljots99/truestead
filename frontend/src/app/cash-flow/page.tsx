import type { Metadata } from "next";
import { Suspense } from "react";

import { leadMonth, SavingsScreen } from "@/components/home/SavingsScreen";
import { CashFlowView } from "@/components/networth/CashFlowView";
import type { CategoryTotalRow } from "@/components/reports/CategoryTotals";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { type CashFlowSeries, rateWords } from "@/lib/networth";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { serverGet } from "@/lib/bff";
import { monthEnd } from "@/lib/reportPeriods";
import { requestToday } from "@/lib/today";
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

async function NewView({ searchParams }: { searchParams: SearchParams }) {
  const chosen = await chosenFrom(searchParams);
  const today = await requestToday();
  const [series, controls] = await Promise.all([
    dashboardGet<CashFlowSeries>("/cash-flow", chosen),
    Controls({ path: "/cash-flow", chosen, note: { today } }),
  ]);
  const lead = series ? leadMonth(series) : null;
  const categories = lead
    ? await serverGet<CategoryTotalRow[]>(`/reports/category-totals?from=${lead.month}-01&to=${monthEnd(`${lead.month}-01`)}`)
    : null;
  return <SavingsScreen controls={controls} series={series} categories={categories} />;
}

export default async function CashFlowPage({ searchParams }: { searchParams: SearchParams }) {
  if (await newDesignOn()) {
    return (
      <Suspense fallback={<Skeleton label="Loading what you saved" rows={4} />}>
        <NewView searchParams={searchParams} />
      </Suspense>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">What you saved</h1>
      <Suspense fallback={<Skeleton label="Loading what you saved" rows={4} />}>
        <View searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
