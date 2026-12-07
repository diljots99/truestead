import { expect, test } from "@playwright/test";

import {
  email,
  expectAccessibleInBothThemes,
  isoDaysFromToday,
  password,
  signIn,
} from "./forecast-helpers";

/** T080: confirm an income proposal, see late salary effect, add owner-entered rent, axe clean. */
test.skip(!email || !password, "Set E2E_OWNER_EMAIL and E2E_OWNER_PASSWORD (see seed_dev_household).");

test("confirm proposal, view late income effect and add owner-entered rent", async ({ page }) => {
  await signIn(page);
  await page.goto("/forecast/settings");

  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Forecast settings");
  await expect(page.getByText(/Monthly salary is expected, not yet received/)).toBeVisible();
  await expect(page.getByText(/If it arrives on/)).toBeVisible();

  const confirmBtn = page.getByRole("button", { name: "Count it as expected income" });
  await expect(confirmBtn).toBeVisible();
  const confirmResp = page.waitForResponse(
    (res) => res.url().includes("/income-proposals/") && res.url().endsWith("/confirm"),
  );
  await confirmBtn.click();
  expect((await confirmResp).ok()).toBe(true);

  await page.getByLabel("What is it").fill("Owner-entered rent");
  await page.getByLabel("Money in or out").selectOption("out");
  await page.getByLabel("Account").selectOption({ label: "HDFC Savings (Forecast)" });
  await page.getByLabel("Amount").fill("12000");
  await page.getByLabel("How often").selectOption("monthly");
  await page.getByLabel("First date").fill(isoDaysFromToday(15));

  const plannedResp = page.waitForResponse(
    (res) => res.url().endsWith("/api/v1/forecast/planned-items") && res.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Add to the forecast" }).click();
  expect((await plannedResp).status()).toBe(201);

  await page.reload();
  await expect(page.getByRole("button", { name: "Count it as expected income" })).toHaveCount(0);
  await expectAccessibleInBothThemes(page);
});
