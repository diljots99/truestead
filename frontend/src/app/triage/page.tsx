import type { Metadata } from "next";
import { Suspense } from "react";

import { TriageLoader } from "@/components/triage/ReviewLoaders";
import { Skeleton } from "@/components/ui/Skeleton";

export const metadata: Metadata = { title: "Categorise" };

export default function TriagePage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Categorise</h1>
      <p className="max-w-reading text-fg-secondary">
        Decide one line at a time. Enter accepts a suggestion; S skips; T hands a line to transfer matching.
      </p>
      <Suspense fallback={<Skeleton label="Loading your review queue" />}>
        <TriageLoader />
      </Suspense>
    </div>
  );
}
