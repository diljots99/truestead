import type { Metadata } from "next";
import { Suspense } from "react";

import { MailboxSettings } from "@/components/imports/MailboxSettings";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";

import { PageHeader } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Mailboxes" };

async function Boxes() {
  const api = await serverApi();
  const list = await api.GET("/mailboxes");
  return <MailboxSettings mailboxes={(list.data ?? []) as never} proto={await newDesignOn()} />;
}

export default async function MailboxesPage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="Mailboxes" />
        <Suspense fallback={<Skeleton label="Loading mailboxes" rows={3} />}>
          <Boxes />
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Mailboxes</h1>
      <Suspense fallback={<Skeleton label="Loading mailboxes" rows={3} />}>
        <Boxes />
      </Suspense>
    </div>
  );
}
