import { expect, test } from "@playwright/test";

import { email, expectAccessibleInBothThemes, password, signIn } from "./forecast-helpers";

/** T069: switching between actual month and monthly equivalent moves the annual premium. */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

test("disposable income view switch spreads the annual premium across 12 months", async ({ page }) => {
  await signIn(page);
  await page.goto("/forecast/disposable-income");

  await expect(page.getByRole("heading", { level: 1 })).toHaveText("What is left each month");
  const actualRadio = page.getByRole("radio", { name: "The month it is paid" });
  const spreadRadio = page.getByRole("radio", { name: "Spread over twelve months" });
  await expect(actualRadio).toBeChecked();

  const fullPremiumLines = page.locator("li", { hasText: "Annual insurance premium: ₹2,00,000.00" });
  const actualCount = await fullPremiumLines.count();
  expect(actualCount).toBeGreaterThanOrEqual(1);
  expect(actualCount).toBeLessThanOrEqual(2);

  await spreadRadio.click();
  await page.waitForURL(/view=monthly_equivalent/);
  await expect(spreadRadio).toBeChecked();

  await expect(fullPremiumLines).toHaveCount(0);
  const spreadPremiumLines = page.locator("li", { hasText: "Annual insurance premium: ₹16,666.67" });
  const spreadCount = await spreadPremiumLines.count();
  expect(spreadCount).toBeGreaterThanOrEqual(10);

  await expectAccessibleInBothThemes(page);
});
