import type { Metadata } from "next";
import { Suspense } from "react";

import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { CreditDisputesScreen } from "@/components/wealth/CreditScreens";
import { bureauLabel } from "@/lib/credit";
import { creditGet } from "@/lib/creditApi";
import { displayDate } from "@/lib/dates";

export const metadata: Metadata = { title: "Disputes" };

interface Dispute {
  id: string;
  bureau: string;
  raised_on: string;
  status: string;
  reference: string | null;
  resolution_suggested_by_report_id: string | null;
}

async function View() {
  const data = await creditGet<{ items: Dispute[] }>("/disputes");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your disputes">
        Try again in a moment.
      </Alert>
    );
  }
  if (await newDesignOn()) return <CreditDisputesScreen items={data.items} />;
  if (data.items.length === 0) {
    return <p className="text-fg-secondary">No disputes recorded.</p>;
  }
  return (
    <ul className="space-y-2">
      {data.items.map((d) => (
        <li key={d.id} className="rounded-control border border-line-subtle p-3 text-sm">
          <p className="font-medium">
            {bureauLabel(d.bureau)}, raised {displayDate(d.raised_on)}
          </p>
          <p className="text-fg-secondary">
            {d.status}
            {d.reference ? `, reference ${d.reference}` : ""}
          </p>
          {d.resolution_suggested_by_report_id ? (
            <p>A newer report no longer shows this. Confirm it is resolved when you are sure.</p>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

export default async function Page() {
  if (await newDesignOn()) {
    return (
      <Suspense fallback={<Skeleton label="Loading disputes" rows={3} />}>
        <View />
      </Suspense>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Disputes</h1>
      <p className="max-w-reading text-fg-secondary">
        Truestead keeps track of disputes you raise with a bureau. It does not file them for you.
      </p>
      <Suspense fallback={<Skeleton label="Loading disputes" rows={3} />}>
        <View />
      </Suspense>
    </div>
  );
}
