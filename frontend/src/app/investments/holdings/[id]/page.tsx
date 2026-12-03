import type { Metadata } from "next";

import { HoldingValueCell } from "@/components/investments/HoldingValueCell";
import { LotTable } from "@/components/investments/LotTable";
import { CorporateActionForm } from "@/components/investments/CorporateActionForm";
import { TransactionForm } from "@/components/investments/TransactionForm";
import { StatedValueForm } from "@/components/investments/StatedValueForm";
import { Alert } from "@/components/ui/Alert";
import type { HoldingView, LotRow } from "@/lib/investments";
import { investmentsGet } from "@/lib/investmentsApi";

export const metadata: Metadata = { title: "Holding" };

export default async function HoldingPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const holding = await investmentsGet<HoldingView>(`/investments/holdings/${id}`);
  const lots = await investmentsGet<{ results: LotRow[] }>(`/investments/holdings/${id}/lots`);
  if (!holding) {
    return (
      <main className="p-6">
        <Alert tone="danger" title="Couldn't find this holding">
          It may have been removed, or you may not have access to it.
        </Alert>
      </main>
    );
  }
  return (
    <main className="space-y-6 p-6">
      <h1 className="text-2xl">{holding.display_name}</h1>
      <HoldingValueCell holding={holding} />
      {holding.unvalued ? (
        <Alert tone="info" title="No value yet">
          Record a value below, or wait for the next published price.
        </Alert>
      ) : null}
      <section aria-label="Lots">
        <h2 className="text-lg font-semibold">Lots</h2>
        <LotTable lots={lots?.results ?? []} />
      </section>
      <TransactionForm holdingId={id} />
      {holding.instrument_id ? <CorporateActionForm instrumentId={holding.instrument_id} /> : null}
      <StatedValueForm holdingId={id} />
    </main>
  );
}
