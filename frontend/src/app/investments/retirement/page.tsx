import type { Metadata } from "next";

import { RetirementList } from "@/components/investments/RetirementList";
import { Alert } from "@/components/ui/Alert";
import type { RetirementRow } from "@/lib/investments";
import { investmentsGet } from "@/lib/investmentsApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { RetirementScreen } from "@/components/wealth/InvestmentsScreens";

export const metadata: Metadata = { title: "Retirement" };

export default async function Page() {
  const data = await investmentsGet<{ accounts: RetirementRow[] }>("/investments/retirement");
  if (await newDesignOn()) {
    if (!data) return <Alert tone="danger" title="Couldn't load this page">Try again in a moment.</Alert>;
    return <RetirementScreen accounts={data.accounts} />;
  }
  return (
    <main className="space-y-4 p-6">
      <h1 className="text-2xl">Retirement</h1>
      {data ? (
        <RetirementList accounts={data.accounts} />
      ) : (
        <Alert tone="danger" title="Couldn't load this page">
          Try again in a moment.
        </Alert>
      )}
    </main>
  );
}
