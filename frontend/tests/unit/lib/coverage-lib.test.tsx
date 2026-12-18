import { beforeEach, describe, expect, it, vi } from "vitest";

const serverGet = vi.fn();
vi.mock("@/lib/bff", () => ({ serverGet: (p: string) => serverGet(p) }));
vi.mock("server-only", () => ({}));
const cookieValue = vi.fn();
vi.mock("next/headers", () => ({ cookies: async () => ({ get: () => cookieValue() }) }));

import { levelOf, roleById, ROLES } from "@/lib/access";
import {
  amcOf,
  applianceAlerts,
  costOf,
  coverBadge,
  type CoverRow,
  isHighValue,
  valueOf,
  vehicleAlerts,
  warrantyOf,
} from "@/lib/assetLogs";
import type { AssetView } from "@/lib/assets";
import { categoryOptions, problemText, uncategorisedIds } from "@/lib/categories";
import { payees, unusual, type Payment } from "@/lib/insights";
import { matchPattern, matchPlace } from "@/lib/nav/matchPlace";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { UX_FLAG_OFF, UX_FLAG_ON } from "@/lib/nav/uxFlag";
import { loadPortfolio, loadScope, owed, sumStr, type TenancyView } from "@/lib/propertyPortfolio";
import Decimal from "decimal.js";

const cover = (kind: CoverRow["kind"], end: string | null): CoverRow => ({
  id: `${kind}-${end}`,
  kind,
  provider: null,
  start_date: "2026-01-01",
  end_date: end,
  cost: null,
  renewal_cost: null,
  visits: null,
  state: "active",
});

describe("access", () => {
  it("treats a level past the end of the list as none", () => {
    expect(levelOf(ROLES[0], 999)).toBe("n");
    expect(roleById(ROLES[0].id)).toBe(ROLES[0]);
  });
});

describe("asset logs", () => {
  const today = "2026-06-01";
  it("words a cover badge for each case", () => {
    expect(coverBadge(null, today).text).toBe("None");
    expect(coverBadge("2026-05-01", today)).toEqual({ tone: "neutral", text: "Ended 1 May 2026" });
    expect(coverBadge("2026-05-01", today, 30, "danger").tone).toBe("danger");
    expect(coverBadge("2026-06-11", today).text).toBe("Ends 11 Jun 2026 (10 days)");
    expect(coverBadge("2027-06-01", today).tone).toBe("success");
  });

  it("picks the latest cover, open-ended first", () => {
    const covers = [cover("amc", "2026-01-01"), cover("amc", null), cover("extended_warranty", "2026-09-01")];
    expect(amcOf(covers)?.end_date).toBeNull();
    expect(amcOf([cover("amc", null), cover("amc", "2026-01-01")])?.end_date).toBeNull();
    expect(warrantyOf(covers)?.end_date).toBe("2026-09-01");
  });

  it("says why an appliance needs you", () => {
    expect(applianceAlerts([], today)).toEqual([]);
    expect(applianceAlerts([cover("manufacturer_warranty", "2026-06-10"), cover("amc", "2026-05-01")], today)).toEqual([
      "Warranty ends 10 Jun 2026",
      "AMC ended 1 May 2026",
    ]);
    expect(applianceAlerts([cover("manufacturer_warranty", "2026-05-01"), cover("amc", "2026-06-20")], today)).toEqual(["AMC ends 20 Jun 2026"]);
    expect(applianceAlerts([cover("manufacturer_warranty", "2027-01-01"), cover("amc", "2027-01-01")], today)).toEqual([]);
  });

  it("says which vehicle papers need you", () => {
    const rows = [
      { id: "1", kind: "insurance", due_date: "2026-05-01", days_left: -31, state: "expired" as const },
      { id: "2", kind: "permit", due_date: "2026-06-05", days_left: 4, state: "due_soon" as const },
      { id: "3", kind: "fitness", due_date: "2027-01-01", days_left: 200, state: "ok" as const },
      { id: "4", kind: "permit", due_date: "2026-05-01", days_left: -31, state: "expired" as const },
      { id: "5", kind: "pollution", due_date: "2026-06-05", days_left: 4, state: "due_soon" as const },
    ];
    expect(vehicleAlerts(rows)).toEqual([
      "Insurance ended 1 May 2026",
      "permit ends 5 Jun 2026 (4 days)",
      "permit ended 1 May 2026",
      "Pollution certificate ends 5 Jun 2026 (4 days)",
    ]);
  });

  it("reads cost, value and the high value line", () => {
    const asset = (cost: string | null, value: string | null) =>
      ({ cost: cost ? { amount: cost } : null, current_value: { value: value ? { amount: value } : null } }) as unknown as AssetView;
    expect(costOf(asset("5", null))?.toString()).toBe("5");
    expect(costOf(asset(null, null))).toBeNull();
    expect(valueOf(asset(null, "7"))?.toString()).toBe("7");
    expect(valueOf(asset(null, null))).toBeNull();
    expect(isHighValue(asset("20000", null))).toBe(true);
    expect(isHighValue(asset(null, null))).toBe(false);
  });
});

