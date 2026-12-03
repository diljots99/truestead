import type { Metadata } from "next";

import { ReturnBreakdown } from "@/components/investments/ReturnBreakdown";
import { Alert } from "@/components/ui/Alert";
import type { ReturnsResult } from "@/lib/investments";
import { investmentsGet } from "@/lib/investmentsApi";

export const metadata: Metadata = { title: "Investment returns" };

export default async function ReturnsPage() {
  const result = await investmentsGet<ReturnsResult>("/investments/returns", { scope: "portfolio" });
  return (
    <main className="space-y-4 p-6">
      <h1 className="text-2xl">Returns</h1>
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
