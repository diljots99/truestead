import type { Metadata } from "next";
import { Suspense } from "react";

import { RepeatingScreen } from "@/app/recurring/RepeatingScreen";

import { ExpectedList } from "@/components/ledger/ExpectedList";
import { RecurringForm } from "@/components/ledger/RecurringForm";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { requestToday } from "@/lib/today";

export const metadata: Metadata = { title: "Recurring" };

async function RecurringLoader() {
  const api = await serverApi();
  const [accounts, expected] = await Promise.all([api.GET("/ledger-accounts"), api.GET("/expected-entries")]);
  if (!accounts.data || !expected.data) {
    return (
      <Alert tone="warning" title="Only the household owner can manage recurring items" />
    );
  }
  const rows = (accounts.data.results ?? []).map((a) => ({ id: a.id, name: a.name, type: a.type }));
  return (
    <div className="space-y-10">
      <section aria-labelledby="expected-heading" className="max-w-reading space-y-3">
        <h2 id="expected-heading" className="text-xl font-semibold">
          Expected
        </h2>
        <p className="text-fg-secondary">
          These are plans, not facts. They change no balance until you match them to a payment you recorded.
        </p>
        <ExpectedList rows={expected.data} />
      </section>
      <section aria-labelledby="new-heading" className="space-y-3">
        <h2 id="new-heading" className="text-xl font-semibold">
          Add a recurring item
        </h2>
        <RecurringForm accounts={rows} today={await requestToday()} />
      </section>
    </div>
  );
}

export default async function RecurringPage() {
  if (await newDesignOn()) {
    return (
      <RepeatingScreen
        expected={
          <Suspense fallback={<Skeleton label="Loading recurring items" rows={3} />}>
            <RecurringLoader />
          </Suspense>
        }
      />
    );
  }
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Recurring</h1>
      <Suspense fallback={<Skeleton label="Loading recurring items" rows={5} />}>
        <RecurringLoader />
      </Suspense>
    </div>
  );
}
