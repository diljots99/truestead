import Link from "next/link";
import { Suspense } from "react";

import { GapList, TransfersLoader, UncategorisedList } from "@/components/triage/ReviewLoaders";
import { PageHeader } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { Tabs } from "@/components/ui/Tabs";
import { serverGet } from "@/lib/bff";

/** The new design's To review page: what needs a decision, one tab per queue (specs/026 US3). */
export async function ReviewQueue({ oneAtATime = false }: { oneAtATime?: boolean } = {}) {
  const [triage, proposals, gaps] = await Promise.all([
    serverGet<{ count: number }>("/triage/summary"),
    serverGet<unknown>("/transfer-proposals"),
    serverGet<{ results?: unknown[] }>("/coverage"),
  ]);
  const list = Array.isArray(proposals) ? proposals : (proposals as { results?: unknown[] } | null)?.results;
  const count = (label: string, n: number | undefined) => (n === undefined ? label : `${label} (${n})`);
  const panels = {
    bulk: (
      <Suspense fallback={<Skeleton label="Loading entries to categorise" />}>
        <UncategorisedList withUndo />
      </Suspense>
    ),
    transfers: (
      <Suspense fallback={<Skeleton label="Loading your transfers" rows={4} />}>
        <TransfersLoader cards />
      </Suspense>
    ),
    statements: (
      <Suspense fallback={<Skeleton label="Loading the missing statements" rows={5} />}>
        <GapList searchParams={Promise.resolve({})} cards />
      </Suspense>
    ),
  };
  return (
    <div className="space-y-4">
      <PageHeader title="To review" description="One place for everything that needs your decision." />
      {oneAtATime ? (
        <p>
          <Link href="/triage?view=one" className="text-fg-link underline">
            Decide one at a time, with suggestions
          </Link>
        </p>
      ) : null}
      <Tabs
        label="Review queues"
        tabs={[
          { id: "bulk", label: count("Categorise", triage?.count) },
          { id: "transfers", label: count("Transfers", list?.length) },
          { id: "statements", label: count("Statements", gaps?.results?.length) },
        ]}
        panels={panels}
      />
    </div>
  );
}
