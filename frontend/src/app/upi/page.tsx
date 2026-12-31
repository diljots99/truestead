import type { Metadata } from "next";
import { Suspense } from "react";

import { UpiBreakdown, type UpiRow, type UpiSummary } from "@/components/insights/UpiBreakdown";
import { Skeleton } from "@/components/ui/Skeleton";
import { UpiScreen } from "@/components/insights/UpiScreen";
import { PageHeader } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { serverGet } from "@/lib/bff";
import { requestToday } from "@/lib/today";
import { monthBounds } from "@/lib/f05";
import { LoadFailed } from "@/lib/f05-server";

export const metadata: Metadata = { title: "UPI" };

async function Upi({ proto = false }: { proto?: boolean }) {
  const { from, to } = monthBounds(await requestToday());
  const [summary, rows] = await Promise.all([
    serverGet<UpiSummary>(`/upi/summary?from=${from}&to=${to}`),
    serverGet<{ results: UpiRow[] }>(`/upi/breakdown?by=payee&from=${from}&to=${to}`),
  ]);
  if (!summary || !rows) return <LoadFailed what="your UPI spending" />;
  if (proto) return <UpiScreen summary={summary} initial={rows.results} from={from} to={to} />;
  return <UpiBreakdown summary={summary} initial={rows.results} from={from} to={to} />;
}

async function Body() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="UPI this month" description="UPI spending this month, grouped by payee, UPI id, category or account." />
        <Suspense fallback={<Skeleton label="Loading your UPI spending" />}>
          <Upi proto />
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">UPI this month</h1>
      <Suspense fallback={<Skeleton label="Loading your UPI spending" />}>
        <Upi />
      </Suspense>
    </div>
  );
}

export default function UpiPage() {
  return (
    <Suspense fallback={<Skeleton label="Loading your UPI spending" />}>
      <Body />
    </Suspense>
  );
}
