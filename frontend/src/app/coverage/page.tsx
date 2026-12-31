import type { Metadata } from "next";
import { Suspense } from "react";

import { GapList } from "@/components/triage/ReviewLoaders";
import { PageHeader } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Missing statements" };

type Params = Promise<{ cursor?: string }>;

async function Body({ searchParams }: { searchParams: Params }) {
  const newDesign = await newDesignOn();
  const list = (
    <Suspense fallback={<Skeleton label="Loading the missing statements" rows={5} />}>
      <GapList searchParams={searchParams} cards={newDesign} />
    </Suspense>
  );
  if (newDesign) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Missing statements"
          description="Months that still need a statement, a reconciliation or a fix, oldest first."
        />
        {list}
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Missing statements</h1>
      <p className="max-w-reading text-fg-secondary">
        Months that still need a statement, a reconciliation or a fix, oldest first.
      </p>
      {list}
    </div>
  );
}

export default function CoveragePage({ searchParams }: { searchParams: Params }) {
  return (
    <Suspense fallback={<Skeleton label="Loading" />}>
      <Body searchParams={searchParams} />
    </Suspense>
  );
}
