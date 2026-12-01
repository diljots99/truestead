import type { Metadata } from "next";
import { Suspense } from "react";

import { PeopleManager } from "@/components/accounts/PeopleManager";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";

export const metadata: Metadata = { title: "People" };

async function PeopleView() {
  const api = await serverApi();
  const { data } = await api.GET("/people");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your people">
        Try again in a moment.
      </Alert>
    );
  }
  return <PeopleManager people={data.results ?? []} canEdit />;
}

export default function PeoplePage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold">People</h1>
        <p className="max-w-reading text-fg-secondary">
          The people who hold or pay for your accounts, or who owe you money. They don&apos;t need to use Truestead.
        </p>
      </div>
      <Suspense fallback={<Skeleton label="Loading people" rows={4} />}>
        <PeopleView />
      </Suspense>
    </div>
  );
}
