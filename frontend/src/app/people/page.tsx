import type { Metadata } from "next";
import { Suspense } from "react";

import { PeopleManager } from "@/components/accounts/PeopleManager";
import { Alert } from "@/components/ui/Alert";
import { LinkButton, PageHeader } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";

export const metadata: Metadata = { title: "Household members" };

async function PeopleView() {
  const api = await serverApi();
  const { data } = await api.GET("/people");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your household members">
        Try again in a moment.
      </Alert>
    );
  }
  return <PeopleManager people={data.results ?? []} canEdit proto={await newDesignOn()} />;
}

export default async function PeoplePage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Household members"
          description="Who is in the household: who holds or pays for your accounts, and who owes you money. They don't need to use Truestead."
          actions={<LinkButton href="#add-member" primary>Add a member</LinkButton>}
        />
        <Suspense fallback={<Skeleton label="Loading household members" rows={4} />}>
          <PeopleView />
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold">Household members</h1>
        <p className="max-w-reading text-fg-secondary">
          The people in your household: who holds or pays for your accounts, and who owes you money. They don&apos;t need to use Truestead. People you pay, such as a landlord or a shop, are on the People you pay page.
        </p>
      </div>
      <Suspense fallback={<Skeleton label="Loading household members" rows={4} />}>
        <PeopleView />
      </Suspense>
    </div>
  );
}
