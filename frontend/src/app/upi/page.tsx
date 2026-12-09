import type { Metadata } from "next";
import { Suspense } from "react";

import { UpiBreakdown, type UpiRow, type UpiSummary } from "@/components/insights/UpiBreakdown";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { requestToday } from "@/lib/today";
import { monthBounds } from "@/lib/f05";
import { LoadFailed } from "@/lib/f05-server";

export const metadata: Metadata = { title: "UPI" };

async function Upi() {
  const { from, to } = monthBounds(await requestToday());
  const [summary, rows] = await Promise.all([
    serverGet<UpiSummary>(`/upi/summary?from=${from}&to=${to}`),
    serverGet<{ results: UpiRow[] }>(`/upi/breakdown?by=payee&from=${from}&to=${to}`),
  ]);
  if (!summary || !rows) return <LoadFailed what="your UPI spending" />;
  return <UpiBreakdown summary={summary} initial={rows.results} from={from} to={to} />;
}

export default function UpiPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">UPI this month</h1>
      <Suspense fallback={<Skeleton label="Loading your UPI spending" />}>
        <Upi />
      </Suspense>
    </div>
  );
}
