import type { Metadata } from "next";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import type { ApiMoney } from "@/lib/format/money";
import { assetsGet } from "@/lib/assetsApi";

export const metadata: Metadata = { title: "Asset settings" };

interface Settings {
  capitalisation_threshold: ApiMoney;
  warranty_lead_days: number;
  amc_lead_days: number;
  expiry_lead_days: number;
  expiring_window_days: number;
  valuation_stale_months: number;
}

export default async function AssetSettingsPage() {
  const s = await assetsGet<Settings>("/asset-settings");
  if (!s) {
    return (
      <Alert tone="danger" title="Couldn't load the asset settings">
        Try again in a moment.
      </Alert>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Asset settings</h1>
      <dl className="space-y-2">
        <div>
          <dt className="text-sm text-fg-secondary">Suggest an asset for purchases from</dt>
          <dd>
            <Money value={s.capitalisation_threshold} />
          </dd>
        </div>
        <div>
          <dt className="text-sm text-fg-secondary">Warranty reminder</dt>
          <dd>{s.warranty_lead_days} days before it ends</dd>
        </div>
        <div>
          <dt className="text-sm text-fg-secondary">Service plan reminder</dt>
          <dd>{s.amc_lead_days} days before it renews</dd>
        </div>
        <div>
          <dt className="text-sm text-fg-secondary">Value counts as out of date after</dt>
          <dd>{s.valuation_stale_months} months</dd>
        </div>
      </dl>
    </div>
  );
}
