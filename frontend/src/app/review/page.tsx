import type { Metadata } from "next";
import { cookies } from "next/headers";
import { Suspense } from "react";

import {
  GapList,
  TransfersLoader,
  UncategorisedList,
} from "@/components/triage/ReviewLoaders";
import { Skeleton } from "@/components/ui/Skeleton";
import { Tabs } from "@/components/ui/Tabs";
import { serverGet } from "@/lib/bff";
import { isUxFlagOn, UX_FLAG_COOKIE } from "@/lib/nav/uxFlag";

export const metadata: Metadata = { title: "Review" };

/** The new design (specs/026 US3): everything that needs attention in one place, one tab each. */
function MergedQueue({ uncategorised, transfers, statements }: { uncategorised: number | null; transfers: number | null; statements: number | null }) {
  const panels = {
    bulk: (
      <Suspense fallback={<Skeleton label="Loading entries to categorise" />}>
        <UncategorisedList withUndo />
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
        { id: "bulk", label: uncategorised === null ? "Categorise" : `Categorise (${uncategorised})` },
        { id: "transfers", label: transfers === null ? "Transfers" : `Transfers (${transfers})` },
        { id: "statements", label: statements === null ? "Statements" : `Statements (${statements})` },
      ]}
      panels={panels}
    />
  );
}

async function Body() {
  if (isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value)) {
    const [triage, proposals, gaps] = await Promise.all([
      serverGet<{ count: number }>("/triage/summary"),
      serverGet<unknown>("/transfer-proposals"),
      serverGet<{ results?: unknown[]; next?: string | null }>("/coverage"),
    ]);
    const list = Array.isArray(proposals) ? proposals : (proposals as { results?: unknown[] } | null)?.results;
    return (
      <>
        <h1 className="font-serif text-3xl font-semibold">To review</h1>
        <p className="max-w-reading text-fg-secondary">
          One queue for what needs a decision: lines to categorise, possible transfers to confirm and statements
          still missing. Uncategorised lines count in your totals as Uncategorised until you pick a category.
          To go through them one at a time, use <a className="text-fg-link underline" href="/triage">One at a time</a>.
        </p>
        <MergedQueue uncategorised={triage?.count ?? null} transfers={Array.isArray(list) ? list.length : null} statements={gaps?.results ? gaps.results.length : null} />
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
