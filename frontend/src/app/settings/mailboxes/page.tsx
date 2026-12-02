import type { Metadata } from "next";
import { Suspense } from "react";

import { MailboxSettings } from "@/components/imports/MailboxSettings";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";

export const metadata: Metadata = { title: "Mailboxes" };

async function Boxes() {
  const api = await serverApi();
  const list = await api.GET("/mailboxes");
  return <MailboxSettings mailboxes={(list.data ?? []) as never} />;
}

export default function MailboxesPage() {
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Mailboxes</h1>
      <Suspense fallback={<Skeleton label="Loading mailboxes" rows={3} />}>
        <Boxes />
      </Suspense>
    </div>
  );
}
