import { afterEach, describe, expect, it, vi } from "vitest";

import {
  apiQuery,
  balanceWords,
  csvFileName,
  currentMonth,
  downloadCsv,
  entryNumber,
  filtersFromParams,
  kindLabel,
  queryString,
  rangeError,
  rangeTotals,
  toCsv,
  type GeneralLedgerPage,
} from "@/lib/generalLedger";

const money = (amount: string) => ({ amount, currency: "INR" });

describe("filters", () => {
  it("defaults to the current month and reads the address bar", () => {
    expect(currentMonth("2026-11-17")).toEqual({ from: "2026-11-01", to: "2026-11-17" });
    expect(filtersFromParams({}, "2026-11-17")).toEqual({
      account: "",
      from: "2026-11-01",
      to: "2026-11-17",
      q: "",
    });
    expect(
      filtersFromParams({ account: ["a1", "a2"], from: "2026-01-01", to: "", q: " rent " }, "2026-11-17"),
    ).toEqual({
      account: "a1",
      from: "2026-01-01",
      to: "",
      q: "rent",
    });
  });

  it("writes the range even when empty, so all time survives a reload", () => {
    expect(queryString({ account: "", from: "", to: "", q: "" })).toBe("from=&to=");
    expect(queryString({ account: "a1", from: "2026-11-01", to: "2026-11-30", q: "rent" })).toBe(
      "account=a1&from=2026-11-01&to=2026-11-30&q=rent",
    );
  });

  it("explains a backwards range and leaves empty filters out of the request", () => {
    expect(rangeError({ from: "2026-12-01", to: "2026-11-01" })).toMatch(/start date is after the end date/);
    expect(rangeError({ from: "", to: "2026-11-01" })).toBeUndefined();
    expect(rangeError({ from: "2026-11-01", to: "2026-11-01" })).toBeUndefined();
    expect(apiQuery({ account: "", from: "", to: "", q: "" })).toEqual({
      account_id: undefined,
      from: undefined,
      to: undefined,
      q: undefined,
      cursor: undefined,
    });
    expect(apiQuery({ account: "a", from: "f", to: "t", q: "q" }, "c")).toEqual({
      account_id: "a",
      from: "f",
      to: "t",
      q: "q",
      cursor: "c",
    });
  });
});

describe("words", () => {
  it("labels entry kinds, short numbers and owed balances", () => {
    expect(kindLabel("transfer")).toBe("Transfer");
    expect(kindLabel("mystery")).toBe("Entry");
    expect(kindLabel(undefined)).toBe("Entry");
    expect(entryNumber("0123456789abcdef")).toBe("01234567");
    expect(entryNumber(undefined)).toBe("");
    expect(balanceWords({ amount: "1", currency: "INR", nature: "owed" })).toBe("owed");
    expect(balanceWords({ amount: "1", currency: "INR", nature: "owned" })).toBe("");
    expect(balanceWords(null)).toBe("");
  });
});

describe("toCsv", () => {
  const page: GeneralLedgerPage = {
    account: { id: "a", name: "Savings", type: "asset", currency: "INR" },
    from: "2026-11-01",
    opening_balance: { ...money("100.00"), nature: "owned" },
    closing_balance: { ...money("150.00"), nature: "owned" },
    totals: [{ currency: "INR", debit: "60.00", credit: "10.00" }],
    results: [],
  };
  const rows = [
    {
      entry_id: "e1",
      line_no: 1,
      date: "2026-11-02",
      account_name: "=Savings",
      description: 'Said "hi", then left',
      debit: money("60.00"),
      credit: null,
      balance: { ...money("160.00"), nature: "owned" },
      kind: "income",
      against: ["Salary", "Bonus"],
    },
    { entry_id: "e2", line_no: 2, credit: money("10.00"), balance: null },
  ];

  it("writes the opening row, each line and the totals, guarding formulas and quotes", () => {
    const lines = toCsv(page, rows as never).split("\r\n");
    expect(lines[0]).toBe(
      "Posting date,Account,Description,Debit,Credit,Balance,Entry type,Entry number,Against account",
    );
    expect(lines[1]).toBe("2026-11-01,Opening,,,,100.00,,,");
    expect(lines[2]).toBe(
      `2026-11-02,'=Savings,"Said ""hi"", then left",60.00,,160.00,Income,e1,Salary; Bonus`,
    );
    expect(lines[3]).toBe(",,,,10.00,,Entry,e2,");
    expect(lines[4]).toBe(",Totals (INR),,60.00,10.00,150.00,,,");
  });

  it("leaves the balance column out without an account and copes with sparse data", () => {
    const sparse: GeneralLedgerPage = { account: null, opening_balance: null, totals: [{ currency: "INR" }] };
    const lines = toCsv(sparse, [{}]).split("\r\n");
    expect(lines[0]).toBe(
      "Posting date,Account,Description,Debit,Credit,Entry type,Entry number,Against account",
    );
    expect(lines[1]).toBe(",,,,,Entry,,");
    expect(lines[2]).toBe(",Totals (INR),,0,0,,,");
    expect(toCsv({}, []).split("\r\n")).toHaveLength(1);
    expect(rangeTotals({ totals: [{}] })).toEqual([
      { currency: "INR", debit: { amount: "0", currency: "INR" }, credit: { amount: "0", currency: "INR" } },
    ]);
    expect(rangeTotals({})).toEqual([]);
    const noClosing = toCsv({ account: page.account, totals: [{ currency: "INR" }] }, [
      { balance: money("2.00") },
    ]);
    expect(noClosing.split("\r\n")[2]).toBe(",Totals (INR),,0,0,,,,");
    expect(toCsv({ account: page.account, opening_balance: money("1.00") }, []).split("\r\n")[1]).toBe(
      ",Opening,,,,,,",
    );
    const noFrom = toCsv({ account: page.account, opening_balance: { ...money("1.00") } }, [
      { balance: money("2.00") },
    ]);
    expect(noFrom.split("\r\n")[1]).toBe(",Opening,,,,1.00,,,");
  });
});

describe("download", () => {
  afterEach(() => vi.restoreAllMocks());

  it("names the file by its range", () => {
    expect(csvFileName({ account: "", from: "", to: "", q: "" })).toBe("general-ledger.csv");
    expect(csvFileName({ account: "", from: "2026-11-01", to: "2026-11-30", q: "" })).toBe(
      "general-ledger-2026-11-01-to-2026-11-30.csv",
    );
    expect(csvFileName({ account: "", from: "", to: "2026-11-30", q: "" })).toBe(
      "general-ledger-start-to-2026-11-30.csv",
    );
    expect(csvFileName({ account: "", from: "2026-11-01", to: "", q: "" })).toBe(
      "general-ledger-2026-11-01-to-today.csv",
    );
  });

  it("hands a file to the browser", () => {
    const create = vi.fn(() => "blob:x");
    const revoke = vi.fn();
    Object.assign(URL, { createObjectURL: create, revokeObjectURL: revoke });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    downloadCsv("a.csv", "x");
    expect(create).toHaveBeenCalled();
    expect(click).toHaveBeenCalled();
    expect(revoke).toHaveBeenCalledWith("blob:x");
  });
});
