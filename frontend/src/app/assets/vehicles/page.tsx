import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { NotAvailableYet, PageHeader, ProtoTable, StatusChip } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import type { AssetView } from "@/lib/assets";
import { assetsGet } from "@/lib/assetsApi";
import { displayDate } from "@/lib/dates";

export const metadata: Metadata = { title: "Vehicles" };

async function View() {
  const list = await assetsGet<{ items: AssetView[] }>("/assets");
  if (!list) {
    return (
      <Alert tone="danger" title="Couldn't load your vehicles">
        Try again in a moment.
      </Alert>
    );
  }
  const vehicles = list.items.filter((a) => a.category === "vehicle");
  return (
    <div className="space-y-4">
      <PageHeader title="Vehicles" description="Cars and bikes you own: value, cover and what needs attention." />
      <ProtoTable
        caption="Vehicles"
        columns={[{ h: "Vehicle" }, { h: "Value", num: true }, { h: "Cover" }, { h: "Bought" }]}
        rows={vehicles.map((v) => [
          <Link key="n" className="text-fg-link underline" href={`/assets/${v.id}`}>
            {v.name}
          </Link>,
          <Money key="v" value={v.current_value.value ?? null} reason="no valuation yet" />,
          <StatusChip key="c" tone={v.coverage ? "neutral" : "warning"}>{v.coverage ? "See the asset" : "None"}</StatusChip>,
          v.purchase_date ? displayDate(v.purchase_date) : "Not recorded",
        ])}
        empty="No vehicles yet. Add one as an asset with the category Vehicle."
      />
      <NotAvailableYet>Fuel, service and repair logs, mileage and cost of ownership are not stored yet. A vehicle&apos;s value, cover and documents are kept on its asset page.</NotAvailableYet>
    </div>
  );
}

export default function VehiclesPage() {
  return (
    <Suspense fallback={<Skeleton label="Loading your vehicles" rows={3} />}>
      <View />
    </Suspense>
  );
}
