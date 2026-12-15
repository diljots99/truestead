import type { Metadata } from "next";

import { UtilitiesPanel } from "@/components/properties/UtilitiesPanel";
import { Alert } from "@/components/ui/Alert";
import { serverGet } from "@/lib/bff";
import type { MeterRow } from "@/lib/properties";

export const metadata: Metadata = { title: "Utilities" };

export default async function UtilitiesPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const page = await serverGet<{ items: MeterRow[] }>(`/properties/${id}/meters`);
  if (!page) {
    return (
      <Alert tone="danger" title="Couldn't load the meters">
        Try again in a moment.
      </Alert>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Utilities</h1>
      <UtilitiesPanel propertyId={id} meters={page.items} />
    </div>
  );
}
