import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { NotificationItem } from "@/lib/obligations";
import { obligationsGet } from "@/lib/obligationsApi";

export const metadata: Metadata = { title: "Alerts" };

async function AlertsView() {
  const data = await obligationsGet<{ items: NotificationItem[] }>("/me/alerts");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your alerts">
        Try again in a moment.
      </Alert>
    );
  }
  if (data.items.length === 0) return <p className="text-fg-secondary">No alerts.</p>;
  return (
    <ul className="max-w-reading divide-y divide-line-input">
      {data.items.map((n) => (
        <li key={n.id} className="py-3">
          <Link href={n.deep_link} className="underline">
            {n.title}
          </Link>
          <p className="text-sm text-fg-secondary">{n.body}</p>
        </li>
      ))}
    </ul>
  );
}

export default function AlertsPage() {
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Alerts</h1>
      <Suspense fallback={<Skeleton label="Loading your alerts" rows={4} />}>
        <AlertsView />
      </Suspense>
    </div>
  );
}
