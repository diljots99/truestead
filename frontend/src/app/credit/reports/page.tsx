import Link from "next/link";
import type { Metadata } from "next";
import { Suspense } from "react";

import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { bureauLabel, scaleText, scoreText, type ReportRow } from "@/lib/credit";
import { creditGet } from "@/lib/creditApi";
import { displayDate } from "@/lib/dates";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { CreditReportsScreen } from "@/components/wealth/CreditScreens";

export const metadata: Metadata = { title: "Credit reports" };

async function List() {
  const data = await creditGet<{ items: ReportRow[] }>("/reports");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your reports">
        Try again in a moment.
      </Alert>
    );
  }
  if (await newDesignOn()) return <CreditReportsScreen items={data.items} />;
  if (data.items.length === 0) {
    return (
      <p className="text-fg-secondary">
        No reports yet. Upload a bureau report under{" "}
        <Link className="text-fg-link underline" href="/documents">
          Documents
        </Link>
        , then add it here.
      </p>
    );
  }
  return (
    <ul className="space-y-2">
      {data.items.map((r) => (
        <li key={r.id} className="rounded-control border border-line-subtle p-3 text-sm">
          <Link className="font-medium text-fg-link underline" href={`/credit/reports/${r.id}`}>
            {bureauLabel(r.bureau)}
            {r.report_date ? `, ${displayDate(r.report_date)}` : ""}
          </Link>
          <p>
            {scoreText(r.score)} {scaleText(r.score)}. {r.state.replaceAll("_", " ")}
          </p>
        </li>
      ))}
    </ul>
  );
}

export default async function Page() {
  if (await newDesignOn()) {
    return (
      <Suspense fallback={<Skeleton label="Loading reports" rows={3} />}>
        <List />
      </Suspense>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Credit reports</h1>
      <Suspense fallback={<Skeleton label="Loading reports" rows={3} />}>
        <List />
      </Suspense>
    </div>
  );
}
