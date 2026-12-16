import Link from "next/link";
import type { Metadata } from "next";
import { Suspense } from "react";

import { PolicyCard } from "@/components/insurance/PolicyCard";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { PolicyCard as Card } from "@/lib/insurance";
import { insuranceGet } from "@/lib/insuranceApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { PoliciesScreen } from "@/components/wealth/InsuranceScreens";

export const metadata: Metadata = { title: "Insurance" };

async function List() {
  const data = await insuranceGet<{ items: Card[] }>("/policies");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your policies">
        Try again in a moment.
      </Alert>
    );
  }
  if (await newDesignOn()) return <PoliciesScreen items={data.items} />;
  if (data.items.length === 0) {
    return (
      <p className="text-fg-secondary">
        No policies yet.{" "}
        <Link className="text-fg-link underline" href="/insurance/new">
          Add your first policy
        </Link>
        .
      </p>
    );
  }
  return (
    <ul className="space-y-3">
      {data.items.map((p) => (
        <PolicyCard key={p.id} policy={p} />
      ))}
    </ul>
  );
}

export default async function Page() {
  if (await newDesignOn()) {
    return (
      <Suspense fallback={<Skeleton label="Loading policies" rows={4} />}>
        <List />
      </Suspense>
    );
  }
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="font-serif text-3xl font-semibold">Insurance</h1>
        <Link className="text-fg-link underline" href="/insurance/new">
          Add a policy
        </Link>
      </div>
      <p className="max-w-reading text-fg-secondary">
        Your policies, what each covers and when it ends. A premium counts as paid only when it matches a
        payment in your records.
      </p>
      <Suspense fallback={<Skeleton label="Loading policies" rows={4} />}>
        <List />
      </Suspense>
    </div>
  );
}
