import "server-only";

import Decimal from "decimal.js";

import { serverGet } from "@/lib/bff";
import type { ManagedProperty, MeterRow, RentReceipt, RentRow, TenancyRow, TenantBill, TicketRow, UnitRow } from "@/lib/properties";

export interface TenancyView extends TenancyRow {
  propertyId: string;
  propertyName: string;
  rent: RentRow[];
  arrears: Record<string, string> | null;
  deposit: string | null;
  advance: string | null;
  receipts: RentReceipt[];
  bills: TenantBill[];
}

export interface Portfolio {
  properties: ManagedProperty[];
  units: (UnitRow & { propertyId: string; propertyName: string })[];
  tenancies: TenancyView[];
  tickets: (TicketRow & { propertyId: string; propertyName: string })[];
  meters: (MeterRow & { propertyId: string; propertyName: string })[];
}

export interface PropertyScope {
  units: Portfolio["units"];
  tenancies: TenancyView[];
  tickets: Portfolio["tickets"];
  meters: Portfolio["meters"];
}

type PortfolioTenancy = TenancyRow & {
  rent: { items: RentRow[]; arrears: Record<string, string>; advance_held?: string };
  deposit: { held: string };
  receipts: RentReceipt[];
  bills: TenantBill[];
};

interface PortfolioResponse {
  properties: ManagedProperty[];
  scopes: { property_id: string; units: UnitRow[]; tenancies: PortfolioTenancy[]; tickets: TicketRow[]; meters: MeterRow[] }[];
}

function toScope(scope: PortfolioResponse["scopes"][number] | undefined, p: Pick<ManagedProperty, "id" | "name">): PropertyScope {
  const tag = { propertyId: p.id, propertyName: p.name };
  return {
    units: (scope?.units ?? []).map((u) => ({ ...u, ...tag })),
    tenancies: (scope?.tenancies ?? []).map(({ rent, deposit, receipts, bills, ...t }) => ({
      ...t,
      ...tag,
      rent: rent.items,
      arrears: rent.arrears,
      deposit: deposit.held,
      advance: rent.advance_held ?? null,
      receipts,
      bills,
    })),
    tickets: (scope?.tickets ?? []).map((t) => ({ ...t, ...tag })),
    meters: (scope?.meters ?? []).map((m) => ({ ...m, ...tag })),
  };
}

/** One property's units, tenancies (with rent, deposit, receipts and bills), repairs and meters. */
export async function loadScope(p: Pick<ManagedProperty, "id" | "name">): Promise<PropertyScope> {
  const out = await serverGet<PortfolioResponse>(`/property-portfolio?property_id=${p.id}`);
  return toScope(out?.scopes[0], p);
}

/** Everything the Property screens need across all properties, in one request. Null if it fails. */
export async function loadPortfolio(): Promise<Portfolio | null> {
  const out = await serverGet<PortfolioResponse>("/property-portfolio");
  if (!out) return null;
  const per = out.properties.map((p) => toScope(out.scopes.find((s) => s.property_id === p.id), p));
  return {
    properties: out.properties,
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
