import type { Metadata } from "next";
import { Suspense } from "react";

import { PackRequest } from "@/components/tax/PackRequest";
import { Skeleton } from "@/components/ui/Skeleton";
import { taxContext } from "@/lib/taxApi";

export const metadata: Metadata = { title: "Pack for your CA" };

type Params = Promise<{ person?: string; year?: string }>;

async function View({ params }: { params: Params }) {
  const { person, year } = await taxContext(params);
  if (!person) return <p>There is nobody to make a pack for yet.</p>;
  return <PackRequest person={person} year={year} />;
}

export default function Page({ searchParams }: { searchParams: Params }) {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Pack for your CA</h1>
      <p className="max-w-reading text-fg-secondary">
        A summary your chartered accountant can open: figures, sections and flags.
      </p>
      <Suspense fallback={<Skeleton label="Loading" rows={5} />}>
        <View params={searchParams} />
      </Suspense>
    </div>
  );
}
