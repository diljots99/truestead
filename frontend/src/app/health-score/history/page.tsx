import type { Metadata } from "next";
import { Suspense } from "react";

import { ChangeExplanation } from "@/components/health/ChangeExplanation";
import { HistoryChart } from "@/components/health/HistoryChart";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import type { Explanation, History } from "@/lib/health";

export const metadata: Metadata = { title: "Score history" };

async function View({ searchParams }: { searchParams: Promise<Record<string, string | undefined>> }) {
  const q = await searchParams;
  const view = q.settings_view === "current" ? "current" : "at_time";
  const history = await serverGet<History>(`/health-score/history?settings_view=${view}`);
  const latest = history?.items[0]?.month_end;
  const explanation = latest
    ? await serverGet<Explanation>(`/health-score/history/${latest}/explanation?settings_view=${view}`)
    : null;
  return (
    <div className="space-y-6">
      <p className="text-sm">
        <a
          className="text-fg-link underline"
          href={`?settings_view=${view === "at_time" ? "current" : "at_time"}`}
        >
          {view === "at_time"
            ? "Show every month with today's settings"
            : "Show each month with the settings it had"}
        </a>
      </p>
      <HistoryChart history={history} />
      {explanation ? <ChangeExplanation explanation={explanation} /> : null}
    </div>
  );
}

export default function HistoryPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | undefined>>;
}) {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Score history</h1>
      <Suspense fallback={<Skeleton label="Loading the history" rows={4} />}>
        <View searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
