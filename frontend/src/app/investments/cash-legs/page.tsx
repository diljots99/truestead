import type { Metadata } from "next";

import { CashLegList } from "@/components/investments/CashLegList";
import { Alert } from "@/components/ui/Alert";
import type { CashLegRow } from "@/lib/investments";
import { investmentsGet } from "@/lib/investmentsApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { UnmatchedScreen } from "@/components/wealth/InvestmentsScreens";

export const metadata: Metadata = { title: "Unmatched investment payments" };

export default async function Page() {
  const data = await investmentsGet<{ results: CashLegRow[] }>("/investments/cash-legs");
  if (await newDesignOn()) {
    if (!data) return <Alert tone="danger" title="Couldn't load this page">Try again in a moment.</Alert>;
    return <UnmatchedScreen rows={data.results} />;
  }
  return (
    <main className="space-y-4 p-6">
      <h1 className="text-2xl">Unmatched investment payments</h1>
      {data ? (
        <CashLegList rows={data.results} />
      ) : (
        <Alert tone="danger" title="Couldn't load this page">
          Try again in a moment.
        </Alert>
      )}
    </main>
  );
}
