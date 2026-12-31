import type { Metadata } from "next";
import { Suspense } from "react";

import { TriageLoader } from "@/components/triage/ReviewLoaders";
import { ReviewQueue } from "@/components/triage/ReviewQueue";
import { BackLink, PageHeader } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Categorise" };

async function Body({ searchParams }: { searchParams: Promise<{ view?: string }> }) {
  const newDesign = await newDesignOn();
  if (newDesign && (await searchParams).view !== "one") return <ReviewQueue oneAtATime />;
  const queue = (
    <Suspense fallback={<Skeleton label="Loading your review queue" />}>
      <TriageLoader />
    </Suspense>
  );
  if (newDesign) {
    return (
      <div className="space-y-4">
        <BackLink href="/triage">← To review</BackLink>
        <PageHeader
          title="One at a time"
          description="Decide one line at a time. Enter accepts a suggestion; S skips; T hands a line to transfer matching."
        />
        {queue}
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Categorise</h1>
      <p className="max-w-reading text-fg-secondary">
        Decide one line at a time. Enter accepts a suggestion; S skips; T hands a line to transfer matching.
      </p>
      {queue}
    </div>
  );
}

export default function TriagePage({ searchParams }: { searchParams: Promise<{ view?: string }> }) {
  return (
    <Suspense fallback={<Skeleton label="Loading your review queue" />}>
      <Body searchParams={searchParams} />
    </Suspense>
  );
}
