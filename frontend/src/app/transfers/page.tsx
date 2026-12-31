import type { Metadata } from "next";
import { Suspense } from "react";

import { TransfersLoader } from "@/components/triage/ReviewLoaders";
import { PageHeader } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Transfers" };

async function Body() {
  const newDesign = await newDesignOn();
  const list = (
    <Suspense fallback={<Skeleton label="Loading your transfers" rows={4} />}>
      <TransfersLoader table={newDesign} />
    </Suspense>
  );
  if (newDesign) {
    return (
      <div className="space-y-4">
        <PageHeader title="All transfers" description="Link two entries yourself, or unlink a pair and say what it was." />
        {list}
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Transfers</h1>
      <p className="max-w-reading text-fg-secondary">
        Money moved between your own accounts is neither income nor spending. Confirm what we found, and say
        what the rest was.
      </p>
      {list}
    </div>
  );
}

export default function TransfersPage() {
  return (
    <Suspense fallback={<Skeleton label="Loading your transfers" rows={4} />}>
      <Body />
    </Suspense>
  );
}
