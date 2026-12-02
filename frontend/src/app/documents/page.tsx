import type { Metadata } from "next";
import { Suspense } from "react";

import { DocumentLibrary, type LibraryParams } from "@/components/documents/DocumentLibrary";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";

export const metadata: Metadata = { title: "Documents" };

async function Library({ searchParams }: { searchParams: Promise<LibraryParams> }) {
  const params = await searchParams;
  const api = await serverApi();
  const query: Record<string, string | boolean> = {};
  for (const [key, value] of Object.entries(params)) {
    if (!value) continue;
    query[key] = value === "true" ? true : value;
  }
  const [list, types, health] = await Promise.all([
    api.GET("/documents", { params: { query } }),
    api.GET("/document-types"),
    api.GET("/document-vault/health"),
  ]);
  return (
    <DocumentLibrary
      rows={list.data?.results ?? []}
      next={list.data?.next_cursor ?? null}
      types={types.data ?? []}
      alerts={health.data?.alerts ?? []}
      params={params}
      failed={!list.data}
    />
  );
}

export default function DocumentsPage({ searchParams }: { searchParams: Promise<LibraryParams> }) {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold">Documents</h1>
        <p className="max-w-reading text-fg-secondary">
          Every statement, receipt, policy and paper, kept exactly as you gave it. Search by any word inside, in English,
          Hindi, Punjabi, Urdu or Pashto.
        </p>
      </div>
      <Suspense fallback={<Skeleton label="Loading documents" rows={5} />}>
        <Library searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
