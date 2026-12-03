import type { Metadata } from "next";
import { Suspense } from "react";

import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { ObligationItem } from "@/lib/obligations";
import { obligationsGet } from "@/lib/obligationsApi";

export const metadata: Metadata = { title: "Bills and payments" };

async function ObligationsView() {
  const data = await obligationsGet<{ items: ObligationItem[] }>("/obligations");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your bills">
        Try again in a moment.
      </Alert>
    );
  }
  if (data.items.length === 0) return <p className="text-fg-secondary">No bills or payments yet.</p>;
  return (
    <ul className="max-w-reading divide-y divide-line-input">
      {data.items.map((o) => (
        <li key={o.id} className="py-2">
          {o.payee_label}
          {o.owned_by_other_feature ? (
            <span className="ml-2 text-xs text-fg-secondary">Managed in its own section</span>
          ) : null}
          {o.state === "archived" ? <span className="ml-2 text-xs text-fg-secondary">Ended</span> : null}
        </li>
      ))}
    </ul>
  );
}

export default function ObligationsPage() {
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Bills and payments</h1>
      <Suspense fallback={<Skeleton label="Loading your bills" rows={4} />}>
        <ObligationsView />
      </Suspense>
    </div>
  );
}
