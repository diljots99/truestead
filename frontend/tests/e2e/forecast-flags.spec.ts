import { expect, test } from "@playwright/test";

import {
  email,
  expectAccessibleInBothThemes,
  password,
  refreshForecastFromOverview,
  signIn,
} from "./forecast-helpers";

/** T062: planted shortfall flag appears with guidance, clears after a covering transfer, axe clean. */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

test("planted shortfall shows guidance and clears after recording a transfer", async ({ page }) => {
  await signIn(page);
  await page.goto("/forecast/flags");

  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Projected shortfalls");
  await expect(page.getByRole("heading", { level: 2, name: /Below zero/ })).toBeVisible();
  await expect(page.getByText(/Annual insurance premium/).first()).toBeVisible();
  await expect(page.getByText("Guidance:", { exact: false }).first()).toBeVisible();
  await expectAccessibleInBothThemes(page);

  await page.goto("/record");
  await page.getByRole("radio", { name: "Between my accounts" }).click();
  await page.getByLabel("Amount").fill("65000");
  await page.getByLabel("Moved from").selectOption({ label: "HDFC Savings (Forecast)" });
  await page.getByLabel("Moved to").selectOption({ label: "SBI Savings (Forecast)" });
  await page.getByLabel(/Note/).fill("Cover annual insurance premium");
  await page.getByRole("button", { name: "Record transfer" }).click();
  await expect(page).toHaveURL(/\/entries\/[0-9a-f-]+$/);

  await refreshForecastFromOverview(page);
  await page.goto("/forecast/flags");
  await expect(page.getByText("No shortfalls are projected.")).toBeVisible();
  await expectAccessibleInBothThemes(page);
});
