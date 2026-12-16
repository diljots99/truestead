import type { Metadata } from "next";
import { Suspense } from "react";

import { ReaderList } from "@/components/imports/ReaderList";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";

import { PageHeader } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Statement readers" };

async function Readers() {
  const api = await serverApi();
  const list = await api.GET("/readers");
  return <ReaderList readers={(list.data ?? []) as never} />;
}

export default async function ReadersPage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="Statement readers" />
        <Suspense fallback={<Skeleton label="Loading readers" rows={4} />}>
          <Readers />
        </Suspense>
      </div>
    );
  }
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Statement readers</h1>
      <Suspense fallback={<Skeleton label="Loading readers" rows={4} />}>
        <Readers />
      </Suspense>
    </div>
  );
}
