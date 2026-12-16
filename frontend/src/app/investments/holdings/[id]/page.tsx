import type { Metadata } from "next";

import { CorporateActionForm } from "@/components/investments/CorporateActionForm";
import { HoldingTabs } from "@/components/investments/HoldingTabs";
import { HoldingValueCell } from "@/components/investments/HoldingValueCell";
import { LotTable } from "@/components/investments/LotTable";
import { ReallocationPanel, type ReallocationChange } from "@/components/investments/ReallocationPanel";
import { StatedValueForm } from "@/components/investments/StatedValueForm";
import { TransactionForm } from "@/components/investments/TransactionForm";
import { type TransactionRow, TransactionList } from "@/components/investments/TransactionList";
import { Alert } from "@/components/ui/Alert";
import type { HoldingView, LotRow } from "@/lib/investments";
import { investmentsGet } from "@/lib/investmentsApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { HoldingScreen } from "@/components/wealth/InvestmentsScreens";
import { SectionCard } from "@/components/ui/Page";

export const metadata: Metadata = { title: "Holding" };

export default async function HoldingPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const holding = await investmentsGet<HoldingView>(`/investments/holdings/${id}`);
  const lots = await investmentsGet<{ results: LotRow[] }>(`/investments/holdings/${id}/lots`);
  const txns = await investmentsGet<{ results: TransactionRow[] }>(`/investments/transactions?holding_id=${id}`);
  const proposal = await investmentsGet<{ changes: ReallocationChange[] }>(`/investments/reallocations?holding_id=${id}`);
  if (!holding) {
    return (
      <main className="p-6">
        <Alert tone="danger" title="Couldn't find this holding">
          It may have been removed, or you may not have access to it.
        </Alert>
      </main>
    );
  }
  if (await newDesignOn()) {
    return (
      <HoldingScreen
        holding={holding}
        lots={lots?.results ?? []}
        transactions={
          <div className="space-y-4">
            <ReallocationPanel holdingId={id} changes={proposal?.changes ?? []} />
            <TransactionList rows={txns?.results ?? []} currency={holding.currency} />
          </div>
        }
        forms={
          <>
            <SectionCard title="Record a purchase or corporate action">
              <TransactionForm holdingId={id} />
              {holding.instrument_id ? <CorporateActionForm instrumentId={holding.instrument_id} /> : null}
            </SectionCard>
            <SectionCard title="Record a value">
              <StatedValueForm holdingId={id} />
            </SectionCard>
          </>
        }
      />
    );
  }
  const tabs = [
    {
      id: "summary",
      label: "Summary",
      panel: (
        <div className="space-y-4">
          <HoldingValueCell holding={holding} />
          {holding.unvalued ? (
            <Alert tone="info" title="No value yet">
              Record a value below, or wait for the next published price.
            </Alert>
          ) : null}
          {holding.stale ? (
            <Alert tone="warning" title="This value is out of date">
              The latest price is older than usual. Record a value if you know a newer one.
            </Alert>
          ) : null}
          <StatedValueForm holdingId={id} />
        </div>
      ),
    },
    {
      id: "lots",
      label: "Lots",
      panel: (
        <section aria-label="Lots">
          <h2 className="text-lg font-semibold">Lots</h2>
          <LotTable lots={lots?.results ?? []} />
        </section>
      ),
    },
    {
      id: "transactions",
      label: "Transactions",
      panel: (
        <div className="space-y-4">
          <ReallocationPanel holdingId={id} changes={proposal?.changes ?? []} />
          <TransactionList rows={txns?.results ?? []} currency={holding.currency} />
          <TransactionForm holdingId={id} />
          {holding.instrument_id ? <CorporateActionForm instrumentId={holding.instrument_id} /> : null}
        </div>
      ),
    },
    {
      id: "documents",
      label: "Documents",
      panel: <p className="text-fg-secondary">Statements and invoices you attach to this holding will be listed here.</p>,
    },
  ];
  return (
    <main className="space-y-6 p-6">
      <h1 className="text-2xl">{holding.display_name}</h1>
      <HoldingTabs tabs={tabs} />
    </main>
  );
}
