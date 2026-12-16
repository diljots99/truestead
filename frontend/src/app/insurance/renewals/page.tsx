import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { displayDate } from "@/lib/dates";
import { insuranceGet } from "@/lib/insuranceApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { RenewalsScreen } from "@/components/wealth/InsuranceScreens";

export const metadata: Metadata = { title: "Renewals" };

interface Renewal {
  policy_id: string;
  insurer_name: string;
  renewal_date: string;
  days_left: number;
}

async function List() {
  const rows = await insuranceGet<Renewal[]>("/renewals?within_days=120");
  if (!rows) {
    return (
      <Alert tone="danger" title="Couldn't load renewals">
        Try again in a moment.
      </Alert>
    );
  }
  if (await newDesignOn()) return <RenewalsScreen rows={rows} />;
  if (rows.length === 0)
    return <p className="text-fg-secondary">Nothing is due for renewal in the next four months.</p>;
  return (
    <ul className="space-y-2">
      {rows.map((r) => (
        <li key={r.policy_id} className="rounded-control border border-line-subtle p-3 text-sm">
          <Link className="font-medium text-fg-link underline" href={`/insurance/${r.policy_id}`}>
            {r.insurer_name}
          </Link>
          : renews {displayDate(r.renewal_date)} ({r.days_left} days)
        </li>
      ))}
    </ul>
  );
}

export default async function Page() {
  if (await newDesignOn()) {
    return (
      <Suspense fallback={<Skeleton label="Loading renewals" rows={3} />}>
        <List />
      </Suspense>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Renewals</h1>
      <Suspense fallback={<Skeleton label="Loading renewals" rows={3} />}>
        <List />
      </Suspense>
    </div>
  );
}
