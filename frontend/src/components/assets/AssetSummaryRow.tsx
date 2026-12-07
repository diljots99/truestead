import Link from "next/link";

import { CoverageText } from "@/components/assets/CoverageText";
import { ValueLabel } from "@/components/assets/ValueLabel";
import { Money } from "@/components/Money";
import { type AssetView, CATEGORY_LABEL } from "@/lib/assets";

/** One asset in the register: cost, value, cover and who it belongs to. */
export function AssetSummaryRow({ asset }: { asset: AssetView }) {
  return (
    <li className="rounded-card border border-border bg-surface p-4">
      <Link href={`/assets/${asset.id}`} className="font-medium underline">
        {asset.name}
      </Link>
      <p className="text-sm text-fg-secondary">
        {CATEGORY_LABEL[asset.category] ?? asset.category}
        {asset.state === "closed" ? " · Closed" : ""}
        {asset.serial_last4 ? ` · serial ending ${asset.serial_last4}` : ""}
      </p>
      <p className="mt-2">
        Cost: {asset.capitalised ? <Money value={asset.cost} /> : "Not counted as an asset"}
      </p>
      <p>
        Value: <ValueLabel value={asset.current_value} />
      </p>
      <p>
        <CoverageText coverage={asset.coverage} />
      </p>
    </li>
  );
}
