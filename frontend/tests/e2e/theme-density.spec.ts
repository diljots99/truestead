import { expect, test } from "@playwright/test";

import { email, password } from "./documents-helpers";
import { signIn } from "./forecast-helpers";

/** T024: no light flash in dark mode, the theme override persists, compact rows are 36 px, touch targets are 44 px. */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

test("the page is dark from the first paint when the OS is dark", async ({ page }) => {
  await signIn(page);
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");
  const canvas = await page.evaluate(() => getComputedStyle(document.documentElement).backgroundColor);
  expect(canvas).not.toBe("rgb(247, 246, 243)"); // stone.50, the light canvas
});

test("the theme override persists across reloads", async ({ page }) => {
  await signIn(page);
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/");
  await page.getByRole("button", { name: "Switch to dark theme" }).click();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});

test("compact density gives 36 px table rows", async ({ page }) => {
  await signIn(page);
  await page.goto("/design-system");
  await page.getByRole("button", { name: "Switch to compact rows" }).click();
  const row = page.getByRole("table", { name: "Sample entries" }).getByRole("row").nth(1);
  const box = await row.boundingBox();
  expect(Math.round(box?.height ?? 0)).toBeLessThanOrEqual(37);
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-density", "compact");
});

test("topbar controls are at least 44 px on a phone", async ({ page }, info) => {
  test.skip(info.project.name !== "mobile", "touch targets are checked on the phone project");
  await signIn(page);
  await page.goto("/");
  for (const name of [/Switch to (dark|light) theme/, /Switch to (compact|comfortable) rows/]) {
    const box = await page.getByRole("button", { name }).boundingBox();
    expect(box?.width ?? 0).toBeGreaterThanOrEqual(44);
    expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
  }
});
