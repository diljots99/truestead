import type { Metadata } from "next";
import Link from "next/link";

import { HoldingValueCell } from "@/components/investments/HoldingValueCell";
import { PledgeActions } from "@/components/investments/PledgeActions";
import { requestToday } from "@/lib/today";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import type { PortfolioSummary } from "@/lib/investments";
import { investmentsGet } from "@/lib/investmentsApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { GoldScreen } from "@/components/wealth/InvestmentsScreens";

export const metadata: Metadata = { title: "Gold and silver" };
const METAL_KINDS = new Set(["physical_metal", "sgb", "digital_metal"]);

export default async function GoldPage() {
  const summary = await investmentsGet<PortfolioSummary>("/investments/portfolio");
  const today = await requestToday();
  const items = summary?.holdings.filter((h) => METAL_KINDS.has(h.kind)) ?? [];
  if (await newDesignOn()) {
    if (!summary) return <Alert tone="danger" title="Couldn't load your gold and silver">Try again in a moment.</Alert>;
    return <GoldScreen items={items} today={today} />;
  }
  return (
    <main className="space-y-4 p-6">
      <h1 className="text-2xl">Gold and silver</h1>
      <Link href="/investments/gold/new" className="underline">
        Add gold or silver
      </Link>
      {!summary ? (
        <Alert tone="danger" title="Couldn't load your gold and silver">
          Try again in a moment.
        </Alert>
      ) : items.length === 0 ? (
        <p className="text-fg-secondary">No gold or silver yet.</p>
      ) : (
        <table className="w-full text-left">
          <caption className="sr-only">Gold and silver</caption>
          <thead>
            <tr>
              <th scope="col">Item</th>
              <th scope="col">Cost</th>
              <th scope="col">Value</th>
              <th scope="col">Loan</th>
            </tr>
          </thead>
          <tbody>
            {items.map((h) => (
              <tr key={h.id}>
                <th scope="row">{h.display_name}</th>
                <td>
                  <Money value={h.cost} />
                </td>
                <td>
                  <HoldingValueCell holding={h} />
                </td>
                <td>
                  {h.metal_item_id ? (
                    <>
                      {h.pledged ? <span className="mr-2">Pledged</span> : null}
                      <PledgeActions itemId={h.metal_item_id} pledged={Boolean(h.pledged)} today={today} />
                    </>
                  ) : (
                    "Not a physical item"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  );
}
