import type { Metadata } from "next";
import { Suspense } from "react";

import { SplitEditor } from "@/components/SplitEditor";
import { Alert } from "@/components/ui/Alert";
import { PageHeader } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";
import { categoryOptions } from "@/lib/categories";
import { requestToday } from "@/lib/today";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Split a payment" };

async function SplitLoader({ proto = false }: { proto?: boolean }) {
  const api = await serverApi();
  const [accounts, categories, people] = await Promise.all([
    api.GET("/ledger-accounts"),
    api.GET("/categories"),
    api.GET("/people", { params: { query: { active: true } } }),
  ]);
  if (!accounts.data || !categories.data) {
    return (
      <Alert tone="danger" title="Couldn't load your accounts">
        Sign in again, or retry in a moment.
      </Alert>
    );
  }
  return (
    <SplitEditor
      accounts={(accounts.data.results ?? []).map((a) => ({ id: a.id, name: a.name, type: a.type }))}
      categories={categoryOptions(categories.data)}
      people={(people.data?.results ?? []).map((p) => ({ id: p.id ?? "", display_name: p.display_name ?? "" }))}
      today={await requestToday()}
      proto={proto}
    />
  );
}

async function Body() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Split a payment"
          description="One payment split into several parts. The parts must add up to the total."
        />
        <Suspense fallback={<Skeleton label="Loading your accounts" rows={5} />}>
          <SplitLoader proto />
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold">Split a payment</h1>
        <p className="text-fg-secondary">
          One payment, several categories, or part of it owed back to you. The parts must add up to the
          total.
        </p>
      </div>
      <Suspense fallback={<Skeleton label="Loading your accounts" rows={5} />}>
        <SplitLoader />
      </Suspense>
    </div>
  );
}

export default function SplitPage() {
  return (
    <Suspense fallback={<Skeleton label="Loading your accounts" rows={5} />}>
      <Body />
    </Suspense>
  );
}
