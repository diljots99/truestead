import type { Metadata } from "next";
import { Suspense } from "react";

import { CardCostTable } from "@/components/cards/CardCostTable";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { CostReport } from "@/lib/cards";
import { cardsGet } from "@/lib/cardsApi";
import { requestToday } from "@/lib/today";
import type { ApiMoney } from "@/lib/format/money";

export const metadata: Metadata = { title: "What cards cost" };

/** The April-March year that today falls in, as its starting year. */
function currentFinancialYear(today: string): number {
  const [y, m] = today.split("-").map(Number);
  return m >= 4 ? y : y - 1;
}

async function CostsView({ searchParams }: { searchParams: Promise<{ year?: string }> }) {
  const { year: raw } = await searchParams;
  const year = /^\d{4}$/.test(raw ?? "") ? (raw as string) : String(currentFinancialYear(await requestToday()));
  const report = await cardsGet<{ cards: CostReport[]; net_cost: ApiMoney }>("/card-costs", {
    financial_year: year,
  });
  if (!report) {
    return (
      <Alert tone="danger" title="Couldn't load what your cards cost">
        Try again in a moment.
      </Alert>
    );
  }
  return (
    <div className="space-y-6">
      <p>
        Net cost of all cards for {year}-{String(Number(year) + 1).slice(2)}:{" "}
        <Money value={report.net_cost} />
      </p>
      {report.cards.map((card) => (
        <CardCostTable key={card.nickname} report={card} />
      ))}
    </div>
  );
}

export default function CostsPage({ searchParams }: { searchParams: Promise<{ year?: string }> }) {
  return (
    <div className="max-w-reading space-y-6">
      <h1 className="font-serif text-3xl font-semibold">What cards cost</h1>
      <Suspense fallback={<Skeleton label="Loading what cards cost" rows={4} />}>
        <CostsView searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
