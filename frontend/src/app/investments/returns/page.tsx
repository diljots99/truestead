import type { Metadata } from "next";

import { PeriodPicker } from "@/components/investments/PeriodPicker";
import { ReturnBreakdown } from "@/components/investments/ReturnBreakdown";
import { Alert } from "@/components/ui/Alert";
import type { ReturnsResult } from "@/lib/investments";
import { investmentsGet } from "@/lib/investmentsApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { ReturnsScreen } from "@/components/wealth/InvestmentsScreens";

export const metadata: Metadata = { title: "Investment returns" };

export default async function ReturnsPage({ searchParams }: { searchParams: Promise<{ period?: string }> }) {
  const { period = "all" } = await searchParams;
  const result = await investmentsGet<ReturnsResult>("/investments/returns", {
    scope: "portfolio",
    period,
  });
  if (await newDesignOn()) {
    const fy = await investmentsGet<ReturnsResult>("/investments/returns", { scope: "portfolio", period: "fy" });
    return <ReturnsScreen all={period === "all" ? result : await investmentsGet<ReturnsResult>("/investments/returns", { scope: "portfolio", period: "all" })} fy={fy} />;
  }
  return (
    <main className="space-y-4 p-6">
      <h1 className="text-2xl">Returns</h1>
      <PeriodPicker current={period} />
      {result ? (
        <ReturnBreakdown result={result} />
      ) : (
        <Alert tone="danger" title="Couldn't load your returns">
          Try again in a moment.
        </Alert>
      )}
    </main>
  );
}
