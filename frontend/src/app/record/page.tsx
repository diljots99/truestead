import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { RecordForm } from "@/components/ledger/RecordForm";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";
import { categoryOptions } from "@/lib/categories";
import { requestToday } from "@/lib/today";

export const metadata: Metadata = { title: "Record money in or out" };

async function RecordLoader() {
  const api = await serverApi();
  const [accounts, categories] = await Promise.all([api.GET("/ledger-accounts"), api.GET("/categories")]);
  if (!accounts.data || !categories.data) {
    return (
      <Alert tone="danger" title="Couldn't load your accounts">
        Sign in again, or retry in a moment.
      </Alert>
    );
  }
  const rows = (accounts.data.results ?? []).map((a) => ({ id: a.id, name: a.name, type: a.type }));
  return (
    <RecordForm accounts={rows} categories={categoryOptions(categories.data)} today={await requestToday()} />
  );
}

export default function RecordPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold">Record money in or out</h1>
        <p className="text-fg-secondary">
          Recorded entries can&apos;t be edited later, only corrected, so nothing is lost.
        </p>
        <p className="text-fg-secondary">
          One payment covering several things? <Link href="/record/split" className="underline">Split a payment</Link>.
        </p>
      </div>
      <Suspense fallback={<Skeleton label="Loading your accounts" rows={5} />}>
        <RecordLoader />
      </Suspense>
    </div>
  );
}
