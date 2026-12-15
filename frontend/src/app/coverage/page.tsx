import type { Metadata } from "next";
import { Suspense } from "react";

import { GapList } from "@/components/triage/ReviewLoaders";
import { Skeleton } from "@/components/ui/Skeleton";

export const metadata: Metadata = { title: "Missing statements" };

export default function CoveragePage({ searchParams }: { searchParams: Promise<{ cursor?: string }> }) {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Missing statements</h1>
      <p className="max-w-reading text-fg-secondary">
        Months that still need a statement, a reconciliation or a fix, oldest first.
      </p>
      <Suspense fallback={<Skeleton label="Loading the missing statements" rows={5} />}>
        <GapList searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
