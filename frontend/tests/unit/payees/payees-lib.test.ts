import { describe, expect, it } from "vitest";

import {
  balanceWords,
  fromOrdering,
  listQuery,
  moneyOf,
  parseRoles,
  toOrdering,
} from "@/lib/payees";

describe("payees lib", () => {
  it("splits roles on commas and drops blanks", () => {
    expect(parseRoles(" family, House help ,, ")).toEqual(["family", "House help"]);
    expect(parseRoles("")).toEqual([]);
  });

  it("says the balance in plain words", () => {
    expect(balanceWords(null)).toBe("Nothing recorded");
    expect(balanceWords({ amount: "1250.5000", currency: "INR", direction: "they_owe_you" })).toBe("Owes you ₹1,250.50");
    expect(balanceWords({ amount: "-300.0000", currency: "INR", direction: "you_owe_them" })).toBe("You owe ₹300.00");
    expect(balanceWords({ amount: "0", currency: "INR", direction: "settled" })).toBe("Settled");
    expect(balanceWords({ amount: null, currency: null, direction: "unknown" })).toMatch(/Unknown/);
    expect(balanceWords({ amount: null, currency: "INR", direction: "they_owe_you" })).toMatch(/Unknown/);
  });

  it("builds the list query and converts sort words both ways", () => {
    expect(listQuery({ page: 2, search: " ana ", role: "friend", ordering: "-entries" })).toBe(
      "/payees?page=2&page_size=25&ordering=-entries&search=ana&role=friend",
    );
    expect(listQuery({ page: 1, search: " ", role: "", ordering: "name" })).toBe("/payees?page=1&page_size=25&ordering=name");
    expect(toOrdering("entries", "descending")).toBe("-entries");
    expect(toOrdering("last_seen", "ascending")).toBe("last_seen");
    expect(toOrdering("name", "ascending")).toBe("name");
    expect(fromOrdering("-last_seen")).toEqual({ key: "last_seen", direction: "descending" });
    expect(fromOrdering("name")).toEqual({ key: "name", direction: "ascending" });
    expect(moneyOf("1", "INR")).toEqual({ amount: "1", currency: "INR" });
  });
});
