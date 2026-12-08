import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { formatMoney } from "@/lib/format/money";
import { inr, usageWords, yieldWords, type ManagedProperty, type PnlResponse, type UnitRow } from "@/lib/properties";

export const metadata: Metadata = { title: "Property" };

async function View({ id }: { id: string }) {
  const [property, units, pnl] = await Promise.all([
    serverGet<ManagedProperty>(`/properties/${id}`),
    serverGet<{ items: UnitRow[] }>(`/properties/${id}/units`),
    serverGet<PnlResponse>(`/properties/${id}/pnl`),
  ]);
  if (!property) {
    return (
      <Alert tone="danger" title="Couldn't load this property">
        Try again in a moment.
      </Alert>
    );
  }
  return (
    <div className="space-y-6">
      <header>
        <h1 className="font-serif text-3xl font-semibold">{property.name}</h1>
        <p className="text-fg-secondary">{usageWords(property.use)}</p>
        <nav aria-label="Property sections" className="mt-2 flex gap-4 text-sm">
          <Link className="text-fg-link underline" href={`/properties/${id}/tenancies`}>Tenancies</Link>
          <Link className="text-fg-link underline" href={`/properties/${id}/tickets`}>Repairs</Link>
        </nav>
      </header>
      <section aria-labelledby="units-h" className="space-y-2">
        <h2 id="units-h" className="text-xl font-semibold">Units</h2>
        {units && units.items.length > 0 ? (
          <ul className="space-y-1">
            {units.items.map((u) => (
              <li key={u.id}>
                {u.name} ({u.type}) · {property.occupancy?.[u.id] === "vacant" ? "Vacant" : "Let"}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-fg-secondary">No units yet.</p>
        )}
      </section>
      <section aria-labelledby="pnl-h" className="space-y-2">
        <h2 id="pnl-h" className="text-xl font-semibold">Profit and loss</h2>
        {pnl ? (
          <dl className="grid max-w-md grid-cols-2 gap-y-1 text-sm">
            <dt>Rent received</dt>
            <dd className="text-right tabular-nums">{formatMoney(inr(pnl.rental_income)).text}</dd>
            <dt>Income after costs</dt>
            <dd className="text-right tabular-nums">{formatMoney(inr(pnl.noi)).text}</dd>
            <dt>Yield on value</dt>
            <dd className="text-right">{yieldWords(pnl.gross_yield)}</dd>
            <dt>Rent lost to empty months</dt>
            <dd className="text-right">
              {pnl.vacancy_loss === null ? "Unknown" : formatMoney(inr(pnl.vacancy_loss)).text}
            </dd>
          </dl>
        ) : (
          <p className="text-fg-secondary">Not available yet.</p>
        )}
        <p className="text-xs text-fg-secondary">Calculation from your recorded rent and costs.</p>
      </section>
    </div>
  );
}

export default async function PropertyPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <Suspense fallback={<Skeleton label="Loading this property" rows={4} />}>
      <View id={id} />
    </Suspense>
  );
}
