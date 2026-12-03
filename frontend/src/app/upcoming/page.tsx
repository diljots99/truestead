import type { Metadata } from "next";
import { Suspense } from "react";

import { Money } from "@/components/Money";
import { UpcomingTable } from "@/components/obligations/UpcomingTable";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { UpcomingList } from "@/lib/obligations";
import { obligationsGet } from "@/lib/obligationsApi";

export const metadata: Metadata = { title: "Coming up" };

async function UpcomingView() {
  const data = await obligationsGet<UpcomingList>("/upcoming");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load what is coming up">
        Try again in a moment.
      </Alert>
    );
  }
  return (
    <div className="space-y-4">
      <p className="text-fg-secondary">
        Known so far: <Money value={data.known_total} />
        {data.unknown_amount_count > 0
          ? `, plus ${data.unknown_amount_count} ${data.unknown_amount_count === 1 ? "bill" : "bills"} with no amount yet`
          : ""}
      </p>
      <UpcomingTable items={data.items} />
    </div>
  );
}

export default function UpcomingPage() {
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Coming up</h1>
      <Suspense fallback={<Skeleton label="Loading what is coming up" rows={4} />}>
        <UpcomingView />
      </Suspense>
    </div>
  );
}
