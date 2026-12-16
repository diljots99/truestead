import type { Metadata } from "next";
import { Suspense } from "react";

import { BillsHeader } from "@/components/bills/BillsHeader";
import { SubscriptionsList } from "@/components/bills/SubscriptionsList";
import { Money } from "@/components/Money";
import { SubscriptionTable } from "@/components/obligations/SubscriptionTable";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { householdToday } from "@/lib/dates";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import type { SubscriptionList } from "@/lib/obligations";
import { householdPeople, obligationsGet } from "@/lib/obligationsApi";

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
  if (await newDesignOn()) {
    return <SubscriptionsList data={data} people={await householdPeople()} today={householdToday()} />;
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

export default async function SubscriptionsPage() {
  const newDesign = await newDesignOn();
  return (
    <div className="space-y-6">
      {newDesign ? (
        <BillsHeader title="Subscriptions" people={await householdPeople()} />
      ) : (
        <h1 className="font-serif text-3xl font-semibold">Subscriptions</h1>
      )}
      <Suspense fallback={<Skeleton label="Loading your subscriptions" rows={4} />}>
        <SubscriptionsView />
      </Suspense>
    </div>
  );
}
