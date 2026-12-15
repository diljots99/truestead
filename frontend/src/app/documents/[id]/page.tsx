import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { DocumentDetailView } from "@/components/documents/DocumentDetailView";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { PageHeader, ProtoTable, StatGrid } from "@/components/ui/Page";
import { serverApi } from "@/lib/bff";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { TYPE_LABEL_FALLBACK } from "@/lib/documents";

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
  if (await newDesignOn()) {
    const d = doc.data;
    const kind = (types.data ?? []).find((t) => t.code === d.doc_type)?.label ?? (d.doc_type || TYPE_LABEL_FALLBACK);
    return (
      <div className="space-y-4">
        <PageHeader
          title={d.original_filename || "Document"}
          description="One document: details, type, notes, versions, linked records and file password."
        />
        <StatGrid
          items={[
            { title: "Type", value: kind },
            { title: "Versions", value: String(d.versions.length) },
          ]}
        />
        <ProtoTable
          caption="Records this document is linked to"
          columns={[{ h: "Linked record" }, { h: "Kind" }]}
          rows={(d.links ?? []).map((l) => [<bdi key="l" dir="auto">{l.label || l.target_type}</bdi>, l.target_type])}
          empty="Not linked to any record yet."
        />
        <DocumentDetailView doc={d} types={types.data ?? []} isOwner={Boolean(me.data)} hideHeading />
      </div>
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
