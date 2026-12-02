import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { DocumentBin } from "@/components/documents/DocumentBin";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";

export const metadata: Metadata = { title: "Bin" };

async function Bin() {
  const api = await serverApi();
  const { data } = await api.GET("/document-bin");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load the bin">
        Try again in a moment.
      </Alert>
    );
  }
  return <DocumentBin rows={data.results ?? []} />;
}

export default function BinPage() {
  return (
    <div className="space-y-4">
      <Link href="/documents" className="text-sm underline">
        All documents
      </Link>
      <h1 className="font-serif text-3xl font-semibold">Bin</h1>
      <p className="max-w-reading text-fg-secondary">
        Deleted documents wait here for 30 days and can be restored. After that they are removed for good.
      </p>
      <Suspense fallback={<Skeleton label="Loading the bin" rows={3} />}>
        <Bin />
      </Suspense>
    </div>
  );
}
