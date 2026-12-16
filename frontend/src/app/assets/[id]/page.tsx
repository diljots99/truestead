import type { Metadata } from "next";

import { CoverageText } from "@/components/assets/CoverageText";
import { DisposalForm } from "@/components/assets/DisposalForm";
import { ValuationForm } from "@/components/assets/ValuationForm";
import { ValueLabel } from "@/components/assets/ValueLabel";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { Tabs } from "@/components/ui/Tabs";
import { type AssetView, CATEGORY_LABEL } from "@/lib/assets";
import { assetsGet } from "@/lib/assetsApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { AssetScreen } from "@/components/wealth/AssetsScreens";

export const metadata: Metadata = { title: "Asset" };

export default async function AssetPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const asset = await assetsGet<AssetView>(`/assets/${id}`);
  if (!asset) {
    return (
      <Alert tone="danger" title="Couldn't load this asset">
        It may have been removed, or you may not have access.
      </Alert>
    );
  }
  if (await newDesignOn()) {
    return (
      <AssetScreen
        asset={asset}
        valuation={<ValuationForm assetId={asset.id} />}
        disposal={asset.state === "active" ? <DisposalForm assetId={asset.id} /> : null}
      />
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">{asset.name}</h1>
      <p className="text-fg-secondary">
        {CATEGORY_LABEL[asset.category] ?? asset.category}
        {asset.state === "closed" ? " · Closed" : ""}
      </p>
      <Tabs
        label="Asset"
        tabs={[
          { id: "overview", label: "Overview" },
          { id: "value", label: "Value" },
          { id: "cover", label: "Cover" },
          ...(asset.state === "active" ? [{ id: "close", label: "Close" }] : []),
        ]}
        panels={{
          overview: (
            <dl className="space-y-2">
              <div>
                <dt className="text-sm text-fg-secondary">Cost</dt>
                <dd>{asset.capitalised ? <Money value={asset.cost} /> : "Not counted as an asset"}</dd>
              </div>
              <div>
                <dt className="text-sm text-fg-secondary">Value</dt>
                <dd>
                  <ValueLabel value={asset.current_value} />
                </dd>
              </div>
              <div>
                <dt className="text-sm text-fg-secondary">Cover</dt>
                <dd>
                  <CoverageText coverage={asset.coverage} />
                </dd>
              </div>
            </dl>
          ),
          value: (
            <div className="space-y-4">
              <p>
                <ValueLabel value={asset.current_value} />
              </p>
              <ValuationForm assetId={asset.id} />
            </div>
          ),
          cover: <CoverageText coverage={asset.coverage} />,
          close: <DisposalForm assetId={asset.id} />,
        }}
      />
    </div>
  );
}
