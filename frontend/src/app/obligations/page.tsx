import type { Metadata } from "next";
import { Suspense } from "react";

import { RepeatingScreen } from "@/app/recurring/RepeatingScreen";

import { AutopayWarnings, type AutopayCheck } from "@/components/obligations/MandateForm";
import { ObligationForm } from "@/components/obligations/ObligationForm";
import { PendingChanges, type PendingChange } from "@/components/obligations/DuplicateList";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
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
  const people = await obligationsGet<{ items: { id: string; display_name: string }[] }>("/people");
  const checks = await obligationsGet<{ items: AutopayCheck[] }>("/autopay-checks");
  const pending = await obligationsGet<{ items: PendingChange[] }>("/connector/pending-changes");
  const list =
    data.items.length === 0 ? (
      <p className="text-fg-secondary">No bills or payments yet.</p>
    ) : (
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
  return (
    <div className="space-y-6">
      <AutopayWarnings checks={checks?.items ?? []} />
      <PendingChanges changes={pending?.items ?? []} />
      {list}
      <ObligationForm people={(people?.items ?? []).map((p) => ({ id: p.id, name: p.display_name }))} />
    </div>
  );
}

export default async function ObligationsPage() {
  if (await newDesignOn()) return <RepeatingScreen />;
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Bills and payments</h1>
      <Suspense fallback={<Skeleton label="Loading your bills" rows={4} />}>
        <ObligationsView />
      </Suspense>
    </div>
  );
}
