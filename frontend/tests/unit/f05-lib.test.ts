import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { conditionText, confidenceWords, f05, inr } from "@/lib/f05";

describe("f05 calls", () => {
  const fetchMock = vi.fn();
  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
    document.cookie = "csrftoken=tok";
  });
  afterEach(() => vi.unstubAllGlobals());

  it("reads without change headers", async () => {
    fetchMock.mockResolvedValue({ ok: true, status: 200, json: async () => ({ a: 1 }) });
    const result = await f05<{ a: number }>("GET", "/triage/summary");
    expect(result).toEqual({ ok: true, data: { a: 1 } });
    const init = fetchMock.mock.calls[0][1];
    expect(init.headers["Idempotency-Key"]).toBeUndefined();
    expect(init.body).toBeUndefined();
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/triage/summary");
  });

  it("sends the CSRF token, an idempotency key and a JSON body on changes", async () => {
    fetchMock.mockResolvedValue({ ok: true, status: 204 });
    const result = await f05("POST", "/budgets/bulk", { x: 1 });
    expect(result).toEqual({ ok: true, data: null });
    const init = fetchMock.mock.calls[0][1];
    expect(init.headers["X-CSRFToken"]).toBe("tok");
    expect(init.headers["Idempotency-Key"]).toBeTruthy();
    expect(init.headers["Content-Type"]).toBe("application/json");
    expect(init.body).toBe('{"x":1}');
  });

  it("turns a problem response into its plain words, or the fallback", async () => {
    fetchMock.mockResolvedValueOnce({ ok: false, json: async () => ({ detail: "That preview is gone." }) });
    expect(await f05("POST", "/x")).toEqual({ ok: false, message: "That preview is gone." });
    fetchMock.mockResolvedValueOnce({
      ok: false,
      json: async () => {
        throw new Error("not json");
      },
    });
    expect(await f05("POST", "/x", undefined, "Try later.")).toEqual({ ok: false, message: "Try later." });
  });

  it("falls back when the network fails", async () => {
    fetchMock.mockRejectedValue(new Error("offline"));
    expect(await f05("GET", "/x")).toEqual({ ok: false, message: "Something went wrong. Try again." });
  });
});

describe("words", () => {
  it("states confidence in words", () => {
    expect(confidenceWords("0.9500")).toBe("High confidence");
    expect(confidenceWords("0.7000")).toBe("Medium confidence");
    expect(confidenceWords("0.4000")).toBe("Low confidence");
  });

  it("reads conditions in plain words", () => {
    expect(conditionText({ kind: "payee_equals", value: "Zomato" })).toBe("Payee is “Zomato”");
    expect(conditionText({ kind: "amount_between", min: "100", max: "500" })).toBe("Amount between ₹100 and ₹500");
    expect(conditionText({ kind: "amount_between", min: "100" })).toBe("Amount at least ₹100");
    expect(conditionText({ kind: "amount_between", max: "500" })).toBe("Amount at most ₹500");
    expect(conditionText({ kind: "amount_between" })).toBe("Amount at most ₹");
    expect(conditionText({ kind: "mystery" })).toBe("mystery “”");
  });

  it("wraps rupees", () => {
    expect(inr("1.00")).toEqual({ amount: "1.00", currency: "INR" });
  });
});

import { categoryChoices, monthBounds } from "@/lib/f05";

describe("page helpers", () => {
  it("offers only active categories that are not 'Uncategorised'", () => {
    expect(
      categoryChoices([
        { id: "1", name: "Groceries", active: true },
        { id: "2", name: "Old", active: false },
        { id: "3", name: "Uncategorised", is_uncategorised: true },
        { name: "No id" },
      ]),
    ).toEqual([
      { category_id: "1", name: "Groceries" },
      { category_id: "", name: "No id" },
    ]);
    expect(categoryChoices([{}])).toEqual([{ category_id: "", name: "" }]);
  });

  it("finds a month's first and last day", () => {
    expect(monthBounds("2026-11-30")).toEqual({ from: "2026-11-01", to: "2026-11-30" });
    expect(monthBounds("2028-02-10")).toEqual({ from: "2028-02-01", to: "2028-02-29" });
  });
});
