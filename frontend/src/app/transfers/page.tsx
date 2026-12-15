import type { Metadata } from "next";
import { Suspense } from "react";

import { TransfersLoader } from "@/components/triage/ReviewLoaders";
import { Skeleton } from "@/components/ui/Skeleton";

export const metadata: Metadata = { title: "Transfers" };

export default function TransfersPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Transfers</h1>
      <p className="max-w-reading text-fg-secondary">
        Money moved between your own accounts is neither income nor spending. Confirm what we found, and say
        what the rest was.
      </p>
      <Suspense fallback={<Skeleton label="Loading your transfers" rows={4} />}>
        <TransfersLoader />
      </Suspense>
    </div>
  );
}
