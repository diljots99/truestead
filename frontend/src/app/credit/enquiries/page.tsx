import type { Metadata } from "next";
import { Suspense } from "react";

import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { CreditEnquiriesScreen } from "@/components/wealth/CreditScreens";
import { creditGet } from "@/lib/creditApi";
import { displayDate } from "@/lib/dates";

export const metadata: Metadata = { title: "Enquiries" };

interface Enquiry {
  id: string;
  enquiry_date: string;
  lender_name: string;
  purpose: string | null;
  recognised: string;
}

async function View() {
  const data = await creditGet<{ items: Enquiry[] }>("/enquiries");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your enquiries">
        Try again in a moment.
      </Alert>
    );
  }
  if (await newDesignOn()) return <CreditEnquiriesScreen items={data.items} />;
  if (data.items.length === 0) {
    return <p className="text-fg-secondary">No enquiries on your recorded reports.</p>;
  }
  return (
    <ul className="space-y-2">
      {data.items.map((e) => (
        <li key={e.id} className="rounded-control border border-line-subtle p-3 text-sm">
          <p className="font-medium">
            {displayDate(e.enquiry_date)}, {e.lender_name}
          </p>
          <p className="text-fg-secondary">
            {e.purpose ?? "Purpose not shown"}. {e.recognised.replaceAll("_", " ")}
          </p>
        </li>
      ))}
    </ul>
  );
}

export default async function Page() {
  if (await newDesignOn()) {
    return (
      <Suspense fallback={<Skeleton label="Loading enquiries" rows={3} />}>
        <View />
      </Suspense>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Enquiries</h1>
      <Suspense fallback={<Skeleton label="Loading enquiries" rows={3} />}>
        <View />
      </Suspense>
    </div>
  );
}
