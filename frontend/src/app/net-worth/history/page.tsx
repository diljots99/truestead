import type { Metadata } from "next";
import { Suspense } from "react";

import { HistoryScreen } from "@/components/reports/HistoryScreen";
import { ChangeExplanation } from "@/components/networth/ChangeExplanation";
import { TrendChart } from "@/components/networth/TrendChart";
import { Skeleton } from "@/components/ui/Skeleton";
import type { Explanation, History } from "@/lib/networth";
import type { CashFlowSeries } from "@/lib/networth";
import { Controls, type SearchParams, chosenFrom, dashboardGet } from "@/lib/networthApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { monthStart } from "@/lib/reportPeriods";
import { requestToday } from "@/lib/today";

export const metadata: Metadata = { title: "Net worth over time" };

const day = (v: string | string[] | undefined) => (typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v) ? v : "");

/** New design: the prototype's scope bar, date range and two charts. */
async function ChartsView({ searchParams }: { searchParams: SearchParams }) {
  const q = await searchParams;
  const chosen = await chosenFrom(searchParams);
  const today = await requestToday();
  const to = day(q.to) && day(q.to) <= today ? day(q.to) : today;
  const from = day(q.from) && day(q.from) <= to ? day(q.from) : monthStart(to, -11);
  const [history, flow, explanation, controls] = await Promise.all([
    dashboardGet<History>("/history", chosen, `granularity=month&from=${from}&to=${to}&mark_viewed=true`),
    dashboardGet<CashFlowSeries>("/cash-flow", chosen, `from=${from.slice(0, 7)}&to=${to.slice(0, 7)}`),
    dashboardGet<Explanation>("/history/explanation", chosen, `period_start=${from}&period_end=${to}`),
    Controls({ path: "/net-worth/history", chosen, keep: { from, to } }),
  ]);
  return (
    <HistoryScreen
      controls={controls}
      history={history}
      flow={flow}
      from={from}
      to={to}
      today={today}
      chosen={chosen}
      explanation={explanation}
    />
  );
}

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

export default async function HistoryPage({ searchParams }: { searchParams: SearchParams }) {
  if (await newDesignOn()) {
    return (
      <Suspense fallback={<Skeleton label="Loading the history" rows={4} />}>
        <ChartsView searchParams={searchParams} />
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
