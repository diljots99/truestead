import type { Metadata } from "next";
import { Suspense } from "react";

import { NoForecast } from "@/components/forecast/NoForecast";
import { ProjectionLabel } from "@/components/forecast/ProjectionLabel";
import { RangeText } from "@/components/forecast/RangeText";
import { ItemsBody } from "@/components/plan/ForecastBodies";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { serverGet } from "@/lib/bff";
import { Skeleton } from "@/components/ui/Skeleton";
import type { Item } from "@/lib/forecast";
import { forecastGet } from "@/lib/forecastApi";
import { dateWords } from "@/lib/networth";

export const metadata: Metadata = { title: "What is expected" };

async function ItemsView() {
  const [page, accounts] = await Promise.all([
    forecastGet<{ results: Item[] }>("/items?limit=200"),
    serverGet<{ results: { id: string; nickname: string }[] }>("/financial-accounts"),
  ]);
  if (page === null) return <NoForecast />;
  if (await newDesignOn()) {
    return <ItemsBody items={page.results} accounts={(accounts?.results ?? []).map((a) => ({ id: a.id, name: a.nickname }))} />;
  }
  return (
    <div className="space-y-4">
      <ProjectionLabel />
      <table className="w-full text-sm">
        <caption className="sr-only">Money expected to come in and go out</caption>
        <thead>
          <tr className="text-left text-fg-secondary">
            <th scope="col">Date</th>
            <th scope="col">What</th>
            <th scope="col">Amount</th>
            <th scope="col">Source</th>
          </tr>
        </thead>
        <tbody>
          {page.results.map((i) => (
            <tr key={`${i.date}-${i.source_ref}-${i.account_id}`}>
              <th scope="row" className="font-normal">
                {dateWords(i.date)}
              </th>
              <td>
                {i.direction === "in" ? "In: " : "Out: "}
                {i.name}
              </td>
              <td>
                <RangeText range={i.amount} estimate={i.exactness === "estimated"} />
              </td>
              <td>{i.source_kind.replace("_", " ")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function ItemsPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">What is expected</h1>
      <Suspense fallback={<Skeleton label="Loading expected items" rows={6} />}>
        <ItemsView />
      </Suspense>
    </div>
  );
}
