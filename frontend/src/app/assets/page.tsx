import type { Metadata } from "next";
import Link from "next/link";

import { AssetSummaryRow } from "@/components/assets/AssetSummaryRow";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import type { AssetTotals, AssetView } from "@/lib/assets";
import { assetsGet } from "@/lib/assetsApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { AssetsScreen } from "@/components/wealth/AssetsScreens";

export const metadata: Metadata = { title: "Assets" };

export default async function AssetsPage() {
  const list = await assetsGet<{ items: AssetView[]; totals: AssetTotals }>("/assets");
  if (!list) {
    return (
      <Alert tone="danger" title="Couldn't load your assets">
        Try again in a moment.
      </Alert>
    );
  }
  if (await newDesignOn()) return <AssetsScreen items={list.items} totals={list.totals} />;
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">Assets</h1>
        <div className="flex gap-4 text-sm">
          <Link href="/assets/suggestions" className="underline">
            Suggestions
          </Link>
          <Link href="/assets/new" className="underline">
            Add an asset
          </Link>
        </div>
      </div>
      <p className="text-fg-secondary">
        Cost <Money value={list.totals.cost} />. Value <Money value={list.totals.value} />.
        {list.totals.note ? ` ${list.totals.note}` : ""}
      </p>
      {list.items.length === 0 ? (
        <p className="max-w-reading text-fg-secondary">
          You haven&apos;t added an asset yet. Start from something you bought.
        </p>
      ) : (
        <ul className="space-y-3">
          {list.items.map((asset) => (
            <AssetSummaryRow key={asset.id} asset={asset} />
          ))}
        </ul>
      )}
    </div>
  );
}
