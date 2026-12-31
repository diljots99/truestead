import { readdirSync, statSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

import { matchPlace, PLACES, SCREEN_MAP } from "@/lib/nav";

const APP = path.resolve(__dirname, "../../../src/app");

function pages(dir: string, prefix = ""): string[] {
  const found: string[] = [];
  for (const name of readdirSync(dir)) {
    const full = path.join(dir, name);
    if (statSync(full).isDirectory()) {
      const segment = /^\(.+\)$/.test(name) ? "" : `/${name}`;
      found.push(...pages(full, prefix + segment));
    } else if (name === "page.tsx") {
      found.push(prefix || "/");
    }
  }
  return found;
}

describe("screen map (FR-003, FR-004)", () => {
  const routes = pages(APP);
  const mapped = SCREEN_MAP.map((e) => e.pattern);

  it("gives every page a place", () => {
    expect(routes.filter((r) => !mapped.includes(r))).toEqual([]);
  });
  it("has no entry without a page", () => {
    expect(mapped.filter((p) => !routes.includes(p))).toEqual([]);
  });
  it("lists each route once, in a real place", () => {
    expect(new Set(mapped).size).toBe(mapped.length);
    const ids = PLACES.map((p) => p.id as string).concat("record");
    expect(SCREEN_MAP.every((e) => ids.includes(e.place))).toBe(true);
  });
  it("has 12 places", () => expect(PLACES).toHaveLength(12));
});

describe("matchPlace", () => {
  it("matches static and dynamic paths", () => {
    expect(matchPlace("/")?.place.id).toBe("home");
    expect(matchPlace("/accounts/abc-123")?.place.id).toBe("accounts");
    expect(matchPlace("/accounts/new")?.place.id).toBe("accounts");
    expect(matchPlace("/payroll")?.tab?.id).toBe("payroll");
    expect(matchPlace("/triage")?.place.id).toBe("review");
    expect(matchPlace("/soon/payments")?.place.id).toBe("payments");
  });
  it("returns null for unknown paths", () => expect(matchPlace("/nope")).toBeNull());
});
