import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { DocumentDetailView } from "@/components/documents/DocumentDetailView";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";

export const metadata: Metadata = { title: "Document" };

async function Detail({ id }: { id: string }) {
  const api = await serverApi();
  const [doc, types, me] = await Promise.all([
    api.GET("/documents/{documentId}", { params: { path: { documentId: id } } }),
    api.GET("/document-types"),
    api.GET("/document-vault/health"),
  ]);
  if (!doc.data) {
    return (
      <Alert tone="danger" title="Couldn't load this document">
        It may have been deleted, or you may not have access to it.
      </Alert>
    );
  }
  return <DocumentDetailView doc={doc.data} types={types.data ?? []} isOwner={Boolean(me.data)} />;
}

export default async function DocumentPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <div className="space-y-4">
      <Link href="/documents" className="text-sm underline">
        All documents
      </Link>
      <Suspense fallback={<Skeleton label="Loading the document" rows={6} />}>
        <Detail id={id} />
      </Suspense>
    </div>
  );
}
