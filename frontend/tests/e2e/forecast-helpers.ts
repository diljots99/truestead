import { expect, type Page } from "@playwright/test";

import { email, expectAccessibleInBothThemes, password } from "./documents-helpers";

export { email, expectAccessibleInBothThemes, password };

/** Sign in through allauth (matching "Sign In" specifically, avoiding the passkey button). */
export async function signIn(page: Page) {
  await page.goto("/accounts/login/?next=/");
  await page.getByLabel(/email/i).fill(email ?? "");
  await page.getByLabel(/password/i).fill(password ?? "");
  await page.getByRole("button", { name: "Sign In", exact: true }).click();
  await page.waitForURL((url) => !url.pathname.startsWith("/accounts/login"));
}

/** ISO date string offset by `days` from today (local). */
export function isoDaysFromToday(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

/** Trigger an immediate forecast refresh from /forecast and wait for the POST to succeed. */
export async function refreshForecastFromOverview(page: Page) {
  await page.goto("/forecast");
  const responsePromise = page.waitForResponse(
    (res) => res.url().includes("/api/v1/forecast/runs") && res.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Refresh the forecast" }).click();
  const res = await responsePromise;
  expect(res.ok()).toBe(true);
  await page.waitForLoadState("networkidle");
}
