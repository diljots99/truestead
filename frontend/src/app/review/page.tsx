import type { Metadata } from "next";
import { Suspense } from "react";

import { UncategorisedList } from "@/components/triage/ReviewLoaders";
import { ReviewQueue } from "@/components/triage/ReviewQueue";
import { Skeleton } from "@/components/ui/Skeleton";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Review" };

async function Body() {
  if (await newDesignOn()) return ReviewQueue({ oneAtATime: true });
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
