import type { Metadata } from "next";
import { Suspense } from "react";

import { CategoryTotals, type CategoryTotalRow } from "@/components/reports/CategoryTotals";
import { Skeleton } from "@/components/ui/Skeleton";
import { CategoryScreen, monthChoices } from "@/components/records/CategoryScreen";
import { PageHeader } from "@/components/ui/Page";
import { serverGet } from "@/lib/bff";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { requestToday } from "@/lib/today";
import { monthBounds } from "@/lib/f05";
import { LoadFailed } from "@/lib/f05-server";

export const metadata: Metadata = { title: "Spending by category" };

async function Totals({ month }: { month?: string }) {
  const today = await requestToday();
  const picked = month && /^\d{4}-\d{2}$/.test(month) ? month : today.slice(0, 7);
  const { from, to } = monthBounds(`${picked}-01`);
  const rows = await serverGet<CategoryTotalRow[]>(`/reports/category-totals?from=${from}&to=${to}`);
  if (!rows) return <LoadFailed what="your category totals" />;
  if (await newDesignOn()) return <CategoryScreen rows={rows} month={picked} months={monthChoices(today)} />;
  return <CategoryTotals rows={rows} />;
}

export default async function CategoryTotalsPage({ searchParams }: { searchParams: Promise<{ month?: string }> }) {
  const { month } = await searchParams;
  const newDesign = await newDesignOn();
  return (
    <div className="space-y-4">
      {newDesign ? (
        <PageHeader title="Spending by category" description="Where the month's money went, with each category's share." />
      ) : (
        <h1 className="font-serif text-3xl font-semibold">Spending by category</h1>
      )}
      <Suspense fallback={<Skeleton label="Loading your category totals" />}>
        <Totals month={month} />
      </Suspense>
    </div>
  );
}
