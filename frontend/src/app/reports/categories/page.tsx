import type { Metadata } from "next";
import { Suspense } from "react";

import { CategoryTotals, type CategoryTotalRow } from "@/components/reports/CategoryTotals";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { requestToday } from "@/lib/today";
import { monthBounds } from "@/lib/f05";
import { LoadFailed } from "@/lib/f05-server";

export const metadata: Metadata = { title: "Spending by category" };

async function Totals() {
  const { from, to } = monthBounds(await requestToday());
  const rows = await serverGet<CategoryTotalRow[]>(`/reports/category-totals?from=${from}&to=${to}`);
  if (!rows) return <LoadFailed what="your category totals" />;
  return <CategoryTotals rows={rows} />;
}

export default function CategoryTotalsPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Spending by category</h1>
      <Suspense fallback={<Skeleton label="Loading your category totals" />}>
        <Totals />
      </Suspense>
    </div>
  );
}
