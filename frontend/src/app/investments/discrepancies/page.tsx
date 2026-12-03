import type { Metadata } from "next";

import { DiscrepancyList } from "@/components/investments/DiscrepancyList";
import { Alert } from "@/components/ui/Alert";
import type { DiscrepancyRow } from "@/lib/investments";
import { investmentsGet } from "@/lib/investmentsApi";

export const metadata: Metadata = { title: "Differences with your statements" };

export default async function Page() {
  const data = await investmentsGet<{ results: DiscrepancyRow[] }>("/investments/discrepancies");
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
