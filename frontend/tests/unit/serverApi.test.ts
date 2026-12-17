import { afterEach, describe, expect, it, vi } from "vitest";

import { serverApi } from "@/lib/bff";

const redirect = vi.fn();
vi.mock("server-only", () => ({}));
vi.mock("next/headers", () => ({
  cookies: async () => ({ getAll: () => [{ name: "sessionid", value: "s" }], get: () => undefined }),
}));
vi.mock("next/navigation", () => ({ redirect: (to: string) => redirect(to) }));

function answer(status: number, body: unknown) {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } })));
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  redirect.mockClear();
});

describe("serverApi", () => {
  it("asks for no random value, which Next.js rejects while prerendering", async () => {
    const random = vi.spyOn(Math, "random");
    answer(200, { results: [] });
    await (await serverApi()).GET("/financial-accounts");
    expect(random).not.toHaveBeenCalled();
    expect(redirect).not.toHaveBeenCalled();
  });

  it("goes to sign-in when the session has expired", async () => {
    answer(403, { code: "not_authenticated" });
    await (await serverApi()).GET("/financial-accounts");
    expect(redirect).toHaveBeenCalledWith("/sign-in");
  });

  it("stays on the page for any other refusal", async () => {
    answer(403, { code: "forbidden" });
    await (await serverApi()).GET("/financial-accounts");
    expect(redirect).not.toHaveBeenCalled();
  });
});
