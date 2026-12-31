import type { Metadata } from "next";
import { Suspense } from "react";

import { GrantList } from "@/components/insurance/GrantList";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import type { GrantRow } from "@/lib/insurance";
import { insuranceGet } from "@/lib/insuranceApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { GrantTable } from "@/components/wealth/GrantRows";
import { SharingScreen } from "@/components/wealth/InsuranceScreens";

export const metadata: Metadata = { title: "Sharing" };

async function View() {
  const data = await insuranceGet<{ items: GrantRow[] }>("/grants");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load sharing">
        Only the household owner can see who has access.
      </Alert>
    );
  }
  const people = await serverGet<{ results?: { id: string; display_name: string }[] }>("/people");
  const names = Object.fromEntries((people?.results ?? []).map((p) => [p.id, p.display_name]));
  if (await newDesignOn()) return <SharingScreen table={<GrantTable grants={data.items} names={names} />} />;
  return <GrantList grants={data.items} names={names} />;
}

export default async function Page() {
  if (await newDesignOn()) {
    return (
      <Suspense fallback={<Skeleton label="Loading sharing" rows={3} />}>
        <View />
      </Suspense>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Sharing</h1>
      <p className="max-w-reading text-fg-secondary">
        Who can see which part of which policy. Access ends on its date, and you can withdraw it at any time.
      </p>
      <Suspense fallback={<Skeleton label="Loading sharing" rows={3} />}>
        <View />
      </Suspense>
    </div>
  );
}
