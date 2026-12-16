import type { Metadata } from "next";
import { cookies } from "next/headers";
import { Suspense } from "react";

import { BillsHeader } from "@/components/bills/BillsHeader";
import { DuesTable } from "@/components/cards/DuesTable";
import { FilteredDues } from "@/components/cards/FilteredDues";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { CardBill } from "@/lib/cards";
import { cardsGet } from "@/lib/cardsApi";
import { householdToday } from "@/lib/dates";
import { isUxFlagOn, UX_FLAG_COOKIE } from "@/lib/nav/uxFlag";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { householdPeople } from "@/lib/obligationsApi";

export const metadata: Metadata = { title: "What is due" };

async function DuesView() {
  const dues = await cardsGet<{ results: CardBill[] }>("/card-dues");
  if (!dues) {
    return (
      <Alert tone="danger" title="Couldn't load what is due">
        Try again in a moment.
      </Alert>
    );
  }
  if (dues.results.length === 0) {
    return <p className="text-fg-secondary">Nothing is due on your cards.</p>;
  }
  const newDesign = isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value);
  return newDesign ? <FilteredDues bills={dues.results} today={householdToday()} /> : <DuesTable bills={dues.results} />;
}

export default async function DuesPage() {
  const newDesign = await newDesignOn();
  return (
    <div className="space-y-6">
      {newDesign ? (
        <BillsHeader title="Card bills due" description="What you owe on your cards, soonest first." people={await householdPeople()} />
      ) : (
        <h1 className="font-serif text-3xl font-semibold">What is due</h1>
      )}
      <Suspense fallback={<Skeleton label="Loading what is due" rows={4} />}>
        <DuesView />
      </Suspense>
    </div>
  );
}
