import type { Metadata } from "next";
import { Suspense } from "react";

import { ShareManager } from "@/components/networth/ShareManager";
import { SharedWithMe } from "@/components/networth/SharedWithMe";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import type { ShareGrant, SharedView } from "@/lib/networth";

import { PageHeader } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Share your totals" };

async function View() {
  const [grants, mine, page] = await Promise.all([
    serverGet<ShareGrant[]>("/dashboard/shares"),
    serverGet<SharedView[]>("/dashboard/shared-with-me"),
    serverGet<{ results?: { id: string; display_name: string; is_platform_user?: boolean }[] }>("/people"),
  ]);
  const candidates = (page?.results ?? [])
    .filter((p) => p.is_platform_user)
    .map((p) => ({ id: p.id, name: p.display_name }));
  return (
    <div className="space-y-8">
      {grants ? (
        <ShareManager grants={grants} candidates={candidates} proto={await newDesignOn()} />
      ) : (
        <Alert tone="info" title="Sharing is for the household owner">
          Only the owner can choose who sees their totals.
        </Alert>
      )}
      <SharedWithMe views={mine ?? []} />
    </div>
  );
}

export default async function SharingPage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="Sharing" />
        <Suspense fallback={<Skeleton label="Loading sharing" rows={3} />}>
          <View />
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <div>
        <h1 className="font-serif text-3xl font-semibold">Share your totals</h1>
        <p className="max-w-reading text-fg-secondary">
          Give someone in your household a read-only view of your headline totals. They never see your
          accounts, and you can stop at any time.
        </p>
      </div>
      <Suspense fallback={<Skeleton label="Loading sharing" rows={3} />}>
        <View />
      </Suspense>
    </div>
  );
}
