import type { Metadata } from "next";
import { Suspense } from "react";

import { AnalysisList } from "@/components/optimizer/AnalysisList";
import { Alert } from "@/components/ui/Alert";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Skeleton } from "@/components/ui/Skeleton";
import type { AnalysisSummary } from "@/lib/optimizer";
import { optimizerGet } from "@/lib/optimizerApi";

export const metadata: Metadata = { title: "Saved comparisons" };

async function AnalysesView() {
  const page = await optimizerGet<{ results: AnalysisSummary[] }>("/analyses");
  if (page === null) {
    return (
      <Alert tone="warning" title="We couldn't load your saved comparisons">
        Check your connection and refresh the page.
      </Alert>
    );
  }
  return <AnalysisList analyses={page.results} newDesign={await newDesignOn()} />;
}

export default function AnalysesPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Saved comparisons</h1>
      <Suspense fallback={<Skeleton label="Loading your saved comparisons" rows={3} />}>
        <AnalysesView />
      </Suspense>
    </div>
  );
}