describe("categories", () => {
  it("fills blanks and hides Uncategorised", () => {
    expect(categoryOptions([{}, { is_uncategorised: true }] as never)).toEqual([{ id: "", name: "", kind: "expense", active: true }]);
  });
  it("finds both Uncategorised ids or neither", () => {
    const rows = [
      { id: "e", kind: "expense", is_uncategorised: true },
      { id: "i", kind: "income", is_uncategorised: true },
    ];
    expect(uncategorisedIds(rows as never)).toEqual({ expense: "e", income: "i" });
    expect(uncategorisedIds(rows.slice(0, 1) as never)).toBeUndefined();
    expect(uncategorisedIds(rows.slice(1) as never)).toBeUndefined();
  });
  it("uses the problem detail or the fallback", () => {
    expect(problemText({ detail: "Nope" }, "x")).toBe("Nope");
    expect(problemText({ detail: "" }, "x")).toBe("x");
    expect(problemText(undefined, "x")).toBe("x");
  });
});

describe("insights payees", () => {
  it("adds up by name, largest first", () => {
    const pay = (description: string, amount: number) => ({ description, amount: new Decimal(amount) }) as unknown as Payment;
    const rows = payees([pay("a", 1), pay("b", 5), pay("a", 2)]);
    expect(rows.map((r) => [r.name, r.amount.toString(), r.count])).toEqual([
      ["b", "5", 1],
      ["a", "3", 2],
    ]);
  });
});

describe("unusual", () => {
  it("leaves out a large payment that is normal for its category", () => {
    const list = ["1", "2", "3", "4"].map((id) => ({ id, category: "rent", amount: new Decimal(5000) })) as unknown as Payment[];
    expect(unusual(list)).toEqual([]);
  });
});

describe("nav matching", () => {
  it("handles the root, trailing slashes, record, soon and unknown paths", () => {
    expect(matchPlace("/")?.place.id).toBe("home");
    expect(matchPlace("/accounts/")?.place.id).toBe("accounts");
    expect(matchPlace("/record")?.place.id).toBe("transactions");
    expect(matchPlace("/soon/payments")).toMatchObject({ tab: null });
    expect(matchPlace("/no/such/page")).toBeNull();
    // Two tabs fit this path; the longer one wins.
    expect(matchPlace("/upcoming/paid")?.tab?.id).toBe("paid");
    expect(matchPattern("/")).toBe("/");
    expect(matchPattern("/accounts/abc/")).toBe("/accounts/[id]");
    expect(matchPattern("/no/such/page")).toBeNull();
  });
  it("reads the design cookie", async () => {
    cookieValue.mockReturnValueOnce({ value: UX_FLAG_ON });
    expect(await newDesignOn()).toBe(true);
    cookieValue.mockReturnValueOnce(undefined);
    expect(await newDesignOn()).toBe(true);
    cookieValue.mockReturnValueOnce({ value: UX_FLAG_OFF });
    expect(await newDesignOn()).toBe(false);
  });
});

describe("property portfolio", () => {
  beforeEach(() => {
    serverGet.mockReset();
  });

  it("sums strings and what is owed", () => {
    expect(sumStr(["1.10", null, undefined, "2"])).toBe("3.10");
    const rent = (status: string, amount: string, received: string) => ({ status, amount, received });
    const tenancy = { rent: [rent("overdue", "100", "40"), rent("partly_received", "10", "20"), rent("received", "50", "0")] };
    expect(owed(tenancy as unknown as TenancyView)).toBe("60.00");
  });

  it("copes with endpoints that return nothing", async () => {
    serverGet.mockImplementation(async (path: string) => (path.endsWith("/tenancies") ? { items: [{ id: "t1" }] } : null));
    const scope = await loadScope({ id: "p1", name: "House" });
    expect(scope.units).toEqual([]);
    expect(scope.tickets).toEqual([]);
    expect(scope.meters).toEqual([]);
    expect(scope.tenancies[0]).toMatchObject({ rent: [], arrears: null, deposit: null, advance: null, receipts: [], bills: [] });
    serverGet.mockResolvedValue(null);
    expect((await loadScope({ id: "p1", name: "House" })).tenancies).toEqual([]);
    expect(await loadPortfolio()).toBeNull();
  });

  it("gathers every property's rows and tags them", async () => {
    serverGet.mockImplementation(async (path: string) => {
      if (path === "/properties") return { items: [{ id: "p1", name: "House" }] };
      if (path.endsWith("/units")) return { items: [{ id: "u1" }] };
      if (path.endsWith("/tenancies")) return { items: [{ id: "t1" }] };
      if (path.endsWith("/tickets")) return { items: [{ id: "k1" }] };
      if (path.endsWith("/meters")) return { items: [{ id: "m1" }] };
      if (path.endsWith("/rent")) return { items: [{ id: "r1" }], arrears: { a: "1" }, advance_held: "5" };
      if (path.endsWith("/deposit")) return { held: "9" };
      if (path.endsWith("/rent-receipts")) return [{ document_id: "d1" }];
      return { items: [{ id: "b1" }] };
    });
    const all = await loadPortfolio();
    expect(all?.units[0]).toMatchObject({ propertyName: "House" });
    expect(all?.tickets[0].propertyId).toBe("p1");
    expect(all?.meters).toHaveLength(1);
    expect(all?.tenancies[0]).toMatchObject({ deposit: "9", advance: "5", arrears: { a: "1" } });
  });
});
