import "server-only";

import Decimal from "decimal.js";

import { serverGet } from "@/lib/bff";
import type { ManagedProperty, MeterRow, RentRow, TenancyRow, TicketRow, UnitRow } from "@/lib/properties";

export interface TenancyView extends TenancyRow {
  propertyId: string;
  propertyName: string;
  rent: RentRow[];
  arrears: Record<string, string> | null;
  deposit: string | null;
}

export interface Portfolio {
  properties: ManagedProperty[];
  units: (UnitRow & { propertyId: string; propertyName: string })[];
  tenancies: TenancyView[];
  tickets: (TicketRow & { propertyId: string; propertyName: string })[];
  meters: (MeterRow & { propertyId: string; propertyName: string })[];
}

/** Everything the Property screens need across all properties, from the existing endpoints. Null if the list fails. */
export async function loadPortfolio(): Promise<Portfolio | null> {
  const list = await serverGet<{ items: ManagedProperty[] }>("/properties");
  if (!list) return null;
  const per = await Promise.all(
    list.items.map(async (p) => {
      const [units, tenancies, tickets, meters] = await Promise.all([
        serverGet<{ items: UnitRow[] }>(`/properties/${p.id}/units`),
        serverGet<{ items: TenancyRow[] }>(`/properties/${p.id}/tenancies`),
        serverGet<{ items: TicketRow[] }>(`/properties/${p.id}/tickets`),
        serverGet<{ items: MeterRow[] }>(`/properties/${p.id}/meters`),
      ]);
      const tv = await Promise.all(
        (tenancies?.items ?? []).map(async (t): Promise<TenancyView> => {
          const [rent, dep] = await Promise.all([
            serverGet<{ items: RentRow[]; arrears: Record<string, string> }>(`/tenancies/${t.id}/rent`),
            serverGet<{ held: string }>(`/tenancies/${t.id}/deposit`),
          ]);
          return {
            ...t,
            propertyId: p.id,
            propertyName: p.name,
            rent: rent?.items ?? [],
            arrears: rent?.arrears ?? null,
            deposit: dep?.held ?? null,
          };
        }),
      );
      const tag = { propertyId: p.id, propertyName: p.name };
      return {
        units: (units?.items ?? []).map((u) => ({ ...u, ...tag })),
        tenancies: tv,
        tickets: (tickets?.items ?? []).map((t) => ({ ...t, ...tag })),
        meters: (meters?.items ?? []).map((m) => ({ ...m, ...tag })),
      };
    }),
  );
  return {
    properties: list.items,
    units: per.flatMap((x) => x.units),
    tenancies: per.flatMap((x) => x.tenancies),
    tickets: per.flatMap((x) => x.tickets),
    meters: per.flatMap((x) => x.meters),
  };
}

export const sumStr = (xs: (string | null | undefined)[]): string =>
  xs.reduce<Decimal>((t, x) => (x ? t.plus(x) : t), new Decimal(0)).toFixed(2);

export function owed(t: TenancyView): string {
  return sumStr(
    t.rent.map((r) => {
      const left = new Decimal(r.amount).minus(r.received);
      return r.status === "overdue" || r.status === "partly_received" ? (left.isNegative() ? "0" : left.toString()) : "0";
    }),
  );
}
