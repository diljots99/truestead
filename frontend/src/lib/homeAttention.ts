import Decimal from "decimal.js";

import type { AssetView } from "@/lib/assets";
import { assetsGet } from "@/lib/assetsApi";
import { applianceAlerts, type CoverRow, type ExpiryRow, vehicleAlerts } from "@/lib/assetLogs";
import { loadPortfolio, owed, sumStr } from "@/lib/propertyPortfolio";

/** What Home asks of the property and asset records. A null means they could not be read. */
export interface HomeAttention {
  rentOverdue: string | null;
  appliances: number | null;
  vehicles: number | null;
}

/** Rent overdue from tenants, and the deposits held that are owed back to them. */
export async function tenantMoney(): Promise<{ overdue: string; deposits: string } | null> {
  const portfolio = await loadPortfolio();
  if (!portfolio) return null;
  return {
    overdue: sumStr(portfolio.tenancies.map(owed)),
    deposits: sumStr(portfolio.tenancies.map((t) => t.deposit)),
  };
}

async function assetsNeeding(today: string): Promise<{ appliances: number; vehicles: number } | null> {
  const list = await assetsGet<{ items: AssetView[] }>("/assets");
  if (!list) return null;
  const open = (category: string) => list.items.filter((a) => a.category === category && a.state !== "closed");
  const [appliances, vehicles] = await Promise.all([
    Promise.all(
      open("appliance").map(async (a) => {
        const covers = await assetsGet<{ items: CoverRow[] }>(`/assets/${a.id}/covers`);
        return applianceAlerts(covers?.items ?? [], today).length > 0;
      }),
    ),
    Promise.all(
      open("vehicle").map(async (a) => {
        const expiries = await assetsGet<{ items: ExpiryRow[] }>(`/assets/${a.id}/expiries`);
        return vehicleAlerts(expiries?.items ?? []).length > 0;
      }),
    ),
  ]);
  return { appliances: appliances.filter(Boolean).length, vehicles: vehicles.filter(Boolean).length };
}

export async function homeAttention(today: string): Promise<HomeAttention> {
  const [money, assets] = await Promise.all([tenantMoney(), assetsNeeding(today)]);
  return {
    rentOverdue: money && new Decimal(money.overdue).gt(0) ? money.overdue : null,
    appliances: assets?.appliances ?? null,
    vehicles: assets?.vehicles ?? null,
  };
}
