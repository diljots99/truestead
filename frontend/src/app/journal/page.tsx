import type { Metadata } from "next";
import { Suspense } from "react";

import { JournalEditor } from "@/components/ledger/JournalEditor";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { JournalScreen } from "@/components/records/JournalScreen";
import { PageHeader } from "@/components/ui/Page";
import { serverApi } from "@/lib/bff";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { requestToday } from "@/lib/today";

export const metadata: Metadata = { title: "Journal entry" };

async function JournalLoader() {
  const api = await serverApi();
  const accounts = await api.GET("/ledger-accounts");
  if (!accounts.data) {
    return (
      <Alert tone="danger" title="Couldn't load your accounts">
        Sign in again, or retry in a moment.
      </Alert>
    );
  }
  const rows = (accounts.data.results ?? []).map((a) => ({ id: a.id, name: a.name, type: a.type }));
  if (await newDesignOn()) return <JournalScreen accounts={rows} today={await requestToday()} />;
  return <JournalEditor accounts={rows} today={await requestToday()} />;
}

export default async function JournalPage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="Journal entry" description="A journal entry for adjustments. Debits and credits must be equal." />
        <Suspense fallback={<Skeleton label="Loading your accounts" rows={5} />}>
          <JournalLoader />
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold">Journal entry</h1>
        <p className="max-w-reading text-fg-secondary">
          For events the Record page can&apos;t describe. Every line is a debit or a credit, and the two sides
          must match before the entry can be posted.
        </p>
      </div>
      <Suspense fallback={<Skeleton label="Loading your accounts" rows={5} />}>
        <JournalLoader />
      </Suspense>
    </div>
  );
}
