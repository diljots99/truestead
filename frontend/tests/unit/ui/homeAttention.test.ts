import { beforeEach, describe, expect, it, vi } from "vitest";

import { homeAttention, tenantMoney } from "@/lib/homeAttention";

const assetsGet = vi.fn();
const loadPortfolio = vi.fn();
vi.mock("@/lib/assetsApi", () => ({ assetsGet: (path: string) => assetsGet(path) }));
vi.mock("@/lib/propertyPortfolio", async () => {
  const { default: Decimal } = await import("decimal.js");
  return {
    loadPortfolio: () => loadPortfolio(),
    owed: (t: { owes: string }) => t.owes,
    sumStr: (xs: (string | null)[]) => xs.reduce((t, x) => (x ? t.plus(x) : t), new Decimal(0)).toFixed(2),
  };
});

const tenancies = (owes: string) => ({ tenancies: [{ owes, deposit: "500.00" }, { owes: "0", deposit: null }] });
const asset = (id: string, category: string, state = "active") => ({ id, category, state });

beforeEach(() => {
  assetsGet.mockReset();
  loadPortfolio.mockReset();
});

describe("homeAttention", () => {
  it("counts overdue rent and the appliances and vehicles that need you", async () => {
    loadPortfolio.mockResolvedValue(tenancies("100"));
    assetsGet.mockImplementation(async (path: string) => {
      if (path === "/assets") {
        return { items: [asset("a", "appliance"), asset("b", "appliance"), asset("c", "vehicle"), asset("d", "vehicle"), asset("e", "vehicle", "closed")] };
      }
      if (path === "/assets/a/covers") return { items: [{ kind: "amc", end_date: "2026-01-01" }] };
      if (path === "/assets/c/expiries") return { items: [{ kind: "insurance", due_date: "2026-01-01", state: "expired", days_left: -1 }] };
      return null;
    });
    expect(await homeAttention("2026-12-16")).toEqual({ rentOverdue: "100.00", appliances: 1, vehicles: 1 });
    expect(await tenantMoney()).toEqual({ overdue: "100.00", deposits: "500.00" });
  });

  it("says nothing overdue, and unknown when the records can't be read", async () => {
    loadPortfolio.mockResolvedValue(tenancies("0"));
    assetsGet.mockResolvedValue(null);
    expect(await homeAttention("2026-12-16")).toEqual({ rentOverdue: null, appliances: null, vehicles: null });
    loadPortfolio.mockResolvedValue(null);
    expect(await tenantMoney()).toBeNull();
    expect((await homeAttention("2026-12-16")).rentOverdue).toBeNull();
  });
});
