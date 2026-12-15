import type { Metadata } from "next";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { KeyValue, NotAvailableYet, PageHeader, ProtoCard } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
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
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="Assets" />
        <ProtoCard title="Asset reminders">
          <KeyValue
            rows={[
              ["Warranty reminder (days before)", String(s.warranty_lead_days)],
              ["Service plan reminder (days before)", String(s.amc_lead_days)],
              ["Insurance and certificate reminder (days before)", String(s.expiry_lead_days)],
              ["Value review every (months)", String(s.valuation_stale_months)],
              ["Suggest an asset for purchases from", <Money key="m" value={s.capitalisation_threshold} />],
            ]}
          />
        </ProtoCard>
        <NotAvailableYet>Changing these values here is not available yet. They are shown as they are stored.</NotAvailableYet>
      </div>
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
