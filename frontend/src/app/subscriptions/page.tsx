import type { Metadata } from "next";
import { Suspense } from "react";

import { Money } from "@/components/Money";
import { SubscriptionTable } from "@/components/obligations/SubscriptionTable";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { SubscriptionList } from "@/lib/obligations";
import { obligationsGet } from "@/lib/obligationsApi";

export const metadata: Metadata = { title: "Subscriptions" };

async function SubscriptionsView() {
  const data = await obligationsGet<SubscriptionList>("/subscriptions");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your subscriptions">
        Try again in a moment.
      </Alert>
    );
  }
  return (
    <div className="space-y-4">
      <p className="text-fg-secondary">
        Active subscriptions cost <Money value={data.yearly_total} /> a year.
      </p>
      <SubscriptionTable items={data.items} />
    </div>
  );
}

export default function SubscriptionsPage() {
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Subscriptions</h1>
      <Suspense fallback={<Skeleton label="Loading your subscriptions" rows={4} />}>
        <SubscriptionsView />
      </Suspense>
    </div>
  );
}
