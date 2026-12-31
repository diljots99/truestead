import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { HoldingValueCell } from "@/components/investments/HoldingValueCell";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import type { PortfolioSummary } from "@/lib/investments";
import { investmentsGet } from "@/lib/investmentsApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { HoldingsScreen } from "@/components/wealth/InvestmentsScreens";

export const metadata: Metadata = { title: "Investments" };

async function PortfolioView() {
  const summary = await investmentsGet<PortfolioSummary>("/investments/portfolio");
  if (!summary) {
    return (
      <Alert tone="danger" title="Couldn't load your investments">
        Try again in a moment.
      </Alert>
    );
  }
  if (await newDesignOn()) return <HoldingsScreen summary={summary} />;
  if (summary.holdings.length === 0) {
    return (
      <p className="max-w-reading text-fg-secondary">
        You haven&apos;t added an investment yet. Add a holding to see its cost and value here.
      </p>
    );
  }
  return (
    <div className="space-y-6">
      <section aria-label="Totals" className="grid gap-3 md:grid-cols-3">
        <p>
          <span className="block text-sm text-fg-secondary">Cost</span>
          <Money value={summary.total_cost} />
        </p>
        <p>
          <span className="block text-sm text-fg-secondary">Value</span>
          <Money value={summary.total_value} />
        </p>
        <p>
          <span className="block text-sm text-fg-secondary">Gain</span>
          <Money value={summary.total_gain} />
        </p>
      </section>
      {summary.unvalued_count > 0 ? (
        <Alert tone="info" title={`${summary.unvalued_count} holding(s) have no value yet`}>
          They are left out of the value total, not counted as ₹0.
        </Alert>
      ) : null}
      <table className="w-full text-left">
        <caption className="sr-only">Your holdings</caption>
        <thead>
          <tr>
            <th scope="col">Holding</th>
            <th scope="col">Cost</th>
            <th scope="col">Value</th>
          </tr>
        </thead>
        <tbody>
          {summary.holdings.map((h) => (
            <tr key={h.id}>
              <th scope="row">{h.display_name}</th>
              <td>
                <Money value={h.cost} />
              </td>
              <td>
                <HoldingValueCell holding={h} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-sm text-fg-secondary">{summary.label}</p>
    </div>
  );
}

export default async function InvestmentsPage() {
  if (await newDesignOn()) {
    return (
      <Suspense fallback={<Skeleton label="Loading your investments" rows={4} />}>
        <PortfolioView />
      </Suspense>
    );
  }
  return (
    <main className="space-y-4 p-6">
      <h1 className="text-2xl">Investments</h1>
      <nav aria-label="Investments sections" className="flex flex-wrap gap-4 text-sm underline">
        <Link href="/investments/holdings/new">Add an investment</Link>
        <Link href="/investments/import">Import a statement</Link>
        <Link href="/investments/returns">Returns</Link>
        <Link href="/investments/allocation">Allocation</Link>
        <Link href="/investments/gold">Gold and silver</Link>
        <Link href="/investments/sips">SIPs</Link>
        <Link href="/investments/retirement">Retirement</Link>
        <Link href="/investments/discrepancies">Differences</Link>
        <Link href="/investments/cash-legs">Unmatched payments</Link>
      </nav>
      <Suspense fallback={<Skeleton label="Loading your investments" rows={4} />}>
        <PortfolioView />
      </Suspense>
    </main>
  );
}
