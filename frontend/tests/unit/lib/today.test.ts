import { afterEach, describe, expect, it, vi } from "vitest";

const connection = vi.fn(async () => undefined);
vi.mock("next/server", () => ({ connection: () => connection() }));

import { requestToday } from "@/lib/today";

describe("requestToday", () => {
  afterEach(() => {
    vi.useRealTimers();
    connection.mockClear();
  });

  it("waits for the request, then gives the household's date", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-03-31T20:00:00Z")); // already 1 April in India
    await expect(requestToday()).resolves.toBe("2026-04-01");
    expect(connection).toHaveBeenCalledTimes(1);
  });
});
