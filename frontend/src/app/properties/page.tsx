import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Alert } from "@/components/ui/Alert";
import { EmptyState } from "@/components/ui/EmptyState";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { occupancyWords, usageWords, type ManagedProperty } from "@/lib/properties";

export const metadata: Metadata = { title: "Properties" };

async function View() {
  const page = await serverGet<{ items: ManagedProperty[] }>("/properties");
  if (!page) {
    return (
      <Alert tone="danger" title="Couldn't load your properties">
        Try again in a moment.
      </Alert>
    );
  }
  const newDesign = await newDesignOn();
  if (page.items.length === 0 && newDesign) {
    return (
      <EmptyState
        title="No properties yet"
        body="Add a property to your assets first, then choose Manage here to track tenants, rent, deposits and repairs."
        action={<Link className="text-fg-link underline" href="/assets/new">Add a property</Link>}
      />
    );
  }
  if (page.items.length === 0) {
    return (
      <p className="text-fg-secondary">
        No properties managed yet. Add a property to your assets first, then choose Manage here.
      </p>
    );
  }
  if (newDesign) {
    return (
      <ul className="grid gap-3 sm:grid-cols-2">
        {page.items.map((p) => (
          <li key={p.id}>
            <Link
              href={`/properties/${p.id}`}
              className="block space-y-1 rounded-card border border-line-subtle bg-surface p-4 hover:bg-surface-sunken"
            >
              <span className="block text-base font-semibold">{p.name}</span>
              <span className="block text-sm text-fg-secondary">
                {usageWords(p.use)} · {occupancyWords(p.occupancy)}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    );
  }
  return (
    <ul className="grid gap-3 sm:grid-cols-2">
      {page.items.map((p) => (
        <li key={p.id} className="rounded-card border border-line-input bg-surface p-4">
          <Link className="font-medium text-fg-link underline" href={`/properties/${p.id}`}>
            {p.name}
          </Link>
          <p className="text-sm text-fg-secondary">{usageWords(p.use)}</p>
          <p className="text-sm text-fg-secondary">{occupancyWords(p.occupancy)}</p>
        </li>
      ))}
    </ul>
  );
}

export default function PropertiesPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Properties</h1>
      <Suspense fallback={<Skeleton label="Loading your properties" rows={3} />}>
        <View />
      </Suspense>
    </div>
  );
}
