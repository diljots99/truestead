import type { Metadata } from "next";

import { DiscrepancyList } from "@/components/investments/DiscrepancyList";
import { Alert } from "@/components/ui/Alert";
import type { DiscrepancyRow } from "@/lib/investments";
import { investmentsGet } from "@/lib/investmentsApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { DifferencesScreen } from "@/components/wealth/InvestmentsScreens";
import type { PortfolioSummary } from "@/lib/investments";

export const metadata: Metadata = { title: "Differences with your statements" };

export default async function Page() {
  const data = await investmentsGet<{ results: DiscrepancyRow[] }>("/investments/discrepancies");
  if (await newDesignOn()) {
    if (!data) return <Alert tone="danger" title="Couldn't load this page">Try again in a moment.</Alert>;
    const portfolio = await investmentsGet<PortfolioSummary>("/investments/portfolio");
    return <DifferencesScreen rows={data.results} names={new Map((portfolio?.holdings ?? []).map((h) => [h.id, h.display_name]))} />;
  }
  return (
    <main className="space-y-4 p-6">
      <h1 className="text-2xl">Differences with your statements</h1>
      {data ? (
        <DiscrepancyList rows={data.results} />
      ) : (
        <Alert tone="danger" title="Couldn't load this page">
          Try again in a moment.
        </Alert>
      )}
    </main>
  );
}
