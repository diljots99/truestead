import type { Metadata } from "next";
import { cookies } from "next/headers";
import { Suspense } from "react";

import {
  GapList,
  TransfersLoader,
  TriageLoader,
  UncategorisedList,
} from "@/components/triage/ReviewLoaders";
import { Skeleton } from "@/components/ui/Skeleton";
import { Tabs } from "@/components/ui/Tabs";
import { isUxFlagOn, UX_FLAG_COOKIE } from "@/lib/nav/uxFlag";

export const metadata: Metadata = { title: "Review" };

/** The new design (specs/026 US3): everything that needs attention in one place, one tab each. */
async function MergedQueue() {
  const panels = {
    bulk: (
      <Suspense fallback={<Skeleton label="Loading entries to categorise" />}>
        <UncategorisedList withUndo />
      </Suspense>
    ),
    one: (
      <Suspense fallback={<Skeleton label="Loading your review queue" />}>
        <TriageLoader />
      </Suspense>
    ),
    transfers: (
      <Suspense fallback={<Skeleton label="Loading your transfers" rows={4} />}>
        <TransfersLoader />
      </Suspense>
    ),
    statements: (
      <Suspense fallback={<Skeleton label="Loading the missing statements" rows={5} />}>
        <GapList searchParams={Promise.resolve({})} />
      </Suspense>
    ),
  };
  return (
    <Tabs
      label="To review"
      tabs={[
        { id: "bulk", label: "To categorise" },
        { id: "one", label: "One at a time" },
        { id: "transfers", label: "Transfers" },
        { id: "statements", label: "Missing statements" },
      ]}
      panels={panels}
    />
  );
}

async function Body() {
  if (isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value)) {
    return (
      <>
        <h1 className="font-serif text-3xl font-semibold">To review</h1>
        <p className="max-w-reading text-fg-secondary">
          Lines to categorise, transfers to confirm and statements still missing. Uncategorised lines count in
          your totals as Uncategorised until you pick a category.
        </p>
        <MergedQueue />
      </>
    );
  }
  return (
    <>
      <h1 className="font-serif text-3xl font-semibold">To categorise</h1>
      <p className="max-w-reading text-fg-secondary">
        These are counted in your totals as Uncategorised until you pick a category.
      </p>
      <Suspense fallback={<Skeleton label="Loading entries to categorise" />}>
        <UncategorisedList />
      </Suspense>
    </>
  );
}

export default function ReviewPage() {
  return (
    <div className="space-y-4">
      <Suspense fallback={<Skeleton label="Loading" />}>
        <Body />
      </Suspense>
    </div>
  );
}
