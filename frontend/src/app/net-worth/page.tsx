import type { Metadata } from "next";
import { Suspense } from "react";

import { BalanceSheetView } from "@/components/networth/BalanceSheetView";
import { UnknownPanel } from "@/components/networth/UnknownPanel";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { BalanceSheet } from "@/lib/networth";
import { Controls, type SearchParams, chosenFrom, dashboardGet } from "@/lib/networthApi";

export const metadata: Metadata = { title: "What you own and owe" };

async function SheetView({ searchParams }: { searchParams: SearchParams }) {
  const chosen = await chosenFrom(searchParams);
  const [sheet, controls] = await Promise.all([
    dashboardGet<BalanceSheet>("/balance-sheet", chosen),
    Controls({ path: "/net-worth", chosen }),
  ]);
  return (
    <div className="space-y-6">
      {controls}
      {sheet ? (
        <>
          <BalanceSheetView sheet={sheet} />
          <UnknownPanel items={sheet.unknown_items} />
        </>
      ) : (
        <Alert tone="danger" title="Couldn't load the balance sheet">
          Try again in a moment.
        </Alert>
      )}
    </div>
  );
}

export default function NetWorthPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">What you own and what you owe</h1>
      <Suspense fallback={<Skeleton label="Loading the balance sheet" rows={5} />}>
        <SheetView searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
