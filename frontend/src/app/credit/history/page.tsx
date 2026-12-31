import type { Metadata } from "next";
import { Suspense } from "react";

import { ScoreHistoryChart } from "@/components/credit/ScoreHistoryChart";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { HistorySeries } from "@/lib/credit";
import { creditGet } from "@/lib/creditApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { CreditHistoryScreen } from "@/components/wealth/CreditScreens";

export const metadata: Metadata = { title: "Score history" };

async function View() {
  const data = await creditGet<{ series: HistorySeries[] }>("/history");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your score history">
        Try again in a moment.
      </Alert>
    );
  }
  if (await newDesignOn()) return <CreditHistoryScreen series={data.series} />;
  if (data.series.length === 0) {
    return <p className="text-fg-secondary">No scored reports yet.</p>;
  }
  return (
    <div className="space-y-3">
      {data.series.map((s) => (
        <ScoreHistoryChart key={`${s.member_id}-${s.bureau}`} series={s} />
      ))}
    </div>
  );
}

export default async function Page() {
  if (await newDesignOn()) {
    return (
      <Suspense fallback={<Skeleton label="Loading history" rows={3} />}>
        <View />
      </Suspense>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Score history</h1>
      <Suspense fallback={<Skeleton label="Loading history" rows={3} />}>
        <View />
      </Suspense>
    </div>
  );
}
